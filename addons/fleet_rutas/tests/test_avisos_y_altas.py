"""Avisos Web Push, importación de cuentas, QR de Traccar y editor de trazado."""
import base64
import json
import sys
from datetime import timedelta
from types import SimpleNamespace

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla, cuerpo, modelo

AHORA = doble._Datetime.fijo
ENDPOINT = 'https://fcm.googleapis.com/fcm/send/abc'


@pytest.fixture
def importar(monkeypatch):
    return doble.instalar(monkeypatch)


@pytest.mark.parametrize('url,valida', [
    (ENDPOINT, True), ('https://web.push.apple.com/x', True), ('http://fcm.googleapis.com/x', False),
    ('https://localhost/x', False), ('https://fcm.googleapis.com:8443/x', False),
    ('https://u@fcm.googleapis.com/x', False), ('https://fcm.googleapis.com:abc/x', False), (None, False)])
def test_solo_se_aceptan_servicios_push_conocidos(importar, url, valida):
    assert importar('models.fleet_mobile').valid_push_endpoint(url) is valida


class ErrorPush(Exception):
    def __init__(self, status):
        self.response = SimpleNamespace(status_code=status)


@pytest.fixture
def cola(importar, monkeypatch):
    m = importar('models.fleet_mobile')
    usuario = Registro(id=4, active=True, has_group=lambda g: True)
    ruta = Registro(id=1, name='Norte', publicada_app=True, mobile_user_ids=[usuario])
    inc = Registro(id=9, resuelta=False, validacion='pendiente', ruta_id=ruta, tipo='retraso',
                   parada_id=Registro(id=2, name='Parque'),
                   _fields={'tipo': SimpleNamespace(selection=[('retraso', 'Retraso')])})

    def aviso(**cambios):
        push = Registro(id=1, active=True, user_id=usuario, endpoint=ENDPOINT, subscription='{}')
        datos = dict(id=1, push_id=push, incidence_id=inc, create_date=AHORA, attempts=0, state='pending')
        datos.update(cambios)
        envio = type('Envio', (m.FleetMobileDelivery, Registro), {})(**datos)
        envio.env = Entorno({'fleet.mobile.parada': Tabla(_vigente=lambda d, ahora: True)})
        return envio

    enviados, fallo = [], []

    def webpush(**datos):
        if fallo:
            raise fallo[0]
        enviados.append(json.loads(datos['data']))

    monkeypatch.setitem(sys.modules, 'pywebpush', SimpleNamespace(webpush=webpush, WebPushException=ErrorPush))
    monkeypatch.setattr(m.importlib.util, 'find_spec', lambda nombre: True)

    def procesar(envio, **parametros):
        valores = {'fleet_rutas.vapid_private': 'k', 'fleet_rutas.vapid_subject': 'mailto:a@b.ec'}
        valores.update(parametros)
        p = Parametros()
        p.valores = valores
        env = Entorno({'fleet.mobile.parada': Tabla(_encolar_llegadas=lambda: None), 'ir.config_parameter': p})
        env.cr.filas = [(envio.id,)]
        modelo(m.FleetMobileDelivery, env, browse=lambda ids: [envio])._send_pending()
        return envio

    return SimpleNamespace(m=m, aviso=aviso, inc=inc, ruta=ruta, enviados=enviados, fallo=fallo,
                           procesar=procesar)


def test_mensaje_de_incidencia_y_de_llegada(cola):
    assert cola.aviso()._mensaje(AHORA)['body'] == 'Norte: Retraso en Parque'
    llegada = cola.aviso(incidence_id=False, texto='Llega en 3 min', recorrido_id=Registro(id=5),
                         parada_id=Registro(id=2))
    assert llegada._mensaje(AHORA)['tag'] == 'llegada-5-2'
    llegada.env['fleet.mobile.parada']._vigente = lambda d, ahora: False
    assert llegada._mensaje(AHORA) is None
    assert cola.aviso(create_date=AHORA - timedelta(hours=25))._mensaje(AHORA) is None
    cola.ruta.publicada_app = False
    assert cola.aviso()._mensaje(AHORA) is None
    envio = cola.aviso()
    envio.push_id.active = False
    assert envio._mensaje(AHORA) is None


def test_envio_correcto_y_descartado(cola):
    assert cola.procesar(cola.aviso()).state == 'sent'
    assert len(cola.enviados) == 1
    cola.inc.resuelta = True
    assert cola.procesar(cola.aviso()).state == 'discarded'


def test_sin_claves_no_se_envia(cola):
    envio = cola.procesar(cola.aviso(), **{'fleet_rutas.vapid_subject': 'a@b.ec'})
    assert envio.state == 'pending'
    assert not cola.enviados


def test_reintentos_y_dispositivos_caducados(cola):
    cola.fallo.append(ErrorPush(500))
    envio = cola.procesar(cola.aviso())
    assert envio.attempts == 1
    assert envio.next_try == AHORA + timedelta(minutes=2)
    assert envio.state == 'pending'
    assert cola.procesar(cola.aviso(attempts=4)).state == 'discarded'
    cola.fallo[0] = ErrorPush(410)
    envio = cola.procesar(cola.aviso())
    assert envio.state == 'discarded'
    assert envio.push_id.active is False
    cola.fallo[0] = ValueError()
    assert cola.procesar(cola.aviso()).state == 'discarded'


def test_solo_usuarios_de_la_app_siguen_rutas(cola):
    normal = Registro(id=1, has_group=lambda g: False)
    entrada = [Registro(id=1, mobile_user_ids=[normal])]
    with pytest.raises(doble.ValidationError):
        cola.m.FleetMobileRuta._check_mobile_assignees(entrada)


