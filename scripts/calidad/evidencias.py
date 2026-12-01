"""
Ejecuta todas las pruebas del proyecto y deja las evidencias en docs/pruebas/.

Uso desde la raíz (con los contenedores en marcha):
    python scripts/calidad/evidencias.py              todo menos el recorrido de pantallas
    python scripts/calidad/evidencias.py --ui         incluye el recorrido de pantallas (~12 min)
    python scripts/calidad/evidencias.py --sin-docker solo unitarias, caja negra y JavaScript

Las pruebas de integración, carga y pantallas trabajan sobre copias temporales de la base.
Requiere: pytest, pytest-cov, reportlab, werkzeug, requests, radon, Node y PowerShell 7.
"""
import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = RAIZ / 'docs' / 'pruebas'
REGISTROS = SALIDA / 'registros'
PREVIAS = RAIZ / 'docs' / 'mejora_continua'
PRUEBAS = RAIZ / 'addons' / 'fleet_rutas' / 'tests'
LIMITE_S = 1500   # ningún conjunto puede dejar la ejecución esperando sin fin

INTEGRACION = [
    ('app', 'Aplicación móvil: permisos, rutas, conductor y cuentas', False),
    ('asignaciones', 'Programación de recorridos y cruces de horario', False),
    ('automatico', 'Inicio y cierre automáticos', False),
    ('dispositivos', 'Alta de dispositivos desde Traccar', True),
    ('editar_ruta', 'Edición de rutas con historial', True),
    ('eta', 'Estimación de llegada', False),
    ('lejanas', 'Parada elegida y avisos', False),
    ('paso', 'Paso por paradas entre lecturas', False),
    ('posiciones', 'Posiciones duplicadas y tardías', True),
    ('reglas', 'Reglas de desvío y retraso', False),
    ('reportes', 'Reportes personales: ORM y sesiones HTTP', False),
    ('trazado', 'Trazado de la ruta', False),
    ('unicos', 'Datos únicos, vehículo sin conductor y PDF', True),
]


def ejecutar(nombre, orden, **kwargs):
    """Ejecuta un comando, guarda su salida completa y devuelve (código, salida, segundos)."""
    print('…', nombre, flush=True)
    inicio = time.time()
    try:
        r = subprocess.run(orden, cwd=RAIZ, capture_output=True, encoding='utf-8', errors='replace',
                           timeout=LIMITE_S, **kwargs)
    except subprocess.TimeoutExpired:
        (REGISTROS / (nombre + '.txt')).write_text('Superó %d segundos y se detuvo.' % LIMITE_S, encoding='utf-8')
        print('   FALLÓ (tiempo agotado)', flush=True)
        return 1, '', LIMITE_S
    segundos = round(time.time() - inicio, 1)
    salida = re.sub(r'\x1b\[[0-9;]*m', '', r.stdout + (('\n--- errores ---\n' + r.stderr) if r.stderr.strip() else ''))
    (REGISTROS / (nombre + '.txt')).write_text(salida, encoding='utf-8')
    print('  ', 'correcto' if not r.returncode else 'FALLÓ', '(%s s)' % segundos, flush=True)
    return r.returncode, salida, segundos


def pwsh(nombre, script, *argumentos):
    return ejecutar(nombre, ['pwsh', '-NoProfile', '-File', str(RAIZ / script), *argumentos])


def foto_previas():
    return {p: p.read_bytes() for p in PREVIAS.rglob('*') if p.is_file()}


def recoger_y_restaurar(antes, destino):
    """Los scripts escriben en las carpetas de ciclos anteriores: se copia lo nuevo y se restaura."""
    nuevos = []
    for archivo in PREVIAS.rglob('*'):
        if not archivo.is_file() or antes.get(archivo) == archivo.read_bytes():
            continue
        destino.mkdir(parents=True, exist_ok=True)
        shutil.copy(archivo, destino / archivo.name)
        nuevos.append(destino / archivo.name)
        if archivo in antes:
            archivo.write_bytes(antes[archivo])
        else:
            archivo.unlink()
    return nuevos


