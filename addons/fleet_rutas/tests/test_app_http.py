"""Aplicación móvil por HTTP (controlador): roles, respuestas, errores y notificaciones."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from werkzeug.exceptions import BadRequest, Forbidden

import odoo_doble as doble
from odoo_doble import Cursor, Parametros, Registro, Tabla, cuerpo

PUSH = 'https://fcm.googleapis.com/fcm/send/abc'
PASAJERO, CONDUCTOR, ADMIN = 'fleet_rutas.group_mobile_user', 'fleet_rutas.group_mobile_driver', 'fleet_rutas.group_fleet_admin'


class Servicio:
    """Doble de un servicio de la app: registra la llamada y devuelve lo indicado."""

    def __init__(self, **respuestas):
        self.respuestas, self.llamadas = respuestas, []

    def sudo(self):
        return self

    def __getattr__(self, nombre):
        def llamar(*args):
            self.llamadas.append((nombre, args[1:]))
            valor = self.respuestas.get(nombre, {'ok': True, 'accion': nombre})
            if isinstance(valor, Exception):
                raise valor
            return valor
        return llamar


@pytest.fixture
def app(monkeypatch):
    importar = doble.instalar(monkeypatch)
    for nombre in ('horario_pdf', 'reports_pdf'):
        modulo = importar('controllers.' + nombre)
        monkeypatch.setattr(modulo, nombre, lambda datos: b'%PDF-prueba')
    m = importar('controllers.mobile')
    grupos = {PASAJERO, CONDUCTOR}
    usuario = Registro(id=7, app_cambiar_clave=False, has_group=lambda g: g in grupos,
                       _compute_session_token=lambda sid: 'nuevo')
    servicios = {nombre: Servicio() for nombre in ('fleet.mobile.app', 'fleet.mobile.driver', 'fleet.mobile.reports')}
    push = Tabla()
    claves = MagicMock()
    tablas = dict(servicios, **{'ir.config_parameter': Parametros(), 'fleet.mobile.push': push,
                                'res.users': Tabla([usuario], _clave_propia=claves)})
    env = type('Env', (dict,), {})(tablas)
    env.user, env.cr, env.registry = usuario, Cursor(), SimpleNamespace(clear_caches=MagicMock())
    peticion = SimpleNamespace(env=env, csrf_token=lambda: 'TOKEN-CSRF', session=SimpleNamespace(uid=7, sid='s'),
                               db='odoo', not_found=lambda: 'no encontrado',
                               redirect=lambda url, codigo=302: ('ir', url, codigo))
    monkeypatch.setattr(m, 'request', peticion)
    monkeypatch.setattr(m, 'reports_pdf', lambda datos: b'%PDF-reporte')
    monkeypatch.setattr(m, 'horario_pdf', lambda datos: b'%PDF-horario')
    return SimpleNamespace(m=m, c=m.FleetMobile(), usuario=usuario, grupos=grupos, env=env, push=push,
                           claves=claves, servicios=servicios, peticion=peticion)


def test_la_pagina_entrega_roles_y_token_sin_cache(app):
    respuesta = app.c.app()
    assert 'TOKEN-CSRF' in respuesta.data
    assert 'rider driver' in respuesta.data
    assert respuesta.headers['Cache-Control'] == 'no-store'
    assert respuesta.headers['X-Frame-Options'] == 'DENY'


@pytest.mark.parametrize('grupos', [set(), {ADMIN}, {PASAJERO, 'base.group_user'}])
def test_quien_no_es_de_la_app_no_entra(app, grupos):
    app.grupos.clear()
    app.grupos.update(grupos)
    with pytest.raises(Forbidden):
        app.c.app()


def test_con_clave_temporal_solo_se_puede_cambiarla(app):
    app.usuario.app_cambiar_clave = True
    assert '1' in app.c.app().data
    with pytest.raises(Forbidden):
        app.c.state()
    assert cuerpo(app.c.password('a', 'b'))['ok'] is True
    assert app.peticion.session.session_token == 'nuevo'


@pytest.mark.parametrize('error,mensaje', [
    (doble.AccessDenied(), 'La contraseña actual no es correcta.'), (doble.UserError('Muy corta'), 'Muy corta'),
    (doble.ValidationError('Repetida'), 'Repetida')])
def test_cambio_de_clave_rechazado(app, error, mensaje):
    app.claves.side_effect = error
    assert cuerpo(app.c.password('a', 'b')) == {'ok': False, 'message': mensaje}


def test_archivos_publicos_de_la_aplicacion(app):
    assert app.c.manifest().headers['Content-Type'] == 'application/manifest+json'
    assert app.c.worker().headers['Service-Worker-Allowed'] == '/flota/'


@pytest.mark.parametrize('llamada,servicio,metodo,argumentos', [
    (lambda c: c.reports(), 'fleet.mobile.reports', '_report', ()),
    (lambda c: c.reports_grafana(), 'fleet.mobile.reports', '_grafana', ()),
    (lambda c: c.reports_trip(3), 'fleet.mobile.reports', '_trip', (3,)),
    (lambda c: c.route_detail(4), 'fleet.mobile.app', '_detalle_ruta', (4,)),
    (lambda c: c.follow('4', '1'), 'fleet.mobile.app', '_seguir', (4, True)),
    (lambda c: c.stop('4', '9', '1', '10'), 'fleet.mobile.app', '_elegir_parada', (4, 9, True, 10)),
    (lambda c: c.stop('4'), 'fleet.mobile.app', '_elegir_parada', (4, 0, False, 5)),
    (lambda c: c.history(offset='-5'), 'fleet.mobile.app', '_historial', (0,)),
    (lambda c: c.track(8), 'fleet.mobile.app', '_traza', (8,)),
    (lambda c: c.driver_shift(), 'fleet.mobile.driver', '_turno', ()),
    (lambda c: c.driver_start('2', '1'), 'fleet.mobile.driver', '_iniciar', (2, True)),
    (lambda c: c.driver_finish('2'), 'fleet.mobile.driver', '_finalizar', (2,)),
    (lambda c: c.driver_report('2', 'trafico', 'nota'), 'fleet.mobile.driver', '_reportar', (2, 'trafico', 'nota')),
    (lambda c: c.driver_justify('5', 'motivo'), 'fleet.mobile.driver', '_justificar', (5, 'motivo')),
    (lambda c: c.driver_history(offset='999999'), 'fleet.mobile.driver', '_historial', (100000,)),
    (lambda c: c.driver_trip(6), 'fleet.mobile.driver', '_detalle', (6,)),
    (lambda c: c.driver_week('1'), 'fleet.mobile.driver', '_semana', (1,)),
])
def test_cada_servicio_recibe_datos_convertidos(app, llamada, servicio, metodo, argumentos):
    assert cuerpo(llamada(app.c))['accion'] == metodo
    assert app.servicios[servicio].llamadas == [(metodo, argumentos)]


@pytest.mark.parametrize('llamada', [
    lambda c: c.follow('x', '1'), lambda c: c.stop('x'), lambda c: c.history(offset='x'),
    lambda c: c.driver_history(offset='x'), lambda c: c.driver_week('x'), lambda c: c.driver_start('x'),
    lambda c: c.reports_download(trip_id='x')])
def test_datos_no_numericos_se_rechazan(app, llamada):
    app.servicios['fleet.mobile.reports'].respuestas['_report'] = {'history': []}
    with pytest.raises(BadRequest):
        llamada(app.c)


@pytest.mark.parametrize('llamada,servicio,metodo', [
    (lambda c: c.reports_trip(3), 'fleet.mobile.reports', '_trip'),
    (lambda c: c.route_detail(4), 'fleet.mobile.app', '_detalle_ruta'),
    (lambda c: c.track(8), 'fleet.mobile.app', '_traza')])
def test_lo_ajeno_responde_no_encontrado(app, llamada, servicio, metodo):
    app.servicios[servicio].respuestas[metodo] = False
    assert llamada(app.c) == 'no encontrado'


def test_rechazos_del_conductor_vuelven_como_mensaje(app):
    app.servicios['fleet.mobile.driver'].respuestas.update(
        _finalizar=doble.UserError('Aún no llega'), _detalle=doble.UserError('Ajeno'))
    assert cuerpo(app.c.driver_finish('1')) == {'ok': False, 'message': 'Aún no llega'}
    assert app.c.driver_trip(1) == 'no encontrado'
    app.servicios['fleet.mobile.app'].respuestas['_seguir'] = doble.UserError('No publicada')
    with pytest.raises(BadRequest):
        app.c.follow('1', '1')


def test_estado_ofrece_clave_push_solo_si_esta_configurado(app, monkeypatch):
    monkeypatch.setattr(app.m.importlib.util, 'find_spec', lambda nombre: True)
    assert cuerpo(app.c.state())['push_key'] is None
    app.env['ir.config_parameter'].valores.update({
        'fleet_rutas.vapid_private': 'k', 'fleet_rutas.vapid_public': 'PUB',
        'fleet_rutas.vapid_subject': 'mailto:a@b.ec'})
    assert cuerpo(app.c.state())['push_key'] == 'PUB'


def test_descargas_en_pdf(app):
    reportes = app.servicios['fleet.mobile.reports']
    reportes.respuestas.update(_report={'history': [{'id': 3}]}, _trip={'id': 3})
    assert app.c.reports_download().headers['Content-Type'] == 'application/pdf'
    assert app.c.reports_download(trip_id='3').data == b'%PDF-reporte'
    reportes.respuestas['_trip'] = False
    assert app.c.reports_download(trip_id='99') == 'no encontrado'
    reportes.respuestas['_report'] = {'history': []}
    assert app.c.reports_download().data == b'%PDF-reporte'
    app.servicios['fleet.mobile.driver'].respuestas['_semana'] = {'from': '2026-11-23'}
    horario = app.c.driver_week_pdf('0')
    assert 'horario_2026-11-23.pdf' in horario.headers['Content-Disposition']


def suscripcion(**cambios):
    datos = {'endpoint': PUSH, 'keys': {'auth': 'a' * 16, 'p256dh': 'b' * 80}}
    datos.update(cambios)
    return json.dumps(datos)


@pytest.mark.parametrize('valor', [
    None, 'no json', '{}', suscripcion(endpoint='https://localhost/x'), suscripcion(keys='x'),
    suscripcion(keys={'auth': 'corta', 'p256dh': 'b' * 80}), suscripcion(endpoint=PUSH + 'a' * 2100)])
def test_suscripciones_invalidas(app, valor):
    with pytest.raises(BadRequest):
        app.c.push(valor)


def test_alta_actualizacion_cambio_de_dueno_y_baja_de_dispositivo(app):
    yo, borrado = Registro(id=7), lambda r: getattr(r, 'borrado', False)
    assert cuerpo(app.c.push(suscripcion()))['ok']
    assert len(app.push.registros) == 1
    primero = app.push.registros[0]
    primero.user_id = yo
    app.c.push(suscripcion())
    assert len(app.push.registros) == 1
    assert primero.active
    primero.user_id = Registro(id=99)
    app.c.push(suscripcion(), remove='1')
    assert not borrado(primero)
    # El mismo teléfono con otra cuenta: se retira el registro anterior y se crea otro.
    app.c.push(suscripcion())
    assert borrado(primero)
    assert len(app.push.registros) == 2
    segundo = app.push.registros[1]
    segundo.user_id = yo
    app.c.push(suscripcion(), remove='1')
    assert borrado(segundo)


def test_limite_de_diez_dispositivos(app):
    app.push.registros = [Registro(id=i, user_id=7, endpoint=PUSH + str(i)) for i in range(1, 11)]
    entrada = suscripcion()
    with pytest.raises(BadRequest):
        app.c.push(entrada)


@pytest.mark.parametrize('grupos,destino', [({PASAJERO}, '/flota/app'), ({ADMIN}, '/web')])
def test_el_inicio_de_sesion_lleva_a_cada_rol_a_su_sitio(app, grupos, destino):
    app.grupos.clear()
    app.grupos.update(grupos)
    assert app.m.FleetHome()._login_redirect(7) == destino


def test_panel_web_y_portada_segun_el_rol(app, monkeypatch):
    base = app.m.Home
    monkeypatch.setattr(base, '_login_redirect', lambda self, uid, redirect=None: 'odoo', raising=False)
    monkeypatch.setattr(base, 'web_client', lambda self, s_action=None, **kw: 'panel', raising=False)
    monkeypatch.setattr(base, 'index', lambda self, **kw: 'portada', raising=False)
    inicio = app.m.FleetHome()
    assert inicio.web_client()[1] == inicio.index()[1] == '/flota/app'
    app.grupos.clear()
    assert inicio._login_redirect(7) == 'odoo'
    with pytest.raises(Forbidden):
        inicio.web_client()
    assert inicio.index() == 'portada'
    app.grupos.add(ADMIN)
    assert inicio.web_client() == 'panel'
    app.peticion.session.uid = None
    assert inicio.web_client() == 'panel'
    assert inicio.index() == 'portada'


@pytest.mark.parametrize('llamada', [
    lambda c: c.reports(), lambda c: c.reports_grafana(), lambda c: c.reports_trip(3),
    lambda c: c.reports_download()])
def test_un_pasajero_no_accede_a_los_reportes(app, llamada):
    app.grupos.discard(CONDUCTOR)
    with pytest.raises(app.m.Forbidden):
        llamada(app.c)
    assert not app.servicios['fleet.mobile.reports'].llamadas

