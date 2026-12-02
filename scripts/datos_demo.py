# -*- coding: utf-8 -*-
"""
Datos de demostración para ver los indicadores y probar la aplicación.

Se ejecuta dentro de `odoo shell` mediante scripts/datos_demo.sh o datos_demo.ps1.
Todo queda marcado como SIMULADO y bajo el prefijo SEED-/SIM-, y se puede borrar
sin tocar los datos reales. No es evidencia de calidad del sistema.

Variables: DEMO_ACCION (crear | vivo | borrar | estado), DEMO_DIAS, DEMO_MINUTOS, DEMO_CLAVE.
"""
import json
import math
import os
import random
import secrets
import time as reloj
from datetime import datetime, time, timedelta

import pytz

from odoo import fields

ACCION = os.environ.get('DEMO_ACCION') or 'estado'
DIAS = max(1, min(int(os.environ.get('DEMO_DIAS') or 21), 60))
MINUTOS = max(1, min(int(os.environ.get('DEMO_MINUTOS') or 20), 180))
ZONA = pytz.timezone('America/Guayaquil')
PREFIJO, PLACA, MARCA = 'SEED-', 'SIM-', 'Demostración (simulado)'
CONDUCTOR, ESTUDIANTE = 'demo.conductor@trazabus.local', 'demo.estudiante@trazabus.local'
CADA_S = 20
AHORA = fields.Datetime.now().replace(microsecond=0)
azar = random.Random(741)

# Coordenadas aproximadas de Ambato; son puntos de ejemplo, no recorridos oficiales.
CAMPUS = ('Campus Huachi', -1.2686, -78.6246)
RUTAS = [
    ('01', 'Izamba - Campus Huachi', [('Parque de Izamba', -1.2236, -78.5912), ('El Pisque', -1.2318, -78.6030),
                                      ('Terminal Terrestre', -1.2352, -78.6158), ('Parque Cevallos', -1.2412, -78.6272),
                                      ('Av. Atahualpa', -1.2560, -78.6270), CAMPUS]),
    ('02', 'Ficoa - Campus Huachi', [('Ficoa', -1.2405, -78.6446), ('Miraflores', -1.2448, -78.6360),
                                     ('Mercado Modelo', -1.2425, -78.6288), ('Redondel de Huachi', -1.2548, -78.6243),
                                     CAMPUS]),
    ('03', 'Pishilata - Campus Huachi', [('Pishilata', -1.2640, -78.5985), ('Terremoto', -1.2598, -78.6082),
                                         ('Parque 12 de Noviembre', -1.2436, -78.6240),
                                         ('Colegio Guayaquil', -1.2553, -78.6205), CAMPUS]),
    ('04', 'Santa Rosa - Campus Huachi', [('Santa Rosa', -1.2884, -78.6580), ('Huachi Grande', -1.2905, -78.6360),
                                          ('Terremoto Sur', -1.2812, -78.6290), CAMPUS]),
]
SALIDAS = (time(7, 0), time(13, 0))
ESCENARIOS = (['normal'] * 11 + ['retraso'] * 3 + ['omitida'] * 2 + ['desvio'] * 2
              + ['senal'] + ['velocidad'] + ['incompleto'])


def rutas_demo():
    return env['fleet.ruta'].search([('code', '=like', PREFIJO + '%')], order='code')


def vehiculos_demo():
    return env['fleet.vehicle'].with_context(active_test=False).search([('license_plate', '=like', PLACA + '%')])


def recorridos_demo(dominio=()):
    return env['fleet.recorrido'].search([('ruta_id', 'in', rutas_demo().ids)] + list(dominio))


def metros(a, b):
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(x, math.radians(b[0] - a[0])) * 6371000


def utc(dia, hora):
    return ZONA.localize(datetime.combine(dia, hora)).astimezone(pytz.utc).replace(tzinfo=None)


