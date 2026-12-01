"""Cliente de la API de Traccar: errores, parámetros y respuestas inesperadas."""
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
import requests
from traccar_service import (TraccarAPIError, TraccarAuthError, TraccarNotFoundError, TraccarRateLimitError,
                             TraccarService)


def respuesta(codigo=200, cuerpo=None):
    r = MagicMock(status_code=codigo, url='http://traccar/api/x', text='detalle')
    r.json.return_value = cuerpo
    return r


@pytest.fixture
def servicio():
    s = TraccarService('http://traccar:8082/', 'admin', 'clave', timeout=5)
    s.session = MagicMock()
    return s


def test_url_y_sesion_se_construyen_sin_barras_dobles():
    s = TraccarService('http://traccar:8082/', 'u', 'c')
    assert s._url('/devices') == 'http://traccar:8082/api/devices'
    assert s.session.headers['Accept'] == 'application/json'
    assert s.session.auth.username == 'u'


@pytest.mark.parametrize('codigo,error', [
    (401, TraccarAuthError), (403, TraccarAuthError), (404, TraccarNotFoundError), (429, TraccarRateLimitError),
    (500, TraccarAPIError), (418, TraccarAPIError)])
def test_cada_codigo_http_tiene_su_error(servicio, codigo, error):
    servicio.session.get.return_value = respuesta(codigo)
    with pytest.raises(error) as fallo:
        servicio._get('devices')
    assert fallo.value.status_code == codigo


@pytest.mark.parametrize('excepcion,texto', [
    (requests.exceptions.ConnectionError('caído'), 'No se pudo conectar'),
    (requests.exceptions.Timeout(), 'Timeout'),
    (requests.exceptions.RequestException('roto'), 'Error de red')])
@pytest.mark.parametrize('verbo', ['get', 'post'])
def test_fallos_de_red_se_traducen(servicio, excepcion, texto, verbo):
    getattr(servicio.session, verbo).side_effect = excepcion
    llamar, argumentos = ((servicio._get, ('x',)) if verbo == 'get'
                          else (servicio._post, ('x', {})))
    with pytest.raises(TraccarAPIError, match=texto):
        llamar(*argumentos)


def test_prueba_de_conexion(servicio):
    servicio.session.get.return_value = respuesta(cuerpo={'version': '6.16'})
    assert servicio.test_connection() == (True, 'Conexión exitosa. Traccar versión: 6.16')
    for codigo in (401, 500):
        servicio.session.get.return_value = respuesta(codigo)
        assert servicio.test_connection()[0] is False


def test_dispositivos(servicio):
    servicio.session.get.return_value = respuesta(cuerpo=[{'id': 1}])
    assert servicio.get_devices() == [{'id': 1}]
    servicio.session.get.return_value = respuesta(cuerpo={'no': 'lista'})
    assert servicio.get_devices() == []
    servicio.session.get.return_value = respuesta(500)
    with pytest.raises(TraccarAPIError):
        servicio.get_devices()


def test_dispositivo_por_identificador(servicio):
    with pytest.raises(ValueError):
        servicio.get_device_by_unique_id('')
    for cuerpo, esperado in (([{'id': 2}], {'id': 2}), ([], None), ({'id': 3}, {'id': 3}), ({}, None)):
        servicio.session.get.return_value = respuesta(cuerpo=cuerpo)
        assert servicio.get_device_by_unique_id('abc') == esperado
    servicio.session.get.return_value = respuesta(404)
    assert servicio.get_device_by_unique_id('abc') is None
    servicio.session.get.return_value = respuesta(500)
    with pytest.raises(TraccarAPIError):
        servicio.get_device_by_unique_id('abc')


def test_ultimas_posiciones(servicio):
    servicio.session.get.return_value = respuesta(cuerpo=[{'id': 1}])
    assert servicio.get_last_positions([4, 5]) == [{'id': 1}]
    assert servicio.session.get.call_args.kwargs['params'] == {'deviceId': [4, 5]}
    servicio.get_last_positions()
    assert servicio.session.get.call_args.kwargs['params'] is None
    servicio.session.get.return_value = respuesta(cuerpo='x')
    assert servicio.get_last_positions() == []
    servicio.session.get.return_value = respuesta(401)
    with pytest.raises(TraccarAuthError):
        servicio.get_last_positions()


def test_historial_valida_y_ordena(servicio):
    inicio = datetime(2026, 11, 1, 10)
    fin = inicio + timedelta(hours=1)
    for argumentos in ((0, inicio, fin), (1, fin, inicio)):
        with pytest.raises(ValueError):
            servicio.get_position_history(*argumentos)
    servicio.session.get.return_value = respuesta(cuerpo=[
        {'fixTime': '2026-11-01T10:05:00Z'}, {'deviceTime': '2026-11-01T10:01:00Z'}])
    filas = servicio.get_position_history(7, inicio, fin, max_records=1)
    assert list(filas[0]) == ['deviceTime']
    assert len(filas) == 2
    parametros = servicio.session.get.call_args.kwargs['params']
    assert parametros['from'] == '2026-11-01T10:00:00.000Z'
    assert parametros['deviceId'] == 7
    servicio.session.get.return_value = respuesta(cuerpo={})
    assert servicio.get_position_history(7, inicio, fin) == []
    servicio.session.get.return_value = respuesta(502)
    with pytest.raises(TraccarAPIError):
        servicio.get_position_history(7, inicio, fin)


def test_fecha_con_zona_se_convierte_a_utc():
    local = datetime(2026, 11, 1, 5, tzinfo=timezone(timedelta(hours=-5)))
    assert TraccarService._to_iso8601(local) == '2026-11-01T10:00:00.000Z'


@pytest.mark.parametrize('cuerpo,estado', [
    ([{'status': 'ONLINE'}], 'online'), ({'status': 'offline'}, 'offline'), ([], 'unknown'),
    ([{'status': 'raro', 'online': True}], 'online'), ([{'status': 'raro', 'online': False}], 'offline'),
    ([{'status': 'raro'}], 'unknown')])
def test_estado_del_dispositivo(servicio, cuerpo, estado):
    servicio.session.get.return_value = respuesta(cuerpo=cuerpo)
    assert servicio.get_device_status(3) == estado


def test_estado_ante_errores(servicio):
    assert servicio.get_device_status(-1) == 'unknown'
    for codigo in (404, 500):
        servicio.session.get.return_value = respuesta(codigo)
        assert servicio.get_device_status(3) == 'unknown'


def test_crear_dispositivo(servicio):
    for nombre, identificador in (('', 'a'), ('a', '  ')):
        with pytest.raises(ValueError):
            servicio.create_device(nombre, identificador)
    servicio.session.post.return_value = respuesta(cuerpo={'id': 9})
    assert servicio.create_device(' Bus ', ' 123 ', group_id=2) == {'id': 9}
    assert '"uniqueId": "123"' in servicio.session.post.call_args.kwargs['data']
    for fallo in (respuesta(cuerpo=[1]), respuesta(500)):
        servicio.session.post.return_value = fallo
        with pytest.raises(TraccarAPIError):
            servicio.create_device('Bus', '123')
