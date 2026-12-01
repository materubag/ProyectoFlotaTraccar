"""Controlador del mapa: permisos, exportar/importar y guardar rutas, vista en vivo y asignación."""
import importlib.util
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Registro, Tabla, cuerpo, modelo

AHORA = doble._Datetime.fijo


@pytest.fixture
def web(monkeypatch):
    importar = doble.instalar(monkeypatch)
    m = importar('controllers.mapa')
    parada = Registro(id=1, name='A', secuencia=1, latitud=-1.25, longitud=-78.62, radio_proximidad_m=50,
                      minutos_desde_salida=0, tolerancia_min=5, tipo='origen', descripcion=False)
    vehiculo = Registro(id=1, name='Bus', display_name='Bus 1', license_plate='TBA-1', traccar_device_id=10,
                        traccar_unique_id='abc', traccar_tracking_enabled=True, traccar_device_status='online',
                        traccar_marker_color=False, traccar_last_latitude=-1.25, traccar_last_longitude=-78.62,
                        traccar_last_speed=12.0, traccar_last_update=AHORA,
                        check_access_rule=lambda modo: True)
    ruta = Registro(id=1, name='Norte <x>', code='R 1', estado='activa', origen='A', destino='B',
                    distancia_estimada_km=2.0, duracion_estimada_min=20, zona_horaria='America/Guayaquil',
                    notas=False, trazado_vigente=False, parada_ids=Filas([parada]), recorrido_ids=Filas(),
                    puntos_referencia=lambda: [(-1.25, -78.62), (-1.25, -78.61)])
    lectura = Registro(id=1, recorrido_id=5, timestamp=AHORA, latitud=-1.25, longitud=-78.62,
                       velocidad_kmh=20.0, rumbo=90.0, distancia_ruta_m=3.0, es_desviacion=False)
    incidencia = Registro(id=1, resuelta=False, latitud=0, longitud=0, parada_id=parada, tipo='retraso',
                          descripcion=False)
    viaje = Registro(id=5, name='Viaje', estado='en_curso', vehicle_id=vehiculo, ruta_id=ruta, simulado=True,
                     conductor_id=Registro(id=3, login='chofer@uta.edu.ec', name='Luis'),
                     fecha_inicio=AHORA, fecha_inicio_real=False, fecha_fin_real=False, fecha_fin_estimada=False,
                     notas=False,
                     cumplimiento_parada_ids=Filas([Registro(id=1, cumplida=True, parada_id=parada)]),
                     incidencia_ids=Filas([incidencia]), posicion_ids=Filas([lectura]),
                     paradas_del_recorrido=lambda: Filas([parada]),
                     check_access_rights=lambda m_: True, check_access_rule=lambda m_: True)
    ruta.recorrido_ids = Filas([viaje])

    def ruta_nueva(**valores):
        nueva = Registro(trazado_vigente=False, **valores)
        nueva.unlink = lambda: setattr(nueva, 'borrado', True)
        nueva.invalidate_recordset = lambda campos: None
        nueva.reemplazar_paradas = lambda paradas: setattr(nueva, 'paradas', paradas)
        return nueva

    class Rutas(Tabla):
        def __bool__(self):  # el modelo sin registros es falso, como en Odoo
            return False

    rutas = Rutas([ruta], fabrica=ruta_nueva)
    viajes = Tabla([viaje])
    env = Entorno({
        'fleet.ruta': rutas, 'fleet.parada': Tabla(), 'fleet.recorrido': viajes,
        'fleet.vehicle': Tabla([vehiculo]), 'res.users': Tabla([viaje.conductor_id]),
        'fleet.posicion.gps': Tabla([lectura]), 'ir.config_parameter': doble.Parametros(),
        'fleet.incidencia': Tabla(campos={'tipo': SimpleNamespace(selection=[('retraso', 'Retraso')])}),
    }, user=Registro(id=1, has_group=lambda g: True))
    peticion = SimpleNamespace(env=env, not_found=lambda: 'no encontrado', csrf_token=lambda: 'tok',
                               httprequest=SimpleNamespace(data=b''))
    monkeypatch.setattr(m, 'request', peticion)
    monkeypatch.setattr(importar('controllers.tema'), 'request', peticion)

    def enviar(datos):
        peticion.httprequest.data = datos if isinstance(datos, bytes) else json.dumps(datos).encode()

    return SimpleNamespace(c=m.FleetMapa(), env=env, ruta=ruta, rutas=rutas, viaje=viaje, viajes=viajes,
                           vehiculo=vehiculo, enviar=enviar)