def usuario(login, nombre, grupo, clave):
    Users = env['res.users'].with_context(no_reset_password=True, active_test=False)
    existente = Users.search([('login', '=', login)], limit=1)
    valores = {'active': True, 'password': clave, 'app_cambiar_clave': False, 'tz': ZONA.zone,
               'lang': env.user.lang}
    if existente:
        existente.write(valores)
        return existente
    return Users.create(dict(valores, name=nombre, login=login, groups_id=[(6, 0, [
        env.ref('base.group_portal').id, env.ref(grupo).id])]))


def crear_rutas():
    rutas = env['fleet.ruta']
    for numero, nombre, puntos in RUTAS:
        tramos = [metros(a[1:], b[1:]) for a, b in zip(puntos, puntos[1:])]
        minutos = [0]
        for tramo in tramos:  # 18 km/h con la detención incluida
            minutos.append(minutos[-1] + max(2, round(tramo / 300)))
        ruta = env['fleet.ruta'].create({
            'name': '[DEMO] ' + nombre, 'code': PREFIJO + numero, 'origen': puntos[0][0],
            'destino': puntos[-1][0], 'estado': 'activa', 'publicada_app': True,
            'duracion_estimada_min': minutos[-1], 'distancia_estimada_km': round(sum(tramos) / 1000, 2)})
        for i, (parada, lat, lng) in enumerate(puntos):
            env['fleet.parada'].create({
                'name': parada, 'ruta_id': ruta.id, 'secuencia': i + 1, 'latitud': lat, 'longitud': lng,
                'minutos_desde_salida': minutos[i], 'radio_proximidad_m': 60})
        rutas |= ruta
    return rutas


def crear_vehiculos(cantidad):
    marca = env['fleet.vehicle.model.brand'].search([('name', '=', MARCA)], limit=1) \
        or env['fleet.vehicle.model.brand'].create({'name': MARCA})
    modelo = env['fleet.vehicle.model'].search([('brand_id', '=', marca.id)], limit=1) \
        or env['fleet.vehicle.model'].create({'name': 'Bus', 'brand_id': marca.id})
    return [env['fleet.vehicle'].create({'model_id': modelo.id, 'license_plate': '%s%d' % (PLACA, 101 + i),
                                         'traccar_tracking_enabled': True}) for i in range(cantidad)]


