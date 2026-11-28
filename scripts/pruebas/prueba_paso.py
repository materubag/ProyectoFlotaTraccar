# Prueba de integración en `odoo shell`, SOLO sobre la copia temporal. No hace commit.
# Paradas detectadas cuando las posiciones llegan espaciadas, con el ORM real.
import json
import math
from datetime import timedelta

from odoo import fields

assert env.cr.dbname == 'prueba_flota', 'Solo se permite la base temporal prueba_flota'
LAT0, LON0, M = -1.34, -78.59, 6371000 * math.pi / 180
V = 28 / 3.6
resultados = []
marca = env['fleet.vehicle.model.brand'].create({'name': 'PS'})
modelo = env['fleet.vehicle.model'].create({'name': 'PS', 'brand_id': marca.id})


def geo(x, y=0):
    return LAT0 + y / M, LON0 + x / (M * math.cos(math.radians(LAT0)))


def comprobar(codigo, caso, esperado, obtenido):
    resultados.append({'id': codigo, 'caso': caso, 'esperado': esperado, 'obtenido': obtenido,
                       'ok': esperado == obtenido})


def preparar(codigo, puntos):
    ruta = env['fleet.ruta'].create({'name': codigo, 'code': codigo, 'origen': 'A', 'destino': 'B', 'estado': 'activa'})
    for i, (x, y) in enumerate(puntos):
        lat, lon = geo(x, y)
        env['fleet.parada'].create({'name': 'P%d' % (i + 1), 'ruta_id': ruta.id, 'secuencia': i + 1,
                                    'latitud': lat, 'longitud': lon, 'hora_prevista': 8 + i / 60,
                                    'radio_proximidad_m': 50, 'tolerancia_min': 2})
    veh = env['fleet.vehicle'].create({'model_id': modelo.id, 'license_plate': codigo, 'traccar_tracking_enabled': True})
    inicio = fields.Datetime.now().replace(microsecond=0) - timedelta(minutes=10)
    rec = env['fleet.recorrido'].create({'ruta_id': ruta.id, 'vehicle_id': veh.id, 'fecha_inicio': inicio})
    rec.action_iniciar(momento=inicio)
    return rec, inicio


def enviar(rec, inicio, segundo, x, y=0):
    lat, lon = geo(x, y)
    return env['fleet.posicion.gps'].registrar_posicion(
        rec.id, rec.vehicle_id.id, inicio + timedelta(seconds=segundo), lat, lon, velocidad_kmh=28)


def visitadas(rec):
    return sorted(rec.cumplimiento_parada_ids.filtered('cumplida').mapped('parada_id.name'))


def incidencias(rec, tipo, abiertas=False):
    env.flush_all()
    dominio = [('recorrido_id', '=', rec.id), ('tipo', '=', tipo)]
    if abiertas:
        dominio.append(('resuelta', '=', False))
    return env['fleet.incidencia'].search_count(dominio)


linea = [(i * 300, 0) for i in range(6)]
todas = ['P%d' % i for i in range(1, 7)]
for cada in (5, 30, 60, 90):
    rec, inicio = preparar('F%d' % cada, linea)
    for s in range(0, int(1500 / V) + cada, cada):
        enviar(rec, inicio, s, min(V * s, 1500))
    comprobar('P%d' % cada, 'Pasa por las 6 paradas enviando cada %d s' % cada, todas, visitadas(rec))

rec, inicio = preparar('HORA', linea)
for s in (0, 60, 120, 180, 194):
    enviar(rec, inicio, s, min(V * s, 1500))
c = rec.cumplimiento_parada_ids.filtered(lambda c: c.parada_id.name == 'P2')
comprobar('H1', 'Hora interpolada de una parada cruzada (error máximo 5 s)', True,
          abs((c.timestamp_llegada - inicio).total_seconds() - 300 / V) <= 5)
comprobar('H2', 'Se marca como estimada', True, c.llegada_estimada)
comprobar('H3', 'La primera lectura dentro del radio es medida', False,
          rec.cumplimiento_parada_ids.filtered(lambda c: c.parada_id.name == 'P1').llegada_estimada)
comprobar('H4', 'Sin incidencias de parada omitida', 0, incidencias(rec, 'parada_omitida'))

rec, inicio = preparar('LARGO', linea)
enviar(rec, inicio, 0, 0)
enviar(rec, inicio, 200, 1200)
comprobar('L1', 'Un hueco de 200 s no se rellena', ['P1', 'P5'], visitadas(rec))

rec, inicio = preparar('FUERA', linea)
enviar(rec, inicio, 0, 0)
enviar(rec, inicio, 60, 300, 250)   # a 250 m de la ruta
enviar(rec, inicio, 120, 900)
comprobar('F1', 'Con una lectura fuera de la ruta no se dan por visitadas las intermedias', ['P1', 'P4'], visitadas(rec))

rec, inicio = preparar('ATRASO', linea)
enviar(rec, inicio, 0, 0)
enviar(rec, inicio, 180, 900)
rec.revisar_paradas_pendientes(inicio + timedelta(seconds=185))
antes = incidencias(rec, 'parada_omitida', abiertas=True)
enviar(rec, inicio, 90, 450)        # llega tarde la lectura intermedia
comprobar('A1', 'Una lectura atrasada completa los dos tramos', ['P1', 'P2', 'P3', 'P4'], visitadas(rec))
comprobar('A2', 'Se resuelven las omisiones que había alertado', (True, 0),
          (antes > 0, incidencias(rec, 'parada_omitida', abiertas=True)))

rec, inicio = preparar('LAZO', [(0, 0), (600, 0), (600, 400), (300, 400), (300, 30)])
enviar(rec, inicio, 10, 0)
enviar(rec, inicio, 50, 300, 0)
rec.revisar_paradas_pendientes(inicio + timedelta(seconds=60))
comprobar('Z1', 'Pasar junto a una parada posterior no la marca', ['P1'], visitadas(rec))
comprobar('Z2', 'Ni da por omitidas las intermedias', 0, incidencias(rec, 'parada_omitida'))
for s, x, y in ((80, 600, 0), (140, 600, 400), (180, 300, 400), (230, 300, 30)):
    enviar(rec, inicio, s, x, y)
comprobar('Z3', 'Al recorrer la ruta se marca en su turno', ['P1', 'P2', 'P3', 'P4', 'P5'], visitadas(rec))

rec, inicio = preparar('REPITE', linea)
for _ in range(3):
    enviar(rec, inicio, 0, 0)
    enviar(rec, inicio, 60, 450)
rec.posicion_ids.detectar_desviacion()
comprobar('R1', 'Reprocesar no cambia las visitas', ['P1', 'P2'], visitadas(rec))

env.cr.rollback()
print('RESULT:' + json.dumps({'casos': resultados, 'aprobadas': sum(c['ok'] for c in resultados),
                              'total': len(resultados)}, ensure_ascii=False, default=str))