def casos_de(archivo):
    try:
        datos = json.loads(archivo.read_text(encoding='utf-8-sig'))
    except (ValueError, OSError):
        return []
    lista = datos.get('casos') if isinstance(datos, dict) else datos
    return [c for c in lista if isinstance(c, dict) and 'ok' in c] if isinstance(lista, list) else []


def integracion():
    filas = []
    for nombre, descripcion, con_salida in INTEGRACION:
        destino = SALIDA / 'integracion' / nombre
        shutil.rmtree(destino, ignore_errors=True)
        destino.mkdir(parents=True)
        antes = foto_previas()
        argumentos = ['-Salida', str(destino / 'pruebas.json')] if con_salida else []
        codigo, salida, segundos = pwsh('integracion_' + nombre, 'scripts/pruebas/prueba_%s.ps1' % nombre, *argumentos)
        recoger_y_restaurar(antes, destino)
        casos = casos_de(destino / 'pruebas.json')
        bien = sum(bool(c['ok']) for c in casos)
        filas.append({'nombre': nombre, 'descripcion': descripcion, 'casos': len(casos), 'aprobados': bien,
                      'segundos': segundos, 'ok': not codigo and bien == len(casos)})
    return filas


def unitarias():
    codigo, salida, segundos = ejecutar('unitarias', [
        sys.executable, '-m', 'pytest', str(PRUEBAS), '--import-mode=importlib', '-p', 'no:cacheprovider', '-v',
        '--junitxml=%s' % (SALIDA / 'unitarias.xml'), '--cov', '--cov-config=%s' % (RAIZ / '.coveragerc'),
        '--cov-report=term-missing', '--cov-report=xml:%s' % (RAIZ / 'coverage.xml'),
        '--cov-report=json:%s' % (SALIDA / 'cobertura_python.json'),
        '--cov-report=html:%s' % (SALIDA / 'cobertura_python_html')])
    shutil.copy(SALIDA / 'unitarias.xml', RAIZ / 'pytest-report.xml')
    casos, por_archivo, fallos = {}, {}, []
    for caso in ET.parse(SALIDA / 'unitarias.xml').getroot().iter('testcase'):
        archivo = caso.get('classname', '').split('.')[-1]
        mal = caso.find('failure') is not None or caso.find('error') is not None
        omitido = caso.find('skipped') is not None
        casos[(archivo, caso.get('name'))] = 'Omitido' if omitido else 'Falló' if mal else 'Aprobado'
        total = por_archivo.setdefault(archivo, [0, 0])
        total[0] += not (mal or omitido)
        total[1] += 1
        if mal:
            fallos.append('%s::%s' % (archivo, caso.get('name')))
    cobertura = json.loads((SALIDA / 'cobertura_python.json').read_text(encoding='utf-8'))
    return {'ok': not codigo, 'segundos': segundos, 'casos': casos, 'por_archivo': por_archivo, 'fallos': fallos,
            'cobertura': cobertura['totals'], 'archivos': cobertura['files']}