@pytest.mark.parametrize('llamada', [
    lambda c: c.exportar_ruta(1), lambda c: c.importar_ruta(), lambda c: c.nueva_ruta(),
    lambda c: c.crear_ruta(), lambda c: c.vehiculos_vivos(), lambda c: c.asignar_ruta(),
    lambda c: c.mapa_vivo(), lambda c: c.repeticion_datos(5), lambda c: c.repeticion(5), lambda c: c.mapa(5)])
def test_todas_las_paginas_exigen_administrador(web, llamada):
    from werkzeug.exceptions import Forbidden
    web.env.user.has_group = lambda g: False
    with pytest.raises(Forbidden):
        llamada(web.c)


def test_exportar_e_importar_conservan_ruta_y_horarios(web):
    assert web.c.exportar_ruta(404) == 'no encontrado'
    archivo = web.c.exportar_ruta(1)
    assert 'ruta-R-1.json' in archivo.headers['Content-Disposition']
    web.enviar(archivo.data.encode())
    # La exportación tiene una parada; se necesitan dos.
    assert web.c.importar_ruta().status_code == 400
    datos = json.loads(archivo.data)
    datos['route']['points'].append(dict(datos['route']['points'][0], secuencia=2, longitud=-78.61, tipo='x'))
    datos['route']['code'] = ''
    horario = datos['schedules'][0]
    datos['schedules'] = [horario, 'mal', {'vehicle': 'mal'}, {'vehicle': {'name': 'Ajeno'}},
                          dict(horario, fecha_inicio=''), dict(horario, fecha_inicio='ayer'),
                          dict(horario, estado='raro', vehicle={'traccar_device_id': 'x', 'license_plate': 'TBA-1'})]
    web.rutas.registros.append(Registro(id=2, code='NORTEX'))
    web.enviar(datos)
    resultado = cuerpo(web.c.importar_ruta())
    assert resultado['status'] == 'ok'
    assert resultado['route_code'] == 'NORTEX-2'
    assert resultado['schedules_created'] == 2
    assert len(resultado['schedules_skipped']) == 5
    paradas = web.env['fleet.parada'].registros
    assert [p.tipo for p in paradas] == ['origen', 'destino']
    nuevos = web.viajes.registros[1:]
    assert nuevos[0].conductor_id == 3
    assert nuevos[1].estado == 'programado'


@pytest.mark.parametrize('datos', [
    b'{mal', b'\xff', [], {'format': 'otro'}, {'format': 'fleet-ruta-programacion', 'route': 'x'}])
def test_importar_rechaza_archivos_invalidos(web, datos):
    web.enviar(datos)
    assert web.c.importar_ruta().status_code == 400
    assert len(web.rutas.registros) == 1


def test_importar_con_un_punto_que_no_es_objeto_no_crea_nada(web):
    web.enviar({'format': 'fleet-ruta-programacion', 'route': {'name': 'Z', 'points': ['x', 'y']}})
    assert web.c.importar_ruta().status_code == 400
    assert len(web.rutas.registros) == 1


@pytest.mark.parametrize('punto', [{'latitud': 99, 'longitud': 0}, {'longitud': 0}])
def test_importar_con_un_punto_invalido_deshace_la_ruta(web, punto):
    web.enviar({'format': 'fleet-ruta-programacion', 'route': {'name': 'Z', 'points': [punto, punto]}})
    assert web.c.importar_ruta().status_code == 400
    assert web.rutas.registros[-1].borrado


def formulario(**cambios):
    datos = {'name': 'Sur', 'distance': 3, 'points': [
        {'lat': -1.25, 'lng': -78.62, 'minutes': 9}, {'lat': -1.26, 'lng': -78.61, 'minutes': 45}]}
    datos.update(cambios)
    return datos