def lecturas(recorrido, inicio, escenario='normal', hasta=None):
    """Posiciones a lo largo de las paradas, con las variaciones del escenario."""
    paradas = recorrido.ruta_id.parada_ids.sorted('secuencia')
    ritmo = azar.uniform(1.35, 1.7) if escenario == 'retraso' else azar.uniform(0.94, 1.06)
    saltada = azar.randrange(1, len(paradas) - 1) if escenario == 'omitida' else None
    ultimo = len(paradas) - 2 if escenario == 'incompleto' else len(paradas) - 1
    momento, salida = inicio, []
    for i in range(ultimo):
        a, b = paradas[i], paradas[i + 1]
        origen, destino = (a.latitud, a.longitud), (b.latitud, b.longitud)
        duracion = max(60, (b.minutos_desde_salida - a.minutos_desde_salida) * 60 * ritmo)
        pasos = max(2, int(duracion // CADA_S))
        for paso in range(0 if i == 0 else 1, pasos + 1):
            f = paso / pasos
            lat = origen[0] + (destino[0] - origen[0]) * f + azar.uniform(-4e-5, 4e-5)
            lng = origen[1] + (destino[1] - origen[1]) * f + azar.uniform(-4e-5, 4e-5)
            # Rodeo alrededor de una parada (no se visita) o fuera del corredor.
            if saltada is not None and (i + 1 == saltada and f > .6 or i == saltada and f < .4):
                lat += 0.0017
            if escenario == 'desvio' and i == 1 and .2 < f < .85:
                lng += 0.0034 * math.sin(math.pi * (f - .2) / .65)
            instante = momento + timedelta(seconds=duracion * f)
            if escenario == 'senal' and i == 1 and .1 < f < .95 and duracion > 220:
                continue
            velocidad = round(max(6.0, metros(origen, destino) / duracion * 3.6 + azar.uniform(-4, 5)), 2)
            if escenario == 'velocidad' and i == 1 and .4 < f < .6:
                velocidad = round(azar.uniform(66, 78), 2)
            salida.append((instante, round(lat, 7), round(lng, 7), velocidad))
        momento += timedelta(seconds=duracion)
    return [p for p in salida if hasta is None or p[0] <= hasta]


def valores_posicion(recorrido, instante, lat, lng, velocidad):
    nudos = velocidad / 1.852
    # Una de cada 250 lecturas difiere del origen, para que la exactitud no sea perfecta.
    if azar.random() < 0.004:
        nudos += 1
    return {
        'recorrido_id': recorrido.id, 'vehicle_id': recorrido.vehicle_id.id, 'timestamp': instante,
        'latitud': lat, 'longitud': lng, 'velocidad_kmh': velocidad, 'precision_m': round(azar.uniform(4, 15), 1),
        'fuente': 'simulado', 'payload_origen': json.dumps({
            'simulado': True, 'latitude': lat, 'longitude': lng, 'speed': nudos,
            'fixTime': instante.isoformat() + 'Z'})}


def nuevo(ruta, vehiculo, inicio, conductor=None):
    fin = inicio + timedelta(minutes=ruta.duracion_estimada_min)
    return env['fleet.recorrido'].create({
        'ruta_id': ruta.id, 'vehicle_id': vehiculo.id, 'conductor_id': conductor.id if conductor else False,
        'fecha_inicio': inicio, 'fecha_fin_estimada': fin, 'simulado': True})


def terminar_recorrido(recorrido, inicio, escenario):
    recorrido.action_iniciar(momento=inicio)
    puntos = lecturas(recorrido, inicio, escenario)
    env['fleet.posicion.gps'].create([valores_posicion(recorrido, *p) for p in puntos])
    recorrido.invalidate_recordset(['posicion_ids'])
    if escenario == 'velocidad':
        pico = max(puntos, key=lambda p: p[3])
        env['fleet.incidencia'].crear_incidencia_velocidad(
            recorrido.id, pico[3], 50.0, latitud=pico[1], longitud=pico[2], timestamp=pico[0])
    recorrido.action_completar(momento=puntos[-1][0] + timedelta(seconds=30))


def validar_incidencias(recorrido):
    """Parte de los eventos queda validada, resuelta o justificada, como tras una revisión."""
    for incidencia in recorrido.incidencia_ids:
        sorteo = azar.random()
        if sorteo < .6:
            incidencia.validacion = 'verdadero'
        elif sorteo < .68:
            incidencia.validacion = 'falso'
        if recorrido.fecha_inicio < AHORA - timedelta(days=5) and azar.random() < .6:
            incidencia.write({'resuelta': True, 'notas_resolucion': 'Revisada (dato simulado).'})
        elif recorrido.conductor_id and incidencia.validacion != 'falso' and azar.random() < .4:
            incidencia.write({
                'justificacion': 'Tráfico por obras en la vía (dato simulado).',
                'justificacion_fecha': incidencia.timestamp, 'justificacion_user_id': recorrido.conductor_id.id})
    env['fleet.metricas.recorrido'].sudo().calcular_para_recorrido(recorrido.id)


def en_vivo(ruta, vehiculo, conductor, minutos_previos=5):
    inicio = AHORA - timedelta(minutes=minutos_previos)
    recorrido = nuevo(ruta, vehiculo, inicio, conductor)
    recorrido.action_iniciar(momento=inicio)
    for punto in lecturas(recorrido, inicio, hasta=AHORA):
        env['fleet.posicion.gps'].create(valores_posicion(recorrido, *punto)).detectar_desviacion()
    return recorrido


def crear():
    if rutas_demo():
        raise SystemExit('Ya existen datos de demostración. Ejecute primero la acción «borrar».')
    clave = os.environ.get('DEMO_CLAVE') or secrets.token_urlsafe(9)
    if len(clave) < 8:
        raise SystemExit('DEMO_CLAVE necesita 8 caracteres o más.')
    conductor = usuario(CONDUCTOR, 'Conductor de demostración', 'fleet_rutas.group_mobile_driver', clave)
    estudiante = usuario(ESTUDIANTE, 'Estudiante de demostración', 'fleet_rutas.group_mobile_user', clave)
    rutas = crear_rutas()
    vehiculos = crear_vehiculos(len(rutas) + 1)
    hoy = pytz.utc.localize(AHORA).astimezone(ZONA).date()

    hechos = 0
    for atras in range(DIAS, -1, -1):
        dia = hoy - timedelta(days=atras)
        if dia.weekday() >= 5:
            continue
        for n, (ruta, vehiculo) in enumerate(zip(rutas, vehiculos)):
            for turno, hora in enumerate(SALIDAS):
                inicio = utc(dia, hora) + timedelta(seconds=azar.randrange(-60, 240))
                if inicio > AHORA - timedelta(hours=2):
                    continue
                escenario = azar.choice(ESCENARIOS)
                # El conductor de demostración hace la ruta 1 por la mañana y la 2 por la tarde.
                propio = conductor if (n, turno) in ((0, 0), (1, 1)) else None
                recorrido = nuevo(ruta, vehiculo, inicio, propio)
                terminar_recorrido(recorrido, inicio, escenario)
                validar_incidencias(recorrido)
                hechos += 1
        env.cr.commit()
        print('  %s: %d recorridos acumulados' % (dia, hechos))

    # Ahora mismo: dos buses en ruta, uno del conductor de demostración.
    en_vivo(rutas[0], vehiculos[0], conductor)
    en_vivo(rutas[2], vehiculos[2], None, minutos_previos=8)
    # Por salir hoy y el horario de las próximas dos semanas.
    nuevo(rutas[1], vehiculos[4], AHORA + timedelta(minutes=25), conductor)
    futuros = 1
    for adelante in range(1, 15):
        dia = hoy + timedelta(days=adelante)
        if dia.weekday() >= 5:
            continue
        for ruta, vehiculo, hora, propio in ((rutas[0], vehiculos[0], SALIDAS[0], conductor),
                                             (rutas[1], vehiculos[1], SALIDAS[1], conductor),
                                             (rutas[2], vehiculos[2], SALIDAS[0], None),
                                             (rutas[3], vehiculos[3], SALIDAS[1], None)):
            nuevo(ruta, vehiculo, utc(dia, hora), propio)
            futuros += 1
    rutas[:2].write({'mobile_user_ids': [(4, estudiante.id)]})
    env['fleet.mobile.parada'].create({'user_id': estudiante.id, 'ruta_id': rutas[0].id,
                                       'parada_id': rutas[0].parada_ids.sorted('secuencia')[-2].id})
    env.cr.commit()
    print('\nListo: %d rutas, %d vehículos, %d recorridos terminados, 2 en curso y %d programados.'
          % (len(rutas), len(vehiculos), hechos, futuros))
    print('Cuentas de la app (/flota/app):\n  %s\n  %s' % (CONDUCTOR, ESTUDIANTE))
    if os.environ.get('DEMO_CLAVE'):
        print('  Contraseña: la indicada en DEMO_CLAVE.')
    else:
        print('  Contraseña (anótela, no se vuelve a mostrar): %s' % clave)
    print('Para ver los buses moverse, ejecute la acción «vivo».')


def vivo():
    """Mueve los recorridos de demostración en curso en tiempo real."""
    rutas = rutas_demo()
    if not rutas:
        raise SystemExit('No hay datos de demostración. Ejecute primero la acción «crear».')
    conductor = env['res.users'].search([('login', '=', CONDUCTOR)], limit=1)
    # Se parte de recorridos nuevos para que la posición corresponda a la hora actual.
    for anterior in recorridos_demo([('estado', '=', 'en_curso')]):
        anterior.action_completar()
    vehiculos = vehiculos_demo().sorted('license_plate')
    activos = [en_vivo(rutas[0], vehiculos[0], conductor, 2), en_vivo(rutas[2], vehiculos[2], None, 4)]
    pendientes = {r.id: [p for p in lecturas(r, r.fecha_inicio_real) if p[0] > AHORA] for r in activos}
    env.cr.commit()
    print('Moviendo %d buses durante %d min. Ctrl+C para detener.' % (len(activos), MINUTOS))
    fin = fields.Datetime.now() + timedelta(minutes=MINUTOS)
    while any(pendientes.values()) and fields.Datetime.now() < fin:
        reloj.sleep(5)
        ahora = fields.Datetime.now()
        env.invalidate_all()
        for recorrido in activos:
            if recorrido.estado != 'en_curso':
                pendientes[recorrido.id] = []  # lo finalizó el conductor desde la app
                continue
            cola = pendientes[recorrido.id]
            while cola and cola[0][0] <= ahora:
                env['fleet.posicion.gps'].create(valores_posicion(recorrido, *cola.pop(0))).detectar_desviacion()
            if not cola:
                recorrido.action_completar()
                print('  %s terminado' % recorrido.ruta_id.name)
        env.cr.commit()
    print('Fin del movimiento.')


def borrar():
    rutas, vehiculos = rutas_demo(), vehiculos_demo()
    recorridos = env['fleet.recorrido'].search(
        ['|', ('ruta_id', 'in', rutas.ids), ('vehicle_id', 'in', vehiculos.ids)])
    reales = recorridos.filtered(lambda r: not r.simulado)
    if reales:
        raise SystemExit('Hay %d recorridos NO simulados sobre rutas o vehículos de demostración: '
                         'revíselos antes de borrar. No se cambió nada.' % len(reales))
    total = len(recorridos)
    env['fleet.posicion.gps'].search(
        ['|', ('recorrido_id', 'in', recorridos.ids), ('vehicle_id', 'in', vehiculos.ids)]).unlink()
    recorridos.mapped('incidencia_ids').unlink()
    recorridos.mapped('cumplimiento_parada_ids').unlink()
    recorridos.unlink()
    env['fleet.mobile.parada'].search([('ruta_id', 'in', rutas.ids)]).unlink()
    env['fleet.parada'].with_context(active_test=False).search([('ruta_id', 'in', rutas.ids)]).unlink()
    cantidad = len(rutas)
    rutas.unlink()
    modelos = vehiculos.mapped('model_id')
    vehiculos.unlink()
    marcas = modelos.mapped('brand_id')
    modelos.unlink()
    marcas.unlink()
    for cuenta in env['res.users'].with_context(active_test=False).search(
            [('login', 'in', [CONDUCTOR, ESTUDIANTE])]):
        try:
            with env.cr.savepoint():
                cuenta.unlink()
        except Exception:  # noqa: BLE001 - si algo la referencia, se desactiva
            cuenta.active = False
    env.cr.commit()
    print('Borrados %d recorridos, %d rutas y las cuentas de demostración.' % (total, cantidad))


def estado():
    print('Rutas de demostración: %d' % len(rutas_demo()))
    for clave, nombre in env['fleet.recorrido']._fields['estado'].selection:
        print('  %-16s %d' % (nombre, len(recorridos_demo([('estado', '=', clave)]))))


ACCIONES = {'crear': crear, 'vivo': vivo, 'borrar': borrar, 'estado': estado}
if ACCION not in ACCIONES:
    raise SystemExit('Acción no válida. Use: ' + ', '.join(ACCIONES))
try:
    ACCIONES[ACCION]()
    print('DEMO_OK')
except KeyboardInterrupt:
    env.cr.rollback()
    print('Detenido.')
