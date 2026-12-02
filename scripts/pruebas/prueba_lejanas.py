# Medición en `odoo shell`, SOLO sobre la copia temporal. No hace commit.
# Error de la estimación para las paradas posteriores a la próxima: intervalos del
# horario (método anterior) frente al ritmo observado (actual). Datos SIMULADOS.
import json
import math
from datetime import timedelta

from odoo import fields

assert env.cr.dbname == 'prueba_flota', 'Solo se permite la base temporal prueba_flota'
LAT0, LON0, M = -1.25, -78.62, 6371000 * math.pi / 180
marca = env['fleet.vehicle.model.brand'].create({'name': 'LJ'})
modelo = env['fleet.vehicle.model'].create({'name': 'LJ', 'brand_id': marca.id})
TRAMO_M, TRAMO_S, N = 600, 120, 7  # el horario admite minutos enteros


def geo(x):
    return LAT0, LON0 + x / (M * math.cos(math.radians(LAT0)))


def simular(codigo, factores):
    """factores[i]: cuántas veces el tiempo previsto tarda el bus en el tramo i."""
    ruta = env['fleet.ruta'].create({'name': codigo, 'code': codigo, 'origen': 'A', 'destino': 'B', 'estado': 'activa'})
    for i in range(N):
        lat, lon = geo(i * TRAMO_M)
        env['fleet.parada'].create({'name': 'P%d' % i, 'ruta_id': ruta.id, 'secuencia': i + 1, 'latitud': lat,
                                    'longitud': lon, 'minutos_desde_salida': round(i * TRAMO_S / 60), 'radio_proximidad_m': 50})
    veh = env['fleet.vehicle'].create({'model_id': modelo.id, 'license_plate': codigo, 'traccar_tracking_enabled': True})
    inicio = fields.Datetime.now().replace(microsecond=0) - timedelta(hours=1)
    rec = env['fleet.recorrido'].create({'ruta_id': ruta.id, 'vehicle_id': veh.id, 'fecha_inicio': inicio})
    rec.action_iniciar(momento=inicio)
    reales, t = [inicio], 0.0
    for tramo, factor in enumerate(factores):
        duracion = TRAMO_S * factor
        s = 0.0
        while s < duracion:
            lat, lon = geo((tramo + s / duracion) * TRAMO_M)
            env['fleet.posicion.gps'].registrar_posicion(
                rec.id, veh.id, inicio + timedelta(seconds=int(t + s)), lat, lon, velocidad_kmh=18 / factor)
            s += 10
        t += duracion
        reales.append(inicio + timedelta(seconds=t))
    lat, lon = geo((N - 1) * TRAMO_M)
    env['fleet.posicion.gps'].registrar_posicion(rec.id, veh.id, reales[-1], lat, lon)
    return rec, inicio, reales


perfiles = {
    'puntual': [1.0] * 6, 'lento_25': [1.25] * 6, 'lento_60': [1.6] * 6, 'rapido_25': [0.8] * 6,
    'atasco_en_un_tramo': [1.0, 2.0, 1.0, 1.0, 1.0, 1.0], 'ritmo_irregular': [1.4, 0.8, 1.5, 0.9, 1.3, 0.8],
}
salida, total_antes, total_ahora = {}, [], []
for nombre, factores in perfiles.items():
    rec, inicio, reales = simular('LJ-' + nombre, factores)
    antes, ahora_ = [], []
    paradas = rec.paradas_del_recorrido()
    for posicion in rec.posicion_ids.sorted('timestamp')[3::3]:
        filas = rec.estimar_llegadas(ahora=posicion.timestamp)['paradas']
        estimadas = [(i, f) for i, f in enumerate(filas) if f['estimada']]
        if len(estimadas) < 2:
            continue
        j0, primera = estimadas[0]
        for j, fila in estimadas[1:]:
            if reales[j] <= posicion.timestamp:
                continue
            anterior = primera['estimada'] + (fila['programada'] - primera['programada'])
            antes.append(abs((anterior - reales[j]).total_seconds()))
            ahora_.append(abs((fila['estimada'] - reales[j]).total_seconds()))
    salida[nombre] = {'muestras': len(antes), 'mae_antes_s': round(sum(antes) / len(antes), 1),
                      'mae_ahora_s': round(sum(ahora_) / len(ahora_), 1)}
    total_antes += antes
    total_ahora += ahora_
salida['total'] = {'muestras': len(total_antes), 'mae_antes_s': round(sum(total_antes) / len(total_antes), 1),
                   'mae_ahora_s': round(sum(total_ahora) / len(total_ahora), 1)}
casos = [{'id': k, 'caso': k, 'esperado': 'medición', 'obtenido': v, 'ok': True} for k, v in salida.items()]
env.cr.rollback()
print('RESULT:' + json.dumps({'casos': casos, 'aprobadas': len(casos), 'total': len(casos), 'informativo': salida},
                             ensure_ascii=False))
