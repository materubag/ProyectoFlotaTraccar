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

# ── Mi parada, estimación y aviso de llegada ──
Pref, Entrega = env['fleet.mobile.parada'], env['fleet.mobile.delivery']
larga = ruta('AP-L')
for i, p in enumerate(larga.parada_ids.sorted('secuencia')):
    p.write({'latitud': -1.25, 'longitud': -78.62 + i / 100, 'hora_prevista': 8 + i * 3 / 60})
env['fleet.parada'].create({'name': 'AP-L-P4', 'ruta_id': larga.id, 'secuencia': 4, 'latitud': -1.25,
                            'longitud': -78.59, 'hora_prevista': 8 + 9 / 60, 'radio_proximidad_m': 50})
paradas = larga.parada_ids.sorted('secuencia')
comprobar('M1', 'No admite una parada de otra ruta', 'UserError',
          falla(lambda: App._elegir_parada(ana, larga.id, publica.parada_ids[0].id, True, 5)))
comprobar('M2', 'No admite anticipaciones arbitrarias', 'UserError',
          falla(lambda: App._elegir_parada(ana, larga.id, paradas[2].id, True, 600)))
App._elegir_parada(ana, larga.id, paradas[1].id, True, 5)
App._elegir_parada(ana, larga.id, paradas[2].id, True, 10)
env.invalidate_all()
comprobar('M3', 'Una sola parada por ruta y elegirla sigue la ruta', (1, paradas[2].id, True),
          (Pref.search_count([('user_id', '=', ana.id)]), fila(ana, larga)['my_stop'], fila(ana, larga)['followed']))
comprobar('M4', 'La elección es de cada usuario', None, fila(luis, larga)['my_stop'])

push = env['fleet.mobile.push'].create({'user_id': ana.id, 'endpoint': 'https://fcm.googleapis.com/fcm/send/x',
                                        'subscription': '{}'})
bus = recorrido(larga, 'AP-009')
inicio = ahora - timedelta(minutes=4)
bus.write({'fecha_inicio': inicio})
bus.action_iniciar(momento=inicio)
largo_tramo = 1112  # metros entre paradas; el horario pide 3 minutos
for s in range(0, 241, 30):  # a la mitad de la velocidad prevista
    metros = s * largo_tramo / 360
    env['fleet.posicion.gps'].registrar_posicion(bus.id, bus.vehicle_id.id, inicio + timedelta(seconds=s),
                                                 -1.25, -78.62 + metros / largo_tramo / 100, velocidad_kmh=11)
filas = bus.estimar_llegadas(ahora=ahora)['paradas']
pendientes = [f for f in filas if f['estimada']]
tramos = [int((b['estimada'] - a['estimada']).total_seconds()) for a, b in zip(pendientes, pendientes[1:])]
comprobar('T1', 'Un bus lento alarga también los tramos siguientes (horario: 180 s)', (True, True),
          (bool(tramos) and tramos[0] > 220, len(tramos) < 2 or 180 < tramos[1] < tramos[0]))
informativo = {'tramos_estimados_s': tramos, 'horario_s': 180}
tarde = bus.estimar_llegadas(ahora=ahora + timedelta(seconds=100 + (pendientes[0]['estimada'] - ahora).total_seconds()))
comprobar('T2', 'Pasada la hora sin señal que lo confirme, lo advierte', True,
          any(f['por_confirmar'] for f in tarde['paradas']) or tarde['motivo'] == 'Señal sin actualizar')

faltan = next(f['minutos'] for f in filas if f['id'] == paradas[2].id)
informativo['minutos_hasta_mi_parada'] = faltan
App._elegir_parada(ana, larga.id, paradas[2].id, True, 3)
comprobar('N1', 'No avisa antes de la anticipación elegida', 0 if faltan > 3 else 1, Pref._encolar_llegadas(ahora=ahora))
App._elegir_parada(ana, larga.id, paradas[1].id, True, 15)
comprobar('N2', 'Avisa cuando falta menos de lo elegido', 1, Pref._encolar_llegadas(ahora=ahora))
comprobar('N3', 'No repite el aviso', 0, Pref._encolar_llegadas(ahora=ahora))
entrega = Entrega.search([('push_id', '=', push.id), ('recorrido_id', '=', bus.id)])
mensaje = entrega._mensaje(fields.Datetime.now())
comprobar('N4', 'El mensaje indica la parada', True, bool(mensaje) and paradas[1].name in mensaje['body'])
App._elegir_parada(ana, larga.id, paradas[1].id, False, 15)
comprobar('N5', 'Si desactiva el aviso, lo pendiente se descarta', None, entrega._mensaje(fields.Datetime.now()))
bus.write({'simulado': True})
App._elegir_parada(ana, larga.id, paradas[2].id, True, 15)
comprobar('N6', 'Un recorrido simulado no genera avisos', 0, Pref._encolar_llegadas(ahora=ahora))
App._seguir(ana, larga.id, False)
comprobar('M5', 'Dejar de seguir borra la parada', 0, Pref.search_count([('user_id', '=', ana.id)]))

