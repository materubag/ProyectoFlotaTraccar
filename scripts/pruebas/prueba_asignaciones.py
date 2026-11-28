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
Rec = env['fleet.recorrido']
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
                                    'hora_prevista': 8 + i / 4, 'radio_proximidad_m': 50})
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

env.cr.rollback()
print('RESULT:' + json.dumps({'casos': resultados, 'aprobadas': sum(c['ok'] for c in resultados),
                              'total': len(resultados)}, ensure_ascii=False, default=str))