def test_crear_y_editar_una_ruta(web):
    web.rutas.registros.append(Registro(id=2, code='SUR'))
    web.enviar(formulario(corridor=80))
    assert cuerpo(web.c.crear_ruta())['status'] == 'ok'
    nueva = web.rutas.registros[-1]
    assert nueva.code == 'SUR-2'
    assert nueva.duracion_estimada_min == 45
    assert nueva.paradas[0]['radio_proximidad_m'] == 80
    assert nueva.paradas[1]['tipo'] == 'destino'
    web.ruta.reemplazar_paradas = lambda paradas: None
    web.ruta.invalidate_recordset = lambda campos: None
    web.ruta.trazado_vigente = True
    web.enviar(formulario(route_id=1, name=' ', corridor=50))
    sin_nombre = web.c.crear_ruta()
    assert sin_nombre.status_code == 400
    assert 'nombre' in cuerpo(sin_nombre)['message']
    web.enviar(formulario(route_id=1, name='Norte', corridor=50))
    assert cuerpo(web.c.crear_ruta()) == {'status': 'ok', 'route_id': 1}
    assert web.ruta.name == 'Norte'
    assert web.ruta.distancia_estimada_km == pytest.approx(1.11, 0.01)


@pytest.mark.parametrize('tiempos', [[0, 20, 10], [0, 1440], [0, 'x']])
def test_crear_ruta_exige_tiempos_crecientes(web, tiempos):
    web.enviar(formulario(points=[{'lat': -1.25, 'lng': -78.62, 'minutes': m} for m in tiempos], corridor=50))
    assert web.c.crear_ruta().status_code == 400
    assert len(web.rutas.registros) == 1


@pytest.mark.parametrize('campos,minutos', [
    (({'hora_prevista': 23.75}, {'hora_prevista': 0.25}), [0, 30]),
    (({'minutos_desde_salida': 0}, {'minutos_desde_salida': 12}), [0, 12])])
def test_importar_acepta_archivos_nuevos_y_antiguos(web, campos, minutos):
    puntos = [dict(c, latitud=-1.25, longitud=-78.62) for c in campos]
    web.enviar({'format': 'fleet-ruta-programacion', 'route': {'name': 'Z', 'points': puntos}})
    assert cuerpo(web.c.importar_ruta())['status'] == 'ok'
    assert [p.minutos_desde_salida for p in web.env['fleet.parada'].registros] == minutos


@pytest.mark.parametrize('valor', ['x', -1, 1440])
def test_importar_rechaza_tiempos_invalidos(web, valor):
    punto = {'latitud': -1.25, 'longitud': -78.62, 'minutos_desde_salida': valor}
    web.enviar({'format': 'fleet-ruta-programacion', 'route': {'name': 'Z', 'points': [punto, punto]}})
    assert web.c.importar_ruta().status_code == 400
    assert len(web.rutas.registros) == 1


def test_crear_ruta_rechaza_datos_invalidos(web):
    def rechaza(paradas):
        raise doble.UserError('Recorrido en curso')

    casos = [(b'{mal', 400), ({'name': 'x'}, 400), (formulario(points=[]), 400),
             (formulario(route_id=44), 404), (formulario(), 400),
             (formulario(route_id=1, corridor=50), 400)]
    web.ruta.reemplazar_paradas = rechaza
    for datos, estado in casos:
        web.enviar(datos)
        assert web.c.crear_ruta().status_code == estado, datos


def test_vehiculos_en_vivo_incluyen_el_recorrido(web):
    vivo = cuerpo(web.c.vehiculos_vivos())['vehicles'][0]
    assert vivo['marker_color'] == '#714b67'
    assert vivo['speed'] == 12
    viaje = vivo['active_trip']
    assert viaje['stops'][0]['visited']
    assert viaje['pending_incidents'] == 1
    assert viaje['incidents'][0] == {'lat': -1.25, 'lng': -78.62, 'type': 'Retraso', 'text': ''}
    assert viaje['trail'] == [[-1.25, -78.62]]
    assert viaje['approximate']


def test_asignar_ruta_reutiliza_el_recorrido_en_curso(web):
    web.enviar({'vehicle_id': 1, 'route_id': 1})
    assert cuerpo(web.c.asignar_ruta()) == {'status': 'ok', 'trip_id': 5, 'started': True}
    web.rutas.registros.append(Registro(id=2))
    web.enviar({'vehicle_id': 1, 'route_id': 2})
    assert web.c.asignar_ruta().status_code == 400