# ── Conductor ──
Driver = env['fleet.mobile.driver']
chofer, ajeno = (usuario(x, 'fleet_rutas.group_mobile_driver') for x in ('ap_chofer', 'ap_ajeno'))
rc = ruta('AP-C')
mio = recorrido(rc, 'AP-C1', minutos=5)
mio.conductor_id = chofer
lejano = recorrido(rc, 'AP-C2', minutos=60 * 5)
lejano.conductor_id = chofer
T = fields.Datetime.now().replace(microsecond=0)
turno = Driver._turno(chofer)
comprobar('C1', 'Ve solo sus recorridos', True, mio.id in [t['id'] for t in turno['trips']]
          and viaje.id not in [t['id'] for t in turno['trips']])
comprobar('C2', 'Otro conductor no los ve', 0, len(Driver._turno(ajeno)['trips']))
comprobar('C3', 'No puede iniciar un recorrido ajeno', 'UserError', falla(lambda: Driver._iniciar(ajeno, mio.id)))
sin = Driver._iniciar(chofer, mio.id, ahora=T)
comprobar('C4', 'Sin señal GPS pide confirmación y no inicia', (False, True, 'programado'),
          (sin['ok'], sin.get('needs_confirm'), mio.estado))
comprobar('C5', 'No inicia mucho antes de la salida', 'UserError', falla(lambda: Driver._iniciar(chofer, lejano.id, True, ahora=T)))
for s in (20, 15, 10, 5, 0):
    env['fleet.posicion.gps'].registrar_posicion(False, mio.vehicle_id.id, T - timedelta(seconds=s), -1.25,
                                                 -78.62, velocidad_kmh=10)
comprobar('C6', 'Con señal reciente inicia', (True, 'en_curso'),
          (Driver._iniciar(chofer, mio.id, ahora=T)['ok'], mio.estado))
datos = next(t for t in Driver._turno(chofer)['trips'] if t['id'] == mio.id)
comprobar('C7', 'Muestra GPS y siguiente parada', ('ok', True), (datos['gps']['state'], bool(datos['next'])))
App._seguir(ana, rc.id, True)
comprobar('C8', 'Reporta una novedad', True, Driver._reportar(chofer, mio.id, 'averia', '  Llanta   baja ', ahora=T)['ok'])
nov = env['fleet.incidencia'].search([('recorrido_id', '=', mio.id), ('tipo', '=', 'novedad')])
comprobar('C9', 'La novedad queda con detalle y severidad', ('Avería del vehículo: Llanta baja', 'alta'),
          (nov.descripcion, nov.severidad))
env.invalidate_all()
comprobar('C10', 'El seguidor de la ruta recibe el aviso', True,
          any(i['id'] == nov.id for i in App._estado(ana)['incidents']))
comprobar('C11', 'No repite la misma novedad enseguida', 'UserError',
          falla(lambda: Driver._reportar(chofer, mio.id, 'averia', '', ahora=T)))
comprobar('C12', 'Rechaza tipos desconocidos', 'UserError', falla(lambda: Driver._reportar(chofer, mio.id, 'x', '')))
comprobar('C13', 'Otro no puede finalizarlo', 'UserError', falla(lambda: Driver._finalizar(ajeno, mio.id)))
Driver._finalizar(chofer, mio.id)
comprobar('C14', 'Finaliza su recorrido', True, mio.estado in ('completado', 'con_incidencias'))
comprobar('C15', 'El conductor no es usuario interno', 'ValidationError',
          falla(lambda: chofer.write({'groups_id': [(4, env.ref('base.group_user').id)]})))
admin = env.ref('base.user_admin')
comprobar('C16', 'Asignaciones ofrece conductores de la app', True,
          any(c['id'] == chofer.id for c in env['fleet.recorrido'].with_user(admin).conductores_disponibles()))