def matriz_caja_negra(resultados):
    sys.path.insert(0, str(PRUEBAS))
    import test_caja_negra
    filas = ['# Matriz de pruebas de caja negra', '',
             'Generada por `scripts/calidad/evidencias.py` a partir de `test_caja_negra.py`.', '',
             '| ID | Requisito | Técnica | Entrada | Esperado | Resultado |', '|---|---|---|---|---|---|']

    def celda(valor):
        texto = re.sub(r'datetime\.datetime\(([^)]*)\)', lambda m: 'fecha(%s)' % m.group(1), repr(valor))
        return (texto[:90] + '…' if len(texto) > 90 else texto).replace('|', '\\|')

    total = [0, 0]
    for caso in test_caja_negra.CASOS:
        ficha = next(m for m in caso.marks if m.name == 'ficha').kwargs
        estado = resultados.get(('test_caja_negra', 'test_requisito[%s]' % caso.id), 'No ejecutado')
        total[0] += estado == 'Aprobado'
        total[1] += 1
        filas.append('| %s | %s | %s | `%s` | `%s` | %s |' % (
            caso.id, ficha['requisito'], ficha['tecnica'], celda(ficha['entrada']), celda(ficha['esperado']), estado))
    for nombre, estado in sorted((n, e) for (a, n), e in resultados.items()
                                 if a == 'test_caja_negra' and n.startswith('test_entradas')):
        identificador = nombre.split('[')[1].rstrip(']')
        total[0] += estado == 'Aprobado'
        total[1] += 1
        filas.append('| %s | RF Puntualidad | Fuera de rango | hora o tolerancia inválida | `ValueError` | %s |' % (
            identificador, estado))
    (SALIDA / 'matriz_caja_negra.md').write_text('\n'.join(filas) + '\n', encoding='utf-8')
    return total


def javascript():
    codigo, salida, segundos = ejecutar('javascript', ['node', 'scripts/calidad/cobertura_js.mjs', str(SALIDA)])
    datos = json.loads((SALIDA / 'cobertura_js.json').read_text(encoding='utf-8'))
    return dict(datos, ok=not codigo, segundos=segundos)


def rendimiento():
    resultado = {}
    carga = SALIDA / 'rendimiento' / 'carga.json'
    carga.parent.mkdir(parents=True, exist_ok=True)
    carga.unlink(missing_ok=True)  # un resultado anterior no debe pasar por el de esta ejecución
    codigo, _, segundos = pwsh('rendimiento_carga', 'scripts/pruebas/prueba_carga.ps1', '-Salida', str(carga))
    casos = casos_de(carga)
    resultado['carga'] = {'ok': not codigo and all(c['ok'] for c in casos) and bool(casos), 'casos': casos,
                          'segundos': segundos}
    temporal = PREVIAS / '_evidencias_tmp'
    codigo, _, segundos = ejecutar('rendimiento_volumen', [
        'pwsh', '-NoProfile', '-Command',
        "$env:LB_SALIDA='_evidencias_tmp'; & ./scripts/linea_base/ejecutar.ps1"])
    if temporal.exists():
        for archivo in temporal.iterdir():
            shutil.copy(archivo, carga.parent / archivo.name)
        shutil.rmtree(temporal)
    resultado['volumen'] = {'ok': not codigo, 'segundos': segundos}
    return resultado


def pantallas():
    destino = SALIDA / 'ui'
    codigo, salida, segundos = pwsh('pantallas', 'scripts/usabilidad/capturar.ps1', '-Salida', str(destino), '-Actualizar')
    encontrado = re.search(r'\{\s*"capturas".*\}', salida, re.S)
    datos = json.loads(encontrado.group(0)) if encontrado else {'capturas': [], 'errores': ['Sin resultado']}
    (destino / 'resultado.json').parent.mkdir(parents=True, exist_ok=True)
    (destino / 'resultado.json').write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding='utf-8')
    return {'ok': not codigo and not datos['errores'], 'capturas': len(datos['capturas']),
            'errores': datos['errores'], 'segundos': segundos}


def percentil(valores, p):
    orden = sorted(valores)
    return orden[min(len(orden) - 1, int(p * len(orden)))]


