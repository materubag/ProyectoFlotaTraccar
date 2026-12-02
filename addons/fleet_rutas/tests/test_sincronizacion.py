"""Sincronización con Traccar: posiciones, historial, dispositivos y pérdida de señal."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla, modelo

AHORA = doble._Datetime.fijo


@pytest.fixture
def mundo(monkeypatch):
    importar = doble.instalar(monkeypatch)
    m = importar('models.fleet_traccar_sync')
    cliente = importar('services.traccar_service')
    evaluadas = []
    monkeypatch.setattr(doble.Filas, 'detectar_desviacion',
                        lambda filas: evaluadas.extend(r.id for r in filas), raising=False)

    def posicion(**valores):
        registro = Registro(**valores)
        registro.detectar_desviacion = lambda: evaluadas.append(registro.id)
        return registro

    posiciones = Tabla(fabrica=posicion, buscar_equivalente=lambda *a: Filas())
    vehiculo = Registro(id=1, name='Bus 1', traccar_tracking_enabled=True, traccar_device_id=10,
                        traccar_unique_id='abc', traccar_device_name='Bus', traccar_device_status='online',
                        traccar_last_update=False)
    viaje = Registro(id=5, name='Viaje', estado='en_curso', vehicle_id=vehiculo,
                     fecha_inicio=AHORA - timedelta(hours=1), fecha_inicio_real=AHORA - timedelta(hours=1),
                     fecha_fin_real=False)
    avisos, perdidas = [], []

    def perdida(recorrido_id, duracion_seg, timestamp_inicio):
        perdidas.append((recorrido_id, duracion_seg, timestamp_inicio))

    env = Entorno({
        'fleet.vehicle': Tabla([vehiculo]), 'fleet.posicion.gps': posiciones,
        'fleet.recorrido': Tabla([viaje]), 'fleet.vehicle.model.brand': Tabla(),
        'fleet.vehicle.model': Tabla(), 'bus.bus': Tabla(sendone=lambda canal, msg: avisos.append(msg)),
        'fleet.incidencia': Tabla(crear_incidencia_perdida_senal=perdida),
        'ir.config_parameter': Parametros()})
    registros = Tabla()
    sync = modelo(m.FleetTraccarSync, env, check_access_rights=lambda *a: True, create=registros.create)
    sync.sudo = lambda: sync
    servicio = SimpleNamespace(posiciones=[], dispositivos=[], fallo=None)

    def responder(datos):
        if servicio.fallo:
            raise servicio.fallo
        return datos

    api = SimpleNamespace(get_last_positions=lambda device_ids: responder(servicio.posiciones),
                          get_position_history=lambda *a: responder(servicio.posiciones),
                          get_devices=lambda: responder(servicio.dispositivos))
    sync._get_traccar_service = lambda: api
    return SimpleNamespace(m=m, sync=sync, env=env, logs=registros.registros, servicio=servicio,
                           vehiculo=vehiculo, viaje=viaje, posiciones=posiciones.registros,
                           evaluadas=evaluadas, avisos=avisos, perdidas=perdidas,
                           ApiError=cliente.TraccarAPIError)


def lectura(numero, minutos=-5, **cambios):
    datos = {'id': numero, 'deviceId': 10, 'latitude': -1.25, 'longitude': -78.62, 'speed': 10,
             'fixTime': (AHORA + timedelta(minutes=minutos)).strftime('%Y-%m-%dT%H:%M:%SZ')}
    datos.update(cambios)
    return datos


def test_ultima_posicion_guarda_actualiza_y_evalua(mundo):
    mundo.servicio.posiciones = [lectura(1), lectura(2, valid=False), lectura(3, deviceId=99),
                                 lectura(4, latitude=None), {'id': 'x'}]
    stats = mundo.sync.sincronizar_ultima_posicion([1])
    assert stats == {'procesados': 5, 'nuevos': 1, 'duplicados': 0, 'errores': 1}
    guardada = mundo.posiciones[0]
    assert guardada.recorrido_id == 5
    assert guardada.velocidad == pytest.approx(18.52)
    assert mundo.vehiculo.traccar_last_latitude == -1.25
    assert mundo.evaluadas == [guardada.id]
    assert mundo.logs[0].estado == 'error'
    assert mundo.avisos[0]['nuevas'] == 1
    mundo.servicio.posiciones = [lectura(1)]
    assert mundo.sync.sincronizar_ultima_posicion()['duplicados'] == 1
    assert mundo.logs[-1].estado == 'completado'


def test_ultima_posicion_anterior_al_inicio_no_se_asigna(mundo):
    mundo.servicio.posiciones = [lectura(1, minutos=-120)]
    mundo.sync.sincronizar_ultima_posicion()
    assert mundo.posiciones[0].recorrido_id is False
    assert not mundo.evaluadas


def test_ultima_posicion_equivalente_cuenta_como_duplicada(mundo):
    mundo.env['fleet.posicion.gps'].buscar_equivalente = lambda *a: Registro(id=3)
    mundo.servicio.posiciones = [lectura(1)]
    assert mundo.sync.sincronizar_ultima_posicion()['duplicados'] == 1
    assert not mundo.posiciones


def test_sin_posiciones_o_sin_vehiculos_termina_completado(mundo):
    assert mundo.sync.sincronizar_ultima_posicion()['nuevos'] == 0
    mundo.vehiculo.traccar_tracking_enabled = False
    mundo.sync.sincronizar_ultima_posicion()
    assert [log.estado for log in mundo.logs] == ['completado', 'completado']
    assert 'No hay vehículos' in mundo.logs[-1].log_detalle


@pytest.mark.parametrize('metodo', ['sincronizar_ultima_posicion', 'sincronizar_dispositivos'])
def test_los_fallos_quedan_registrados(mundo, metodo):
    for fallo, mensaje in ((mundo.ApiError('sin conexión'), 'API Traccar'), (KeyError('x'), 'inesperado')):
        mundo.servicio.fallo = fallo
        assert getattr(mundo.sync, metodo)()['errores'] == 1
        assert mundo.logs[-1].estado == 'error'
        assert mensaje in mundo.logs[-1].error_mensaje


def test_historial_importa_asigna_previas_y_calcula_distancia(mundo):
    previa = Registro(id=50, traccar_position_id=1, recorrido_id=False, vehicle_id=mundo.vehiculo,
                      latitud=-1.25, longitud=-78.63, timestamp=AHORA - timedelta(minutes=30))
    mundo.posiciones.append(previa)
    mundo.env['fleet.recorrido'].check_access_rule = lambda modo: True
    browse = mundo.env['fleet.recorrido'].browse
    mundo.env['fleet.recorrido'].browse = lambda i: Registro(
        id=i, check_access_rule=lambda modo: True) if i == 404 else _con_acceso(browse(i))
    mundo.servicio.posiciones = [lectura(1), lectura(2), lectura(2), lectura(3, valid=False),
                                 lectura(-1)]
    stats = mundo.sync.sincronizar_historial(5)
    assert stats == {'procesados': 5, 'nuevos': 1, 'duplicados': 1, 'errores': 2}
    assert previa.recorrido_id == 5
    assert 50 in mundo.evaluadas
    assert mundo.viaje.distancia_real_km > 0


def _con_acceso(registro):
    registro.check_access_rule = lambda modo: True
    return registro


def test_historial_explica_por_que_no_puede_importar(mundo):
    mundo.viaje.check_access_rule = lambda modo: True
    mundo.vehiculo.traccar_device_id = False
    mundo.sync.sincronizar_historial(5)
    assert 'traccar_device_id' in mundo.logs[-1].error_mensaje
    mundo.vehiculo.traccar_device_id = 10
    assert mundo.sync.sincronizar_historial(5)['procesados'] == 0
    assert mundo.logs[-1].estado == 'completado'
    mundo.viaje.fecha_inicio = mundo.viaje.fecha_inicio_real = False
    mundo.sync.sincronizar_historial(5)
    assert 'fecha_inicio' in mundo.logs[-1].error_mensaje
    mundo.viaje.fecha_inicio = '2026-11-29 14:00:00'
    mundo.servicio.fallo = KeyError('x')
    mundo.env['fleet.recorrido'].registros[0].fecha_inicio = AHORA
    mundo.sync.sincronizar_historial(5)
    assert 'inesperado' in mundo.logs[-1].error_mensaje


def test_dispositivos_crea_actualiza_y_senala_ausentes(mundo):
    ausente = Registro(id=2, traccar_tracking_enabled=True, traccar_device_id=77,
                       traccar_unique_id='zz', traccar_device_status='online')
    mundo.env['fleet.vehicle'].registros.append(ausente)
    mundo.servicio.dispositivos = [
        {'id': 10, 'uniqueId': 'abc', 'name': 'Renombrado', 'status': 'OFFLINE'},
        {'id': 11, 'uniqueId': 'nuevo', 'name': '', 'status': None}, {'id': 'malo'}]
    stats = mundo.sync.sincronizar_dispositivos()
    assert stats['nuevos'] == 1
    assert stats['errores'] == 1
    assert stats['procesados'] == 3
    assert mundo.vehiculo.traccar_device_name == 'Renombrado'
    assert mundo.vehiculo.traccar_device_status == 'offline'
    assert ausente.traccar_device_status == 'removed'
    creado = mundo.env['fleet.vehicle'].registros[-1]
    assert creado.license_plate == 'nuevo'
    assert creado.traccar_device_status == 'unknown'
    assert mundo.env['fleet.vehicle.model.brand'].registros[0].name == 'Traccar'
    mundo.servicio.dispositivos = []
    assert mundo.sync.sincronizar_dispositivos()['procesados'] == 0


def test_perdida_de_senal_entre_lecturas_y_hasta_ahora(mundo):
    for i, minutos in enumerate((-60, -59, -40, -39), 1):
        mundo.posiciones.append(Registro(id=i, recorrido_id=5, timestamp=AHORA + timedelta(minutes=minutos)))
    assert mundo.sync.monitorear_perdida_senal_activos() == 2
    assert [p[1] for p in mundo.perdidas] == [39 * 60, 19 * 60]
    assert mundo.sync.verificar_perdida_senal(404) == 0
    mundo.posiciones.clear()
    mundo.viaje.fecha_inicio_real = False
    assert mundo.sync.verificar_perdida_senal(5) == 0


def test_boton_de_sincronizar_resume_el_resultado(mundo):
    mundo.sync.ensure_one = lambda: None
    mundo.sync.vehicle_ids = Filas()
    for tipo in ('ultimo_posicion', 'dispositivos'):
        mundo.sync.sync_type = tipo
        assert mundo.sync.action_ejecutar_sync()['params']['type'] == 'success'
    for tipo in ('historial', 'otro'):
        mundo.sync.sync_type = tipo
        with pytest.raises(doble.UserError):
            mundo.sync.action_ejecutar_sync()


def test_exige_credenciales_de_traccar(mundo):
    del mundo.sync._get_traccar_service
    with pytest.raises(doble.UserError, match='Configure'):
        mundo.sync._get_traccar_service()
    mundo.env['ir.config_parameter'].valores.update(
        {'fleet_traccar.user': 'u', 'fleet_traccar.password': 'x'})
    assert type(mundo.sync._get_traccar_service()).__name__ == 'TraccarService'


def test_nombre_duracion_y_fechas(mundo):
    m = mundo.m.FleetTraccarSync
    registro = Registro(id=1, sync_type='historial', create_date=AHORA, fecha_inicio=AHORA,
                        fecha_fin=AHORA + timedelta(seconds=3))
    m._compute_name([registro])
    m._compute_duracion([registro])
    assert registro.name.startswith('Historial')
    assert registro.duracion_segundos == 3
    registro.fecha_fin = False
    m._compute_duracion([registro])
    assert registro.duracion_segundos == 0
    assert m._parse_iso_datetime('2026-11-29T10:00:00.000-05:00').hour == 15
    assert m._parse_iso_datetime('ayer') is None
    assert m._parse_iso_datetime('') is None


@pytest.mark.parametrize('configurada,navegador,esperada', [
    ('https://gps.uta.edu.ec/', 'http://odoo:8069/', 'https://gps.uta.edu.ec'),
    ('', 'http://10.0.0.5:8069/', 'http://10.0.0.5:8082'),
    ('http://localhost:9000', 'http://10.0.0.5:8069/', 'http://10.0.0.5:9000'),
    ('http://traccar:8082', 'http://[::1]:8069/', 'http://[::1]:8082')])
def test_url_de_traccar_para_el_navegador(mundo, configurada, navegador, esperada):
    assert mundo.m.traccar_browser_url(configurada, navegador, '8082') == esperada


@pytest.mark.parametrize('configurada,navegador,puerto', [
    ('ftp://gps.ec', 'http://a/', 8082), ('http://u:p@gps.ec', 'http://a/', 8082),
    ('', 'sin-servidor', 8082), ('', 'http://a/', 70000)])
def test_url_de_traccar_invalida(mundo, configurada, navegador, puerto):
    with pytest.raises(doble.UserError):
        mundo.m.traccar_browser_url(configurada, navegador, puerto)