comprobar('C17', 'Un portal no puede listar conductores', 'AccessError',
          falla(lambda: env['fleet.recorrido'].with_user(chofer).conductores_disponibles()))

# ── Historial, mapa y justificaciones del conductor ──
extra = env['fleet.incidencia'].create({'recorrido_id': mio.id, 'tipo': 'desviacion', 'descripcion': 'desvío'})
env['fleet.posicion.gps'].create({'recorrido_id': mio.id, 'vehicle_id': mio.vehicle_id.id, 'timestamp': T,
                                 'latitud': -1.25, 'longitud': -78.62})
env.invalidate_all()
lista = Driver._historial(chofer)['items']
comprobar('J1', 'Historial solo con sus recorridos iniciados', [mio.id], [h['id'] for h in lista])
comprobar('J2', 'Cuenta lo pendiente de justificar, sin las novedades propias', True,
          lista[0]['pending'] >= 1 and lista[0]['incidents'] == lista[0]['pending'] + 1)
ficha = Driver._detalle(chofer, mio.id)
comprobar('J3', 'El detalle trae mapa, paradas y trazado GPS', (True, 3, True),
          (len(ficha['path']) >= 2, len(ficha['stops']), len(ficha['track']) >= 1))
comprobar('J4', 'Otro conductor no abre el detalle', 'UserError', falla(lambda: Driver._detalle(ajeno, mio.id)))
comprobar('J5', 'Otro conductor no justifica', 'UserError',
          falla(lambda: Driver._justificar(ajeno, extra.id, 'Texto suficientemente largo')))
comprobar('J6', 'Exige un texto mínimo y máximo', ('UserError', 'UserError'),
          (falla(lambda: Driver._justificar(chofer, extra.id, '  corto   ')),
           falla(lambda: Driver._justificar(chofer, extra.id, 'x' * 501))))
comprobar('J7', 'No justifica su propia novedad', 'UserError',
          falla(lambda: Driver._justificar(chofer, nov.id, 'Texto suficientemente largo')))
Driver._justificar(chofer, extra.id, '  Calle   cerrada por obras  ')
comprobar('J8', 'Guarda el texto y su autor sin resolver ni validar', ('Calle cerrada por obras', chofer.id, False, 'pendiente'),
          (extra.justificacion, extra.justificacion_user_id.id, extra.resuelta, extra.validacion))
Driver._justificar(chofer, extra.id, 'Calle cerrada: se tomó la paralela')
comprobar('J9', 'Puede corregirla mientras siga abierta', 'Calle cerrada: se tomó la paralela', extra.justificacion)
extra.action_resolver()
comprobar('J10', 'Resuelta ya no admite cambios', 'UserError',
          falla(lambda: Driver._justificar(chofer, extra.id, 'Otro texto suficientemente largo')))
extra.action_reabrir()
comprobar('J11', 'Reabrir conserva la justificación', 'Calle cerrada: se tomó la paralela', extra.justificacion)
extra.validacion = 'falso'
comprobar('J12', 'Una incidencia descartada no admite justificación', False,
          next(i for i in Driver._detalle(chofer, mio.id)['incidents'] if i['id'] == extra.id)['can_justify'])
comprobar('J13', 'El conductor no lee incidencias por RPC', 'AccessError',
          falla(lambda: env['fleet.incidencia'].with_user(chofer).search([]).mapped('justificacion')))
env.invalidate_all()
comprobar('J14', 'Los avisos del pasajero no incluyen la justificación', False,
          'justific' in json.dumps(App._estado(ana)))

extra.unlink()  # no debe alterar los indicadores que se miden a continuación

# ── Horario semanal ──
semana = Driver._semana(chofer, 0)
ids = [t['id'] for d in semana['days'] for t in d['trips']]
comprobar('W1', 'Siete días con sus recorridos asignados', (7, True, 0),
          (len(semana['days']), mio.id in ids, len([t for d in Driver._semana(ajeno, 0)['days'] for t in d['trips']])))
comprobar('W2', 'Limita las semanas consultables', (-4, 12),
          (Driver._semana(chofer, -99)['offset'], Driver._semana(chofer, 99)['offset']))
comprobar('W4', 'Todo recorrido del horario indica su hora de fin', True,
          all(t['end'] for d in semana['days'] for t in d['trips']))
from odoo.addons.fleet_rutas.controllers.horario_pdf import horario_pdf
comprobar('W3', 'Genera el PDF con y sin recorridos', (True, True),
          (horario_pdf(semana).startswith(b'%PDF'), horario_pdf(Driver._semana(ajeno, 0)).startswith(b'%PDF')))

