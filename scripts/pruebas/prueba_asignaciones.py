# Prueba de integración en `odoo shell`, SOLO sobre la copia temporal. No hace commit.
# Programación de recorridos (fleet.recorrido.guardar_asignacion) con el ORM real.
import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError

assert env.cr.dbname == 'prueba_flota', 'Solo se permite la base temporal prueba_flota'
resultados = []
marca = env['fleet.vehicle.model.brand'].create({'name': 'AS'})
modelo = env['fleet.vehicle.model'].create({'name': 'AS', 'brand_id': marca.id})
# Las reglas de horario se prueban sin conductor; su obligatoriedad se comprueba aparte.
Rec = env['fleet.recorrido'].with_context(sin_conductor=True)
ahora = fields.Datetime.now().replace(microsecond=0)


def comprobar(codigo, caso, esperado, obtenido):
    resultados.append({'id': codigo, 'caso': caso, 'esperado': esperado, 'obtenido': obtenido,
                       'ok': esperado == obtenido})


def ruta(codigo, paradas=3):
    r = env['fleet.ruta'].create({'name': codigo, 'code': codigo, 'origen': 'A', 'destino': 'B',
                                  'estado': 'activa', 'duracion_estimada_min': 20})
    for i in range(paradas):
        env['fleet.parada'].create({'name': 'P%d' % i, 'ruta_id': r.id, 'secuencia': i + 1,
                                    'latitud': -1.25, 'longitud': -78.62 + i / 100,
                                    'minutos_desde_salida': i * 15, 'radio_proximidad_m': 50})
    return r


def vehiculo(placa, gps=True):
    return env['fleet.vehicle'].create({'model_id': modelo.id, 'license_plate': placa,
                                        'traccar_tracking_enabled': gps})


def intentar(datos, recorrido=False):
    """Devuelve (id, '') o (False, mensaje) sin dejar cambios a medias."""
    try:
        with env.cr.savepoint():
            return Rec.guardar_asignacion(datos, recorrido), ''
    except UserError as exc:
        return False, exc.args[0]


r1, r2, corta = ruta('AS-1'), ruta('AS-2'), ruta('AS-C', paradas=1)
v1, v2, sin_gps = vehiculo('AS-V1'), vehiculo('AS-V2'), vehiculo('AS-V3', gps=False)
salida = ahora + timedelta(days=3)


def datos(r=r1, v=v1, cuando=salida, conductor=False):
    return {'ruta_id': r.id, 'vehicle_id': v.id, 'fecha_inicio': cuando, 'conductor_id': conductor}


primero, mensaje = intentar(datos(conductor=env.uid))
rec = Rec.browse(primero)
comprobar('A01', 'Crea el recorrido programado', ('', 'programado'), (mensaje, rec.estado))
comprobar('A02', 'El fin cubre el horario de las paradas (30 min > 20 de la ruta)', 30,
          int((rec.fecha_fin_estimada - rec.fecha_inicio).total_seconds() / 60))
nuevo, mensaje = intentar(datos(r=r2, cuando=salida + timedelta(minutes=10)))
comprobar('A03', 'Rechaza el cruce de horario del vehículo', (False, True),
          (nuevo, mensaje.startswith('El vehículo ya está asignado')))
nuevo, mensaje = intentar(datos(v=v2, cuando=salida + timedelta(minutes=10), conductor=env.uid))
comprobar('A04', 'Rechaza el cruce de horario del conductor', (False, True),
          (nuevo, mensaje.startswith('El conductor ya está asignado')))
segundo, mensaje = intentar(datos(cuando=salida + timedelta(minutes=30)))
comprobar('A05', 'Permite salir justo cuando termina el anterior', (True, ''), (bool(segundo), mensaje))
mismo, mensaje = intentar(datos(r=r2, conductor=env.uid), primero)
comprobar('A06', 'Modificar no se cruza consigo mismo', (primero, '', r2.id), (mismo, mensaje, rec.ruta_id.id))
nuevo, mensaje = intentar(datos(cuando=salida + timedelta(minutes=20)), segundo)
comprobar('A07', 'Modificar tampoco puede crear un cruce', (False, True), (nuevo, 'asignado' in mensaje))
comprobar('A08', 'Rechaza salidas pasadas', True,
          'pasado' in intentar(datos(v=v2, cuando=ahora - timedelta(hours=1)))[1])
comprobar('A09', 'Rechaza vehículos sin seguimiento GPS', True,
          'seguimiento' in intentar(datos(v=sin_gps))[1])
comprobar('A10', 'Rechaza rutas con menos de dos paradas', True,
          'dos paradas' in intentar(datos(r=corta, v=v2))[1])
comprobar('A11', 'Exige ruta, vehículo y salida', True, 'Indique' in intentar({})[1])
rec.action_cancelar()
otro, mensaje = intentar(datos())
comprobar('A12', 'Un recorrido anulado libera el horario', (True, ''), (bool(otro), mensaje))
en_curso, _ = intentar(datos(v=v2, cuando=ahora))
Rec.browse(en_curso).action_iniciar()
comprobar('A13', 'No modifica un recorrido iniciado', True,
          'programado' in intentar(datos(v=v2, cuando=ahora + timedelta(days=1)), en_curso)[1])
comprobar('A14', 'Un recorrido en curso ocupa el vehículo', False, intentar(datos(v=v2, cuando=ahora))[0])

# ── Horario repetido ──
r3, v4, v5 = ruta('AS-H'), vehiculo('AS-V4'), vehiculo('AS-V5')
lunes = (ahora + timedelta(days=14 - ahora.weekday())).date()