def test_importar_cuentas_crea_solo_las_nuevas(importar):
    m = importar('models.fleet_alta')
    usuarios = Tabla([Registro(id=7, login='ya@uta.edu.ec')])
    admin = Registro(id=2, has_group=lambda g: True)
    env = Entorno({'res.users': usuarios}, user=admin, referencias={
        'base.group_portal': Registro(id=3), 'fleet_rutas.group_mobile_user': Registro(id=1),
        'fleet_rutas.group_mobile_driver': Registro(id=2)})
    archivo = ('nombre,correo,rol\nAna,ana@uta.edu.ec,estudiante\nYa,ya@uta.edu.ec,conductor\n'
               'Mal,sin-arroba,estudiante\n').encode()
    asistente = modelo(m.FleetImportarCuentas, env, id=1, ensure_one=lambda: None,
                       archivo=base64.b64encode(archivo))
    asistente.write = lambda valores: asistente.__dict__.update(valores)
    assert asistente.action_importar()['res_id'] == 1
    salida = base64.b64decode(asistente.resultado).decode('utf-8-sig')
    assert asistente.resumen.startswith('1 cuentas creadas de 3')
    assert 'no se modificó' in salida
    assert len(usuarios.registros) == 2
    assert usuarios.registros[-1].app_cambiar_clave
    for contenido, mensaje in ((False, 'Seleccione'), (base64.b64encode(b'x' * (1024 * 1024 + 1)), '1 MB'),
                               (base64.b64encode(b'otra,cosa\n'), None)):
        asistente.archivo = contenido
        with pytest.raises(doble.UserError, match=mensaje):
            asistente.action_importar()
    admin.has_group = lambda g: False
    with pytest.raises(doble.AccessError):
        asistente.action_importar()


def test_cambio_de_clave_propia(importar):
    m = importar('models.fleet_alta')
    usuario = Registro(id=1, app_cambiar_clave=True)
    cambios = []
    cuenta = modelo(m.FleetCuentaUsuario, Entorno(user=usuario),
                    change_password=lambda a, n: cambios.append((a, n)))
    for nueva in ('corta', 'misma-clave-123'):
        with pytest.raises(doble.UserError):
            cuenta._clave_propia('misma-clave-123', nueva)
    cuenta._clave_propia('misma-clave-123', 'otra-clave-456')
    assert cambios
    assert usuario.app_cambiar_clave is False


def test_qr_de_configuracion(importar, monkeypatch):
    m = importar('models.fleet_alta')
    imagen = SimpleNamespace(save=lambda salida, format: salida.write(b'png'))
    monkeypatch.setitem(sys.modules, 'qrcode', SimpleNamespace(make=lambda *a, **k: imagen))
    vehiculo = Registro(id=1, traccar_unique_id='abc')
    modelo_qr = type('Vehiculos', (m.FleetVehicleQr, list), {})([vehiculo])
    modelo_qr.env = Entorno({'ir.config_parameter': Parametros(fleet_rutas__gps_url='https://gps.ec')})
    modelo_qr._compute_traccar_qr()
    assert 'abc' in vehiculo.traccar_config_url
    assert base64.b64decode(vehiculo.traccar_qr) == b'png'
    vehiculo.ensure_one = lambda: None
    env = Entorno(user=Registro(id=1, has_group=lambda g: True),
                  referencias={'fleet_rutas.fleet_vehicle_view_qr': Registro(id=33)})
    accion = modelo(m.FleetVehicleQr, env, id=1, traccar_unique_id='abc',
                    traccar_config_url='x', ensure_one=lambda: None)
    assert accion.action_qr_traccar()['views'] == [(33, 'form')]
    for campo in ('traccar_config_url', 'traccar_unique_id'):
        setattr(accion, campo, False)
        with pytest.raises(doble.UserError):
            accion.action_qr_traccar()
    env.user.has_group = lambda g: False
    with pytest.raises(doble.AccessError):
        accion.action_qr_traccar()


def test_editor_de_trazado(importar, monkeypatch):
    c = importar('controllers.trazado')
    admin = Registro(id=1, has_group=lambda g: True)
    llamadas = []

    def guardar(puntos, origen, recorrido):
        if not puntos:
            raise doble.UserError('Faltan puntos')
        llamadas.append(origen)

    ruta = Registro(id=1, quitar_trazado=lambda: llamadas.append('quitar'), guardar_trazado=guardar,
                    generar_trazado_osrm=lambda: {'origen': 'osrm'},
                    trazado_desde_recorrido=lambda r: {'recorrido': r})
    env = Entorno({'fleet.ruta': Tabla([ruta])}, user=admin)
    monkeypatch.setattr(c, 'request', SimpleNamespace(env=env, not_found=lambda: 404))
    web = c.FleetTrazado()
    assert web.accion(1, 'otra') == 404
    assert web.accion(2, 'quitar') == 404
    assert web.pagina(2) == 404
    assert cuerpo(web.accion(1, 'quitar')) == {'status': 'ok'}
    assert cuerpo(web.accion(1, 'guardar', puntos='[[1,2]]', origen='gps')) == {'status': 'ok'}
    assert web.accion(1, 'guardar').status_code == 400
    assert web.accion(1, 'guardar', puntos='{mal').status_code == 400
    assert cuerpo(web.accion(1, 'propuesta', origen='osrm')) == {'origen': 'osrm'}
    assert cuerpo(web.accion(1, 'propuesta', recorrido_id='3')) == {'recorrido': '3'}
    assert llamadas == ['quitar', 'gps']
    admin.has_group = lambda g: False
    from werkzeug.exceptions import Forbidden
    with pytest.raises(Forbidden):
        web.accion(1, 'quitar')