def test_asignar_ruta_crea_o_inicia_una_salida(web):
    web.viaje.estado = 'programado'
    web.viaje.fecha_inicio = AHORA + timedelta(minutes=10)
    web.viaje.action_iniciar = lambda: setattr(web.viaje, 'estado', 'en_curso')
    # En el dominio se compara por identificador, igual que hace Odoo.
    web.enviar({'vehicle_id': 1, 'route_id': 1, 'start': True})
    assert cuerpo(web.c.asignar_ruta())['started'] is True
    web.viaje.estado = 'completado'

    def guardar(valores):
        web.viajes.registros.append(Registro(id=9, estado='programado', **valores))
        return 9

    web.viajes.guardar_asignacion = guardar
    web.enviar({'vehicle_id': 1, 'route_id': 1})
    assert cuerpo(web.c.asignar_ruta()) == {'status': 'ok', 'trip_id': 9, 'started': False}


def test_asignar_ruta_valida_la_solicitud(web):
    for datos, estado in (({}, 400), ({'vehicle_id': 9, 'route_id': 1}, 404)):
        web.enviar(datos)
        assert web.c.asignar_ruta().status_code == estado
    web.vehiculo.traccar_tracking_enabled = False
    web.enviar({'vehicle_id': 1, 'route_id': 1})
    assert web.c.asignar_ruta().status_code == 400


def test_paginas_html_escapan_los_datos(web):
    for pagina in (web.c.mapa_vivo(), web.c.nueva_ruta(), web.c.repeticion(5), web.c.mapa(5, embed='1')):
        assert pagina.status_code == 200
        assert 'Norte <x>' not in pagina.data
    assert 'SIMULADO' in web.c.mapa(5).data
    assert web.c.mapa(404) == 'no encontrado'
    assert web.c.repeticion(404) == 'no encontrado'


def test_datos_de_la_repeticion(web):
    datos = cuerpo(web.c.repeticion_datos(5, date_from='2026-11-29T00:00', date_to=False))
    assert datos['status'] == 'ok'
    assert datos['vehicle'] == 'Bus 1'
    assert web.c.repeticion_datos(404).status_code == 404


def test_estado_de_la_conexion(web, monkeypatch):
    conexion = __import__(doble.PAQUETE + '.models.fleet_conexion', fromlist=['x'])
    posiciones = Tabla([Registro(id=1, via='reenvio', create_date=AHORA - timedelta(minutes=1))])
    estados = {1: 'ok', 2: 'ok', 3: 'stale'}
    vehiculos = [Registro(id=i, traccar_device_id=i, traccar_tracking_enabled=True, license_plate='P%d' % i,
                          traccar_unique_id=False, traccar_last_update=False,
                          traccar_device_status='removed' if i == 2 else 'online') for i in estados]
    env = Entorno({
        'fleet.posicion.gps': posiciones, 'fleet.vehicle': Tabla(vehiculos),
        'fleet.mobile.driver': Tabla(_gps=lambda v, ahora: {
            'state': estados[v.id], 'interval': 30, 'accuracy': 5})},
        user=web.env.user)
    pantalla = modelo(conexion.FleetTraccarConexion, env)
    estado = pantalla.estado_conexion()
    assert estado['devices'] == 3
    assert [a['state'] for a in estado['attention']] == ['eliminado', 'stale']
    assert estado['paths']['reenvio']['hour'] == 1
    assert estado['paths']['consulta']['last'] is False
    web.env.user.has_group = lambda g: False
    with pytest.raises(doble.AccessError):
        pantalla.estado_conexion()


def test_identificador_de_dispositivo_unico(web):
    ruta = doble.ADDON.parent / 'fleet_traccar' / 'models' / 'fleet_vehicle.py'
    spec = importlib.util.spec_from_file_location('vehiculo_doble', ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    otros = Tabla([Registro(id=2, traccar_device_id=7, display_name='Bus 2')])

    def comprobar(numero):
        filas = type('Vehiculos', (m.FleetVehicle, list), {})([Registro(id=1, traccar_device_id=numero)])
        filas.search = otros.search
        filas._check_traccar_device_id()

    comprobar(0)
    comprobar(8)
    for numero, mensaje in ((-1, 'negativo'), (7, 'ya se encuentra')):
        with pytest.raises(doble.ValidationError, match=mensaje):
            comprobar(numero)