# ── Ajustes de acceso ──
Parametros = env['ir.config_parameter'].sudo()
comprobar('G1', 'Sin registro público ni recuperación por correo', ('b2b', 'False'),
          (Parametros.get_param('auth_signup.invitation_scope'), Parametros.get_param('auth_signup.reset_password')))
comprobar('G2', 'Rechaza contraseñas cortas también desde Odoo', 'UserError',
          falla(lambda: luis.write({'password': 'corta1'})))
comprobar('G3', 'Las sesiones inactivas caducan antes de una semana', True,
          0 < int(Parametros.get_param('sessions.max_inactivity_seconds') or 0) < 7 * 86400)
Parametros.set_param('auth_signup.invitation_scope', 'b2c')
comprobar('G4', 'No pisa lo que el administrador cambie después', (False, 'b2c'),
          (env['fleet.seguridad']._aplicar(), Parametros.get_param('auth_signup.invitation_scope')))

# ── Recalcular indicadores tras validar ──
Metricas = env['fleet.metricas.recorrido'].with_user(admin)
fila_m = lambda: env['fleet.metricas.recorrido'].search([('recorrido_id', '=', mio.id)])
env['fleet.incidencia'].create({'recorrido_id': mio.id, 'tipo': 'retraso', 'timestamp': T, 'descripcion': 'v'})
Metricas.recalcular(mio.id)
antes = fila_m().deteccion_validada
mio.incidencia_ids.filtered(lambda i: i.tipo == 'retraso')[:1].validacion = 'verdadero'
Metricas.recalcular(mio.id)
env.invalidate_all()
comprobar('K1', 'Recalcular recoge la validación posterior al cierre', (False, True, 100.0),
          (antes, fila_m().deteccion_validada, fila_m().tasa_verdaderos_positivos_pct))
comprobar('K2', 'No recalcula un recorrido sin terminar', 'UserError', falla(lambda: Metricas.recalcular(viaje.id)))

# ── Pantalla de cuentas ──
Cuentas = env['fleet.mobile.accounts'].with_user(admin)
nueva = Cuentas.crear('  Mar   Uno ', 'Mar@uni.edu.ec', 'rider')
mar = env['res.users'].browse(nueva['id'])
fila_c = next(c for c in Cuentas.listar() if c['id'] == mar.id)
comprobar('U1', 'Crea la cuenta con clave temporal', ('Mar Uno', 'mar@uni.edu.ec', 'rider', True, True),
          (fila_c['name'], fila_c['login'], fila_c['role'], fila_c['pending'], len(nueva['password']) == 12))
comprobar('U2', 'No duplica correos', 'UserError', falla(lambda: Cuentas.crear('Otra', 'mar@uni.edu.ec', 'rider')))
Cuentas.cambiar_rol(mar.id, 'both')
comprobar('U3', 'Cambia el rol', (True, True), (mar.has_group('fleet_rutas.group_mobile_user'),
                                                mar.has_group('fleet_rutas.group_mobile_driver')))
Cuentas.cambiar_rol(mar.id, 'driver')
comprobar('U4', 'Quitar un rol', (False, True), (mar.has_group('fleet_rutas.group_mobile_user'),
                                                 mar.has_group('fleet_rutas.group_mobile_driver')))
Cuentas.activar(mar.id, False)
comprobar('U5', 'Desactiva y sigue visible en la lista', (False, False),
          (mar.active, next(c for c in Cuentas.listar() if c['id'] == mar.id)['active']))
Cuentas.activar(mar.id, True)
comprobar('U6', 'Restablece la contraseña', True, Cuentas.restablecer_clave(mar.id)['password'] != nueva['password'])
comprobar('U7', 'No toca cuentas internas', ['UserError'] * 3,
          [falla(lambda: Cuentas.restablecer_clave(admin.id)), falla(lambda: Cuentas.activar(admin.id, False)),
           falla(lambda: Cuentas.cambiar_rol(admin.id, 'rider'))])
comprobar('U8', 'Un portal no puede gestionar cuentas', ['AccessError'] * 2,
          [falla(lambda: env['fleet.mobile.accounts'].with_user(chofer).listar()),
           falla(lambda: env['fleet.mobile.accounts'].with_user(chofer).crear('X', 'x@uni.edu.ec', 'rider'))])