def informe(r):
    def estado(ok):
        return 'Aprobado' if ok else '**FALLÓ**'

    u, js = r['unitarias'], r['javascript']
    c = u['cobertura']
    ramas = c['covered_branches'] / c['num_branches'] * 100
    lineas = c['covered_lines'] / c['num_statements'] * 100
    git = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    aprobadas = sum(v[0] for v in u['por_archivo'].values())
    total = sum(v[1] for v in u['por_archivo'].values())
    texto = ['# Informe de pruebas', '',
             'Generado por `python scripts/calidad/evidencias.py` el %s. Commit base `%s` con cambios locales. '
             'Python %s en %s.' % (datetime.now().strftime('%d/%m/%Y %H:%M'), git, platform.python_version(),
                                   platform.system()), '', '## Resumen', '',
             '| Tipo de prueba | Resultado | Estado | Evidencia |', '|---|---|---|---|',
             '| Unitarias (caja blanca) | %d de %d | %s | [unitarias.xml](unitarias.xml), [registro](registros/unitarias.txt) |'
             % (aprobadas, total, estado(u['ok'])),
             '| Caja negra | %d de %d | %s | [matriz](matriz_caja_negra.md) |' % (
                 r['caja_negra'][0], r['caja_negra'][1], estado(r['caja_negra'][0] == r['caja_negra'][1])),
             '| Lógica JavaScript | %d de %d archivos de prueba | %s | [registro](registros/javascript.txt) |' % (
                 sum(p['ok'] for p in js['pruebas']), len(js['pruebas']), estado(js['ok']))]
    if 'integracion' in r:
        i = r['integracion']
        texto.append('| Integración (Odoo y PostgreSQL reales) | %d de %d conjuntos; %d de %d casos verificados | %s | [carpeta](integracion/) |' % (
            sum(f['ok'] for f in i), len(i), sum(f['aprobados'] for f in i), sum(f['casos'] for f in i),
            estado(all(f['ok'] for f in i))))
    if 'rendimiento' in r:
        carga = r['rendimiento']['carga']
        texto.append('| Rendimiento: carga concurrente | %d de %d dentro del límite | %s | [carga.json](rendimiento/carga.json) |' % (
            sum(x['ok'] for x in carga['casos']), len(carga['casos']), estado(carga['ok'])))
        texto.append('| Rendimiento: volumen de datos | ver tabla | %s | [carpeta](rendimiento/) |' % estado(r['rendimiento']['volumen']['ok']))
    if 'pantallas' in r:
        p = r['pantallas']
        texto.append('| Sistema de extremo a extremo (pantallas) | %d capturas, %d errores | %s | [capturas](ui/) |' % (
            p['capturas'], len(p['errores']), estado(p['ok'])))
    texto += ['', '## Cobertura (caja blanca)', '',
              '| Código | Líneas | Ramas / funciones |', '|---|---|---|',
              '| Python (coverage.py, tres módulos) | **%.1f %%** (%d de %d) | ramas **%.1f %%** (%d de %d) |' % (
                  lineas, c['covered_lines'], c['num_statements'], ramas, c['covered_branches'], c['num_branches']),
              '| JavaScript de lógica (%d módulos) | **%s %%** (%d de %d) | funciones %s %% |' % (
                  len(js['archivos']), js['medidos']['pct_lineas'], js['medidos']['lineas'][0],
                  js['medidos']['lineas'][1], js['medidos']['pct_funciones']),
              '', 'Cobertura combinada Python (líneas y ramas): **%.1f %%**. Informe navegable en '
              '`cobertura_python_html/index.html`.' % c['percent_covered'], '',
              'No se miden con Node %d archivos de interfaz (componentes y pantallas); se comprueban con el '
              'recorrido de pantallas.' % len(js['sin_medir']), '', '### Módulos Python con menor cobertura', '',
              '| Archivo | Cobertura |', '|---|--:|']
    peores = sorted(u['archivos'].items(), key=lambda kv: kv[1]['summary']['percent_covered'])[:8]
    texto += ['| `%s` | %.1f %% |' % (a.replace('\\', '/'), d['summary']['percent_covered']) for a, d in peores]
    texto += ['', '## Pruebas unitarias por archivo', '', '| Archivo | Aprobadas | Total |', '|---|--:|--:|']
    texto += ['| `%s.py` | %d | %d |' % (a, v[0], v[1]) for a, v in sorted(u['por_archivo'].items())]
    if 'integracion' in r:
        texto += ['', '## Integración', '', 'Cada conjunto copia la base, actualiza los módulos, ejecuta y elimina la copia.',
                  '', '| Conjunto | Qué comprueba | Casos | Tiempo (s) | Estado |', '|---|---|--:|--:|---|']
        texto += ['| `prueba_%s` | %s | %s | %s | %s |' % (
            f['nombre'], f['descripcion'], '%d/%d' % (f['aprobados'], f['casos']) if f['casos'] else 'por código de salida',
            f['segundos'], estado(f['ok'])) for f in r['integracion']]
    if 'rendimiento' in r:
        texto += ['', '## Rendimiento', '', '### Carga concurrente', '',
                  'Criterio fijado de antemano: ningún fallo y percentil 95 bajo el límite. 100 peticiones por fila, '
                  'Odoo y cliente en el mismo equipo (sin red externa ni dibujo en el navegador).', '',
                  '| Operación | Usuarios | Fallos | p50 (ms) | p95 (ms) | Límite p95 | Peticiones/s | Estado |',
                  '|---|--:|--:|--:|--:|--:|--:|---|']
        texto += ['| %s | %d | %d | %s | %s | %d | %s | %s |' % (
            x['operacion'], x['usuarios'], x['fallos'], x['p50_ms'], x['p95_ms'], x['limite_p95_ms'],
            x['por_segundo'], estado(x['ok'])) for x in r['rendimiento']['carga']['casos']]
        volumen = SALIDA / 'rendimiento' / 'rendimiento_http.json'
        if volumen.exists():
            datos = json.loads(volumen.read_text(encoding='utf-8-sig'))
            texto += ['', '### Volumen de datos (20 repeticiones, un usuario)', '',
                      '| Operación | Mediana (ms) | p95 (ms) |', '|---|--:|--:|']
            texto += ['| `%s` | %.0f | %.0f |' % (n, percentil(v['ms'], .5), percentil(v['ms'], .95))
                      for n, v in datos.items() if isinstance(v, dict)]
    fallos = list(u['fallos'])
    fallos += ['integración: ' + f['nombre'] for f in r.get('integracion', []) if not f['ok']]
    fallos += ['pantallas: %s' % e for e in r.get('pantallas', {}).get('errores', [])]
    texto += ['', '## Fallos', '']
    texto += ['- ' + f for f in fallos] or ['Ninguno en esta ejecución.']
    texto += ['', '## Alcance y límites', '',
              '- Las unitarias usan un doble de Odoo en memoria; el comportamiento con ORM, permisos y SQL reales '
              'se comprueba en integración.',
              '- El rendimiento se mide en un solo equipo: sirve para comparar versiones, no para garantizar '
              'tiempos en producción.',
              '- No se prueban teléfonos físicos ni el envío real de notificaciones Web Push.']
    if 'pantallas' not in r:
        texto.append('- En esta ejecución no se incluyó el recorrido de pantallas (`--ui`).')
    (SALIDA / 'INFORME_PRUEBAS.md').write_text('\n'.join(texto) + '\n', encoding='utf-8')
    return fallos


def main():
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument('--sin-docker', action='store_true')
    opciones.add_argument('--ui', action='store_true')
    argumentos = opciones.parse_args()
    REGISTROS.mkdir(parents=True, exist_ok=True)
    r = {}
    if not argumentos.sin_docker:
        # Primero el rendimiento: su script mide la calidad del código y reescribe coverage.xml.
        r['rendimiento'] = rendimiento()
    r['unitarias'] = unitarias()
    r['caja_negra'] = matriz_caja_negra(r['unitarias']['casos'])
    r['javascript'] = javascript()
    if not argumentos.sin_docker:
        r['integracion'] = integracion()
        if argumentos.ui:
            r['pantallas'] = pantallas()
    fallos = informe(r)
    print('\nInforme: docs/pruebas/INFORME_PRUEBAS.md')
    ok = not fallos and r['javascript']['ok'] and all(
        parte['ok'] for parte in r.get('rendimiento', {}).values())
    print('Todo aprobado' if ok else 'Hay fallos: revise el informe')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
