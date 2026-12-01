"""Punto de entrada de Traccar: autenticación, validación del cuerpo y registro de posiciones."""
import json
from datetime import datetime
from unittest.mock import MagicMock

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Parametros, Registro, Tabla

POSICION = {'id': 10, 'deviceId': 4, 'latitude': -1.25, 'longitude': -78.62, 'speed': 10,
            'fixTime': '2026-11-29T14:00:00.000Z', 'attributes': {'bateria': 80}}


@pytest.fixture
def mundo(monkeypatch):
    importar = doble.instalar(monkeypatch)
    modulo = importar('controllers.traccar_webhook')
    desvios = []

    class Posicion(Registro):
        def detectar_desviacion(self):
            desvios.append(self.id)

    posiciones = Tabla(fabrica=Posicion,
                       buscar_equivalente=lambda vehiculo, momento, lat, lng, traccar_id=None: None)
    vehiculo = Registro(id=2, traccar_device_id=4, traccar_tracking_enabled=True, traccar_last_update=None)
    vehiculos = Tabla([vehiculo])
    recorridos = Tabla()
    sincronias = []
    sync = Tabla(sincronizar_dispositivos=lambda: sincronias.append(1))
    bus = Tabla(sendone=lambda canal, datos: None)
    parametros = Parametros(fleet_rutas__webhook_secret='secreto')
    env = Entorno({'ir.config_parameter': parametros, 'fleet.posicion.gps': posiciones,
                   'fleet.vehicle': vehiculos, 'fleet.recorrido': recorridos, 'fleet.traccar.sync': sync,
                   'bus.bus': bus})

    class Peticion:
        def __init__(self):
            self.httprequest = Registro(id=1, headers={'X-Traccar-Secret': 'secreto'}, args={}, data=b'',
                                        remote_addr='10.0.0.1')

        class _Env:
            def __getitem__(self, nombre):
                return env[nombre]

            def __call__(self, **kwargs):
                return env

        env = _Env()

    peticion = Peticion()
    monkeypatch.setattr(modulo, 'request', peticion)
    return Registro(id=1, control=modulo.TraccarWebhookController(), peticion=peticion, posiciones=posiciones,
                    vehiculo=vehiculo, vehiculos=vehiculos, recorridos=recorridos, desvios=desvios,
                    sincronias=sincronias, parametros=parametros)


def enviar(mundo, cuerpo):
    mundo.peticion.httprequest.data = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
    respuesta = mundo.control.receive_traccar_positions()
    return respuesta.status_code, json.loads(respuesta.data)


def test_sin_secreto_valido_responde_401(mundo, monkeypatch):
    for cabeceras in ({}, {'X-Traccar-Secret': 'otro'}):
        mundo.peticion.httprequest.headers = cabeceras
        assert enviar(mundo, {'position': POSICION})[0] == 401
    mundo.parametros.valores.clear()
    monkeypatch.delenv('TRACCAR_WEBHOOK_SECRET', raising=False)
    mundo.peticion.httprequest.headers = {'X-Traccar-Secret': 'secreto'}
    assert enviar(mundo, {'position': POSICION})[0] == 401
    monkeypatch.setenv('TRACCAR_WEBHOOK_SECRET', 'secreto')
    mundo.peticion.httprequest.headers = {}
    mundo.peticion.httprequest.args = {'secret': ' secreto '}
    assert enviar(mundo, {'positions': []}) == (200, {'status': 'ok', 'processed': 0})


@pytest.mark.parametrize('cuerpo', [b'', b'{no es json', b'\xff\xfe', [1, 2], {'positions': 'x'},
                                    {'positions': [1]}])
def test_cuerpos_invalidos_responden_400(mundo, cuerpo):
    assert enviar(mundo, cuerpo)[0] == 400


def test_guarda_la_posicion_y_actualiza_el_vehiculo(mundo):
    mundo.recorridos.registros.append(Registro(id=7, vehicle_id=mundo.vehiculo, estado='en_curso',
                                               fecha_inicio_real=datetime(2026, 11, 29, 13),
                                               fecha_inicio=datetime(2026, 11, 29, 13)))
    assert enviar(mundo, {'position': POSICION}) == (200, {'status': 'ok', 'processed': 1})
    guardada = mundo.posiciones.registros[0]
    assert guardada.recorrido_id == 7
    assert guardada.via == 'reenvio'
    assert guardada.traccar_position_id == 10
    assert guardada.velocidad == pytest.approx(18.52)
    assert mundo.vehiculo.traccar_last_latitude == -1.25
    assert mundo.desvios == [guardada.id]
    assert json.loads(guardada.payload_origen)['deviceId'] == 4


def test_id_cero_no_se_guarda_como_identificador(mundo):
    assert enviar(mundo, {'positions': [dict(POSICION, id=0), dict(POSICION, id=0, latitude=-1.26)]})[1]['processed'] == 2
    assert all(not hasattr(p, 'traccar_position_id') for p in mundo.posiciones.registros)


@pytest.mark.parametrize('cambios', [
    {'deviceId': 'x'}, {'id': 'abc'}, {'latitude': None}, {'fixTime': 'ayer'}, {'valid': False},
    {'deviceId': 99}])
def test_lecturas_no_utilizables_se_ignoran(mundo, cambios):
    assert enviar(mundo, {'position': dict(POSICION, **cambios)})[1]['processed'] == 0
    assert not mundo.posiciones.registros


def test_duplicados_por_id_y_por_lectura_equivalente(mundo):
    mundo.posiciones.registros.append(Registro(id=1, traccar_position_id=10))
    assert enviar(mundo, {'position': POSICION})[1]['processed'] == 0
    previa = Registro(id=2, via='consulta')
    mundo.posiciones.buscar_equivalente = lambda *a: previa
    assert enviar(mundo, {'position': dict(POSICION, id=11)})[1]['processed'] == 0
    assert previa.via == 'reenvio'


def test_dispositivo_desconocido_dispara_el_descubrimiento(mundo):
    enviar(mundo, {'position': dict(POSICION, deviceId=55)})
    assert mundo.sincronias == [1]


def test_un_error_en_una_lectura_no_descarta_las_demas(mundo):
    malas = [dict(POSICION, id=20, speed='rápido'), dict(POSICION, id=21)]
    assert enviar(mundo, {'positions': malas})[1]['processed'] == 1


def test_error_inesperado_responde_500(mundo, monkeypatch):
    monkeypatch.setattr(mundo.control, '_process_positions', MagicMock(side_effect=RuntimeError('boom')))
    assert enviar(mundo, {'position': POSICION})[0] == 500


@pytest.mark.parametrize('texto,hora', [
    ('2026-11-29T14:00:00.500Z', 14), ('2026-11-29T14:00:00Z', 14), ('2026-11-29T09:00:00.000-0500', 14),
    ('2026-11-29T09:00:00-0500', 14)])
def test_fechas_iso(mundo, texto, hora):
    assert mundo.control._parse_iso_datetime(texto).hour == hora
    assert mundo.control._parse_iso_datetime('') is None