comprobar('U9', 'Rechaza roles inventados', 'UserError', falla(lambda: Cuentas.crear('Y', 'y@uni.edu.ec', 'admin')))

# ── Cuentas y código QR ──
import base64  # noqa: E402
import csv  # noqa: E402
import io  # noqa: E402

Asistente = env['fleet.mobile.import'].with_user(admin)


def importar(texto):
    asistente = Asistente.create({'archivo': base64.b64encode(texto.encode())})
    asistente.action_importar()
    return list(csv.DictReader(io.StringIO(base64.b64decode(asistente.resultado).decode('utf-8-sig')))), asistente


previo = usuario('previo@uni.edu.ec')
filas, asistente = importar('nombre,correo,rol\nEva Uno,eva@uni.edu.ec,estudiante\n'
                            'Rui Dos,rui@uni.edu.ec,conductor\n=Formula,previo@uni.edu.ec,\nMal,no-correo,\n')
nuevos = env['res.users'].search([('login', 'in', ['eva@uni.edu.ec', 'rui@uni.edu.ec'])], order='login')
comprobar('I1', 'Crea solo las filas válidas', 2, len(nuevos))
comprobar('I2', 'Son portal con su rol y deben cambiar la clave', [(True, False, True), (False, True, True)],
          [(u.has_group('fleet_rutas.group_mobile_user'), u.has_group('fleet_rutas.group_mobile_driver'),
            u.app_cambiar_clave and u.share) for u in nuevos])
comprobar('I3', 'No modifica una cuenta existente', ('Ya existía; no se modificó', 'Persona previo@uni.edu.ec', False),
          (filas[2]['resultado'], previo.name, previo.app_cambiar_clave))
comprobar('I4', 'El resultado neutraliza fórmulas y solo da claves a las creadas', (True, [True, True, False, False]),
          (filas[2]['nombre'].startswith("'"), [bool(f['contraseña temporal']) for f in filas]))
comprobar('I5', 'No conserva el archivo subido', False, asistente.archivo)
comprobar('I6', 'Un administrador de flota sin ajustes no puede importar', True,
          falla(lambda: env['fleet.mobile.import'].with_user(chofer).create({})) == 'AccessError')
sistema = Users.create({'name': 'Solo sistema', 'login': 'ap_sistema', 'groups_id': [(6, 0, [
    env.ref('base.group_user').id, env.ref('base.group_system').id])]})
Asistente = env['fleet.mobile.import'].with_user(sistema)
comprobar('I10', 'Importa un administrador sin permiso de contactos', 'Creada',
          importar('nombre,correo\nSol,sol@uni.edu.ec\n')[0][0]['resultado'])
clave = filas[0]['contraseña temporal']
propia = env['res.users'].with_user(nuevos[0])
comprobar('I7', 'Rechaza una clave nueva corta', 'UserError', falla(lambda: propia._clave_propia(clave, 'abc')))
comprobar('I8', 'Rechaza la clave actual incorrecta', 'AccessDenied', falla(lambda: propia._clave_propia('mala', 'Nueva-clave-9')))
propia._clave_propia(clave, 'Nueva-clave-9')
comprobar('I9', 'Al cambiarla deja de estar pendiente', False, nuevos[0].app_cambiar_clave)

env['ir.config_parameter'].set_param('fleet_rutas.gps_url', 'https://gps.prueba.ec')
veh = env['fleet.vehicle'].create({'model_id': modelo.id, 'license_plate': 'AP-QR', 'traccar_unique_id': '555000'})
comprobar('Q1', 'Genera el enlace y la imagen', (True, True),
          (veh.traccar_config_url.startswith('https://gps.prueba.ec?id=555000&'),
           base64.b64decode(veh.traccar_qr).startswith(b'\x89PNG')))
comprobar('Q2', 'Abre el asistente', 'new', veh.with_user(admin).action_qr_traccar()['target'])
comprobar('Q3', 'Un conductor no puede leer el código', 'AccessError',
          falla(lambda: veh.with_user(chofer).read(['traccar_qr'])))
env['ir.config_parameter'].set_param('fleet_rutas.gps_url', '')
veh.invalidate_recordset()
comprobar('Q4', 'Sin dirección configurada lo explica', 'UserError', falla(lambda: veh.with_user(admin).action_qr_traccar()))

env.cr.rollback()
print('RESULT:' + json.dumps({'casos': resultados, 'aprobadas': sum(c['ok'] for c in resultados),
                              'total': len(resultados), 'informativo': informativo}, ensure_ascii=False, default=str))