def horario(**cambios):
    base = {'ruta_id': r3.id, 'desde': str(lunes), 'hasta': str(lunes + timedelta(days=6)), 'dias': [0, 1, 2],
            'excluir': [str(lunes + timedelta(days=1))],
            'salidas': [{'hora': '07:00', 'vehicle_id': v4.id}, {'hora': '09:00', 'vehicle_id': v4.id}]}
    base.update(cambios)
    return base


def rechazo(d, simular=True):
    try:
        with env.cr.savepoint():
            Rec.programar_horario(d, simular)
    except UserError:
        return True
    return False


previo = Rec.search_count([])
plan = Rec.programar_horario(horario(), True)
comprobar('H01', 'Revisar cuenta días elegidos sin el feriado y no crea nada', (4, 0, previo),
          (plan['crear'], len(plan['omitidos']), Rec.search_count([])))
hecho = Rec.programar_horario(horario(), False)
serie = Rec.search([('serie', '=', hecho['serie'])], order='fecha_inicio')
comprobar('H02', 'Crea un recorrido programado por salida y día', (4, ['programado']),
          (len(serie), list(set(serie.mapped('estado')))))
comprobar('H03', 'La hora es local de la ruta (07:00 Ecuador = 12:00 UTC)', (str(lunes), 12),
          (str(serie[0].fecha_inicio.date()), serie[0].fecha_inicio.hour))
repetido = Rec.programar_horario(horario(), True)
comprobar('H04', 'Repetirlo informa los cruces y no duplica', (0, 4, True),
          (repetido['crear'], len(repetido['omitidos']), 'asignado' in repetido['omitidos'][0]['motivo']))
comprobar('H05', 'No crea si nada es válido', True, rechazo(horario(), False))
juntas = Rec.programar_horario(horario(salidas=[{'hora': '15:00', 'vehicle_id': v5.id},
                                                {'hora': '15:10', 'vehicle_id': v5.id}]), True)
comprobar('H06', 'Detecta cruces entre las propias salidas', (2, 2), (juntas['crear'], len(juntas['omitidos'])))
chofer = Rec.programar_horario(horario(salidas=[{'hora': '18:00', 'vehicle_id': v4.id, 'conductor_id': env.uid},
                                                {'hora': '18:05', 'vehicle_id': v5.id, 'conductor_id': env.uid}]), True)
comprobar('H07', 'El conductor no puede estar en dos buses a la vez', True,
          chofer['omitidos'][0]['motivo'].startswith('El conductor'))
pasado = Rec.programar_horario(horario(desde=str(lunes - timedelta(days=28)), hasta=str(lunes - timedelta(days=22))), True)
comprobar('H08', 'No crea salidas pasadas', 0, pasado['crear'])
comprobar('H09', 'Limita periodo, salidas y total', (True, True, True),
          (rechazo(horario(hasta=str(lunes + timedelta(days=400)))),
           rechazo(horario(salidas=[{'hora': '07:00', 'vehicle_id': v4.id}] * 13)),
           rechazo(horario(hasta=str(lunes + timedelta(days=190)), dias=list(range(7)),
                           salidas=[{'hora': '%02d:00' % h, 'vehicle_id': v4.id} for h in range(2)]))))
comprobar('H10', 'Exige días y vehículo', (True, True),
          (rechazo(horario(dias=[])), rechazo(horario(salidas=[{'hora': '07:00'}]))))
anulados = Rec.anular_serie(serie[2].id)
comprobar('H11', 'Anula este y los siguientes, conserva los anteriores',
          (2, ['programado', 'programado', 'cancelado', 'cancelado']), (anulados, serie.mapped('estado')))
try:
    with env.cr.savepoint():
        Rec.anular_serie(segundo)
    suelto = False
except UserError:
    suelto = True
comprobar('H12', 'Un recorrido suelto no tiene horario que anular', True, suelto)

# ── Control de horarios ocupados ──
base = {'ruta_id': r3.id, 'vehicle_id': v5.id, 'fecha_inicio': salida + timedelta(days=60)}
ocupante = intentar(dict(base))[0]
mensaje = intentar(dict(base, fecha_inicio=base['fecha_inicio'] + timedelta(minutes=5)))[1]
comprobar('H13', 'El rechazo indica fecha, horas, ruta y bus que ocupan', (True, True, True),
          (' de ' in mensaje and ' a ' in mensaje, 'ruta "AS-H"' in mensaje, 'bus AS-V5' in mensaje))
try:
    with env.cr.savepoint():
        Rec.create(dict(base))
    directo = False
except UserError:
    directo = True
comprobar('H14', 'Tampoco se puede crear un cruce desde la ficha', True, directo)
dia = (base['fecha_inicio'] - timedelta(hours=5))
cruzado = horario(desde=str(dia.date()), hasta=str(dia.date()), dias=[dia.weekday()], excluir=[],
                  salidas=[{'hora': dia.strftime('%H:%M'), 'vehicle_id': v5.id},
                           {'hora': (dia + timedelta(hours=3)).strftime('%H:%M'), 'vehicle_id': v5.id}])
revision = Rec.programar_horario(cruzado, True)
comprobar('H15', 'La revisión marca el cruce como horario ocupado', (1, [True]),
          (revision['crear'], [o['ocupado'] for o in revision['omitidos']]))
comprobar('H16', 'Con cruces no crea nada sin confirmarlo', True, rechazo(cruzado, False))
comprobar('H17', 'Confirmado, crea solo las salidas libres', 1,
          Rec.programar_horario(dict(cruzado, solo_libres=True), False)['crear'])

env.cr.rollback()
print('RESULT:' + json.dumps({'casos': resultados, 'aprobadas': sum(c['ok'] for c in resultados),
                              'total': len(resultados)}, ensure_ascii=False, default=str))
