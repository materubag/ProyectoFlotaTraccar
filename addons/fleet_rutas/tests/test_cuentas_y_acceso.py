"""Cuentas de la aplicación, ajustes de acceso, zonas horarias y roles del controlador móvil."""
import sys
from datetime import datetime
from types import SimpleNamespace

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla, cuerpo, modelo

RIDER, DRIVER, PORTAL = Registro(id=1), Registro(id=2), Registro(id=3)


@pytest.fixture
def importar(monkeypatch):
    return doble.instalar(monkeypatch)


@pytest.fixture
def cuentas(importar):
    m = importar('models.fleet_cuentas')
    usuarios = Tabla([
        Registro(id=7, name='Mar', login='mar@uta.edu.ec', share=True, active=True, app_cambiar_clave=False,
                 groups_id=Filas([RIDER, DRIVER])),
        Registro(id=8, name='Admin', login='admin', share=False, active=True, app_cambiar_clave=False,
                 groups_id=Filas([RIDER])),
        Registro(id=9, name='Eva', login='eva@uta.edu.ec', share=True, active=True, app_cambiar_clave=True,
                 groups_id=Filas([DRIVER]))])
    rutas = Tabla([Registro(id=1, name='Norte', mobile_user_ids=Filas([usuarios.registros[0]]))])
    admin = Registro(id=2, has_group=lambda grupo: True)
    env = Entorno({'res.users': usuarios, 'fleet.ruta': rutas}, user=admin, referencias={
        'fleet_rutas.group_mobile_user': RIDER, 'fleet_rutas.group_mobile_driver': DRIVER,
        'base.group_portal': PORTAL})
    return SimpleNamespace(m=modelo(m.FleetMobileAccounts, env), usuarios=usuarios, admin=admin)


def test_solo_el_administrador_gestiona_cuentas(cuentas):
    cuentas.admin.has_group = lambda grupo: False
    for accion in (cuentas.m.listar, lambda: cuentas.m.crear('A', 'a@b.ec', 'rider'),
                   lambda: cuentas.m.restablecer_clave(7), lambda: cuentas.m.activar(7, False)):
        with pytest.raises(doble.AccessError):
            accion()


def test_listado_indica_rol_y_rutas_seguidas(cuentas):
    filas = {f['id']: f for f in cuentas.m.listar()}
    assert filas[7]['role'] == 'both'
    assert filas[7]['routes'] == ['Norte']
    assert filas[9]['role'] == 'driver'
    assert filas[9]['pending']
    assert 8 not in filas


@pytest.mark.parametrize('nombre,correo,rol', [
    ('', 'a@uta.edu.ec', 'rider'), ('x' * 121, 'a@uta.edu.ec', 'rider'), ('Ana', 'sin-arroba', 'rider'),
    ('Ana', 'ana@uta.edu.ec', 'jefe'), ('Ana', 'MAR@uta.edu.ec', 'rider')])
def test_alta_rechaza_datos_invalidos_y_duplicados(cuentas, nombre, correo, rol):
    with pytest.raises(doble.UserError):
        cuentas.m.crear(nombre, correo, rol)


def test_alta_crea_cuenta_portal_con_clave_temporal(cuentas):
    nueva = cuentas.m.crear('  Ana   Paz ', ' ANA@uta.edu.ec ', 'both')
    creada = cuentas.usuarios.registros[-1]
    assert nueva['login'] == 'ana@uta.edu.ec'
    assert len(nueva['password']) >= 8
    assert creada.name == 'Ana Paz'
    assert creada.app_cambiar_clave
    assert sorted(creada.groups_id[0][2]) == [1, 2, 3]


def test_cambios_sobre_cuentas_de_la_app(cuentas):
    mar = cuentas.usuarios.registros[0]
    clave = cuentas.m.restablecer_clave(7)['password']
    assert mar.password == clave
    assert mar.app_cambiar_clave
    assert cuentas.m.activar(7, 0)
    assert mar.active is False
    assert cuentas.m.cambiar_rol(7, 'driver')
    assert mar.groups_id == [(3, 1), (4, 2)]
    for ajena in (8, 404):
        with pytest.raises(doble.UserError):
            cuentas.m.restablecer_clave(ajena)


def test_ajustes_de_acceso_se_aplican_una_sola_vez(importar):
    m = importar('models.fleet_seguridad')
    parametros = Parametros(auth_password_policy__minlength='12')
    seguridad = modelo(m.FleetSeguridad, Entorno({'ir.config_parameter': parametros}))
    assert seguridad._aplicar() is True
    valores = parametros.valores
    assert valores['auth_signup.invitation_scope'] == 'b2b'
    assert valores['auth_signup.reset_password'] == 'False'
    assert valores['auth_password_policy.minlength'] == '12'
    assert int(valores['sessions.max_inactivity_seconds']) == 3 * 86400
    valores['auth_signup.invitation_scope'] = 'b2c'
    assert seguridad._aplicar() is False
    assert valores['auth_signup.invitation_scope'] == 'b2c'


