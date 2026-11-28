# Prueba de integración en `odoo shell`, SOLO sobre la copia temporal. No hace commit.
# Alcance y permisos de la aplicación móvil con el ORM real.
import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError

assert env.cr.dbname == 'prueba_flota', 'Solo se permite la base temporal prueba_flota'
resultados = []
App = env['fleet.mobile.app']
Users = env['res.users'].with_context(no_reset_password=True)
marca = env['fleet.vehicle.model.brand'].create({'name': 'AP'})
modelo = env['fleet.vehicle.model'].create({'name': 'AP', 'brand_id': marca.id})
ahora = fields.Datetime.now().replace(microsecond=0)


def comprobar(codigo, caso, esperado, obtenido):
    resultados.append({'id': codigo, 'caso': caso, 'esperado': esperado, 'obtenido': obtenido,
                       'ok': esperado == obtenido})


def falla(funcion):
    try:
        with env.cr.savepoint():
            funcion()
    except Exception as exc:  # noqa: BLE001
        return type(exc).__name__
    return ''


def usuario(login, grupo='fleet_rutas.group_mobile_user'):
    return Users.create({'name': 'Persona ' + login, 'login': login, 'groups_id': [(6, 0, [
        env.ref('base.group_portal').id, env.ref(grupo).id])]})


def ruta(codigo, publicada=True):
    r = env['fleet.ruta'].create({'name': codigo, 'code': codigo, 'origen': 'A', 'destino': 'B',
                                  'estado': 'activa', 'publicada_app': publicada, 'duracion_estimada_min': 20})
    for i in range(3):
        env['fleet.parada'].create({'name': '%s-P%d' % (codigo, i + 1), 'ruta_id': r.id, 'secuencia': i + 1,
                                    'latitud': -1.25, 'longitud': -78.62 + i / 200,
                                    'hora_prevista': 8 + i / 12, 'radio_proximidad_m': 50})
    return r


def recorrido(r, placa, minutos=0, iniciar=False):
    veh = env['fleet.vehicle'].create({'model_id': modelo.id, 'license_plate': placa, 'traccar_tracking_enabled': True})
    rec = env['fleet.recorrido'].create({'ruta_id': r.id, 'vehicle_id': veh.id,
                                         'fecha_inicio': ahora + timedelta(minutes=minutos)})
    if iniciar:
        rec.action_iniciar()
    return rec


ana, luis = usuario('ap_ana'), usuario('ap_luis')
publica, otra, oculta = ruta('AP-1'), ruta('AP-2'), ruta('AP-X', publicada=False)
viaje = recorrido(publica, 'AP-001', iniciar=True)
env['fleet.posicion.gps'].registrar_posicion(viaje.id, viaje.vehicle_id.id, fields.Datetime.now(), -1.25, -78.62,
                                             velocidad_kmh=20)
proximo = recorrido(otra, 'AP-002', minutos=40)
secreto = recorrido(oculta, 'AP-003', iniciar=True)


def estado(u):
    return App._estado(u)


def fila(u, r):
    return next((x for x in estado(u)['routes'] if x['id'] == r.id), None)


comprobar('E1', 'Ve las rutas publicadas y no las ocultas', (True, True, None),
          (bool(fila(ana, publica)), bool(fila(ana, otra)), fila(ana, oculta)))
comprobar('E2', 'Al inicio no sigue ninguna ni recibe vehículos o avisos', (False, 0, 0),
          (fila(ana, publica)['followed'], len(estado(ana)['vehicles']), len(estado(ana)['incidents'])))
comprobar('E3', 'Indica recorridos en curso y próxima salida', (1, True),
          (fila(ana, publica)['live'], bool(fila(ana, otra)['next'])))
App._seguir(ana, publica.id, True)
env.invalidate_all()
comprobar('S1', 'Seguir una ruta', (True, False), (fila(ana, publica)['followed'], fila(luis, publica)['followed']))
vehiculos = estado(ana)['vehicles']
comprobar('S2', 'Recibe el vehículo de la ruta seguida', [publica.id], [v['route_id'] for v in vehiculos])
comprobar('S3', 'No se envía ningún dato del conductor', False,
          any('conductor' in k or 'driver' in k for k in json.dumps(estado(ana)).lower().split('"')[1::2]))
comprobar('S4', 'No puede seguir una ruta oculta', 'UserError', falla(lambda: App._seguir(ana, oculta.id, True)))
comprobar('S5', 'No puede abrir el detalle de una ruta oculta', False, App._detalle_ruta(ana, oculta.id))
detalle = App._detalle_ruta(luis, publica.id)
comprobar('D1', 'Puede consultar una ruta publicada sin seguirla', (1, 1, True),
          (len(detalle['vehicles']), len(detalle['schedule']), len(detalle['path']) >= 2))

env['fleet.incidencia'].create({'recorrido_id': viaje.id, 'tipo': 'retraso', 'timestamp': ahora,
                                'descripcion': 'x', 'parada_id': publica.parada_ids[0].id})
antiguo = recorrido(publica, 'AP-004', minutos=-60 * 48)
env['fleet.incidencia'].create({'recorrido_id': antiguo.id, 'tipo': 'retraso',
                                'timestamp': ahora - timedelta(hours=48), 'descripcion': 'vieja'})
env['fleet.incidencia'].create({'recorrido_id': secreto.id, 'tipo': 'retraso', 'timestamp': ahora, 'descripcion': 'y'})
env.invalidate_all()
avisos = estado(ana)['incidents']
comprobar('A1', 'Solo avisos vigentes de rutas seguidas, con la parada', (1, 'AP-1-P1'),
          (len(avisos), avisos[0]['stop'] if avisos else None))
comprobar('A2', 'Quien no sigue la ruta no recibe sus avisos', 0, len(estado(luis)['incidents']))

historial = App._historial(ana, 0)['items']
comprobar('H1', 'Historial solo de rutas seguidas, sin programados ni antiguos', [viaje.id], [h['id'] for h in historial])
comprobar('H2', 'En curso no muestra distancia', None, historial[0]['distance'])
comprobar('H3', 'No puede ver la traza sin seguir la ruta', False, App._traza(luis, viaje.id))
comprobar('H4', 'Ve la traza de su ruta', 1, len(App._traza(ana, viaje.id)['points']))
publica.publicada_app = False
env.invalidate_all()
comprobar('P1', 'Al ocultar la ruta desaparece para sus seguidores', (None, 0, False),
          (fila(ana, publica), len(estado(ana)['vehicles']), App._traza(ana, viaje.id)))
publica.publicada_app = True
App._seguir(ana, publica.id, False)
env.invalidate_all()
comprobar('P2', 'Dejar de seguir', False, fila(ana, publica)['followed'])
comprobar('R1', 'Los métodos no se pueden invocar por RPC', True,
          falla(lambda: env['fleet.mobile.app'].with_user(ana)._estado(ana)) == ''
          and not [n for n in vars(type(App)) if n in ('estado', 'seguir', 'historial')])

env.cr.rollback()
print('RESULT:' + json.dumps({'casos': resultados, 'aprobadas': sum(c['ok'] for c in resultados),
                              'total': len(resultados)}, ensure_ascii=False, default=str))
