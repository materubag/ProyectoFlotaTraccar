"""
Prueba de carga HTTP contra el Odoo temporal (dentro del contenedor, puerto 8079).

Usuarios simultáneos en tres niveles. Criterio de aceptación fijado de antemano:
ninguna petición fallida y percentil 95 dentro del límite de cada operación.
"""
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor

import requests

URL = 'http://127.0.0.1:8079'
NIVELES = (1, 10, 25)
PETICIONES = 100
CRED = json.load(open('/tmp/carga_cred.json'))


def sesion(rol):
    s = requests.Session()
    r = s.post(URL + '/web/session/authenticate', timeout=60, json={
        'jsonrpc': '2.0', 'params': {'db': CRED['db'], 'login': CRED[rol], 'password': CRED['password']}})
    r.raise_for_status()
    assert r.json().get('result', {}).get('uid'), 'No se pudo iniciar sesión: %s' % rol
    return s


def rpc(s, modelo, campos):
    r = s.post(URL + '/web/dataset/call_kw', timeout=60, json={'jsonrpc': '2.0', 'params': {
        'model': modelo, 'method': 'search_read', 'args': [], 'kwargs': {'fields': campos, 'limit': 200}}})
    r.raise_for_status()
    assert 'error' not in r.json()


def get(s, ruta, tipo):
    r = s.get(URL + ruta, timeout=60, allow_redirects=False)
    r.raise_for_status()
    assert r.status_code == 200 and tipo in r.headers.get('content-type', ''), (r.status_code, ruta)


# nombre: (rol, operación, límite p95 en ms con 25 usuarios)
OPERACIONES = {
    'Indicadores (métricas por RPC)': ('admin', lambda s: rpc(s, 'fleet.metricas.recorrido', [
        'recorrido_id', 'pct_puntualidad', 'pct_cumplimiento_ruta', 'retraso_promedio_min']), 3000),
    'Monitoreo: vehículos en vivo': ('admin', lambda s: get(s, '/fleet_rutas/vehiculos_vivos', 'json'), 3000),
    'App: estado del pasajero': ('rider', lambda s: get(s, '/flota/api/state', 'json'), 3000),
    'App: reportes del conductor': ('driver', lambda s: get(s, '/flota/api/reports', 'json'), 4000),
}


def percentil(valores, p):
    orden = sorted(valores)
    return orden[max(0, math.ceil(p * len(orden)) - 1)]


for _ in range(60):
    try:
        requests.get(URL + '/web/login', timeout=5)
        break
    except requests.ConnectionError:
        time.sleep(1)

filas = []
for nombre, (rol, operacion, limite) in OPERACIONES.items():
    for usuarios in NIVELES:
        sesiones = [sesion(rol) for _ in range(usuarios)]
        for s in sesiones:
            operacion(s)  # calentamiento

        def trabajar(indice):
            tiempos, fallos = [], 0
            for _ in range(indice, PETICIONES, usuarios):
                if fallos >= 3:
                    break
                inicio = time.perf_counter()
                try:
                    operacion(sesiones[indice])
                    tiempos.append((time.perf_counter() - inicio) * 1000)
                except Exception:
                    fallos += 1
            return tiempos, fallos

        inicio = time.perf_counter()
        with ThreadPoolExecutor(max_workers=usuarios) as grupo:
            partes = list(grupo.map(trabajar, range(usuarios)))
        total = time.perf_counter() - inicio
        tiempos = [t for parte, _ in partes for t in parte]
        fallos = sum(f for _, f in partes)
        p95 = percentil(tiempos, .95) if tiempos else None
        filas.append({'operacion': nombre, 'usuarios': usuarios, 'peticiones': PETICIONES, 'fallos': fallos,
                      'p50_ms': round(percentil(tiempos, .5), 1) if tiempos else None,
                      'p95_ms': round(p95, 1) if tiempos else None,
                      'max_ms': round(max(tiempos), 1) if tiempos else None,
                      'por_segundo': round(len(tiempos) / total, 1), 'limite_p95_ms': limite,
                      'ok': not fallos and p95 is not None and p95 <= limite})
print('RESULT:' + json.dumps({'casos': filas, 'aprobadas': sum(f['ok'] for f in filas), 'total': len(filas)},
                             ensure_ascii=False))