def test_conversion_de_zonas_horarias(importar):
    t = importar('models.fleet_tiempo')
    utc = datetime(2026, 11, 30, 2, 30)
    local = t.a_local(utc)
    assert (local.day, local.hour, local.minute) == (29, 21, 30)
    assert t.a_utc(local.replace(tzinfo=None)) == utc
    # Con horario de verano la diferencia cambia según la fecha.
    assert t.a_utc(datetime(2026, 7, 1, 12), 'Europe/Madrid').hour == 10
    assert t.a_utc(datetime(2026, 1, 1, 12), 'Europe/Madrid').hour == 11
    assert t.zona_valida('America/Guayaquil')
    assert not t.zona_valida('Marte/Base')


@pytest.fixture
def movil(importar, monkeypatch):
    # Los PDF necesitan reportlab (presente en el contenedor de Odoo); aquí se sustituyen.
    monkeypatch.setitem(sys.modules, doble.PAQUETE + '.controllers.horario_pdf',
                        SimpleNamespace(horario_pdf=lambda semana: b'%PDF-prueba'))
    monkeypatch.setitem(sys.modules, doble.PAQUETE + '.controllers.reports_pdf',
                        SimpleNamespace(reports_pdf=lambda datos: b'%PDF-prueba'))
    m = importar('controllers.mobile')
    grupos = set()
    usuario = Registro(id=4, app_cambiar_clave=False, has_group=lambda g: g.split('.')[1] in grupos)
    servicio = Registro(id=1)
    env = Entorno({'fleet.mobile.driver': servicio, 'fleet.mobile.app': servicio}, user=usuario)
    peticion = SimpleNamespace(env=env, not_found=lambda: 'no encontrado')
    monkeypatch.setattr(m, 'request', peticion)
    return SimpleNamespace(m=m, grupos=grupos, usuario=usuario, servicio=servicio)


def test_cada_rol_accede_solo_a_lo_suyo(movil):
    from werkzeug.exceptions import Forbidden
    with pytest.raises(Forbidden):
        movil.m.app_user()
    movil.grupos.add('group_mobile_user')
    assert movil.m.mobile_user() is movil.usuario
    with pytest.raises(Forbidden):
        movil.m.driver_user()
    movil.grupos.add('group_user')  # un usuario interno no usa la app
    with pytest.raises(Forbidden):
        movil.m.app_user()


def test_con_clave_temporal_solo_se_puede_cambiarla(movil):
    from werkzeug.exceptions import Forbidden
    movil.grupos.add('group_mobile_driver')
    movil.usuario.app_cambiar_clave = True
    with pytest.raises(Forbidden):
        movil.m.driver_user()
    assert movil.m.account_user() is movil.usuario
    assert movil.m.uses_app(movil.usuario)


def test_respuestas_privadas_no_se_guardan_en_cache(movil):
    respuesta = movil.m.json_response({'a': 'ñ'})
    assert cuerpo(respuesta) == {'a': 'ñ'}
    assert respuesta.headers['Cache-Control'] == 'no-store'
    assert respuesta.headers['X-Frame-Options'] == 'DENY'


def test_acciones_del_conductor_devuelven_el_rechazo_sin_fallar(movil):
    from werkzeug.exceptions import BadRequest
    control = movil.m.FleetMobile()
    movil.grupos.add('group_mobile_driver')
    movil.servicio._turno = lambda u: {'trips': []}
    movil.servicio._iniciar = lambda u, viaje, forzar: {'ok': True, 'trip': viaje, 'force': forzar}
    movil.servicio._historial = lambda u, desde: {'offset': desde}
    movil.servicio._semana = lambda u, semana: {'offset': semana, 'from': '2026-11-23'}

    def rechaza(*a):
        raise doble.UserError('No se puede')

    movil.servicio._finalizar = rechaza
    assert cuerpo(control.driver_shift()) == {'trips': []}
    assert cuerpo(control.driver_start(trip_id='5', force='1')) == {'ok': True, 'trip': 5, 'force': True}
    assert cuerpo(control.driver_finish(trip_id='5')) == {'ok': False, 'message': 'No se puede'}
    with pytest.raises(BadRequest):
        control.driver_start(trip_id='cinco')
    assert cuerpo(control.driver_history(offset='-4')) == {'offset': 0}
    assert cuerpo(control.driver_week(offset='2'))['offset'] == 2
    for llamada in (lambda: control.driver_history(offset='x'), lambda: control.driver_week(offset='x')):
        with pytest.raises(BadRequest):
            llamada()

    def sin_recorrido(*a):
        raise doble.UserError('ajeno')

    movil.servicio._detalle = sin_recorrido
    assert control.driver_trip(9) == 'no encontrado'
    descarga = control.driver_week_pdf(offset='0')
    assert descarga.data.startswith(b'%PDF')
    assert 'horario_2026-11-23.pdf' in descarga.headers['Content-Disposition']
