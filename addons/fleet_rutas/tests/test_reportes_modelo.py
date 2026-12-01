"""Reportes personales: alcance por rol, datos entregados y consulta a Grafana."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
import requests

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Registro, Tabla, modelo

AHORA = doble._Datetime.fijo


@pytest.fixture
def mundo(monkeypatch):
    importar = doble.instalar(monkeypatch)
    m = importar('models.fleet_mobile_reports')
    ruta = Registro(id=1, name='Norte')
    bus = Registro(id=2, license_plate=False)

    def viaje(identificador, estado, horas, **extra):
        inicio = AHORA - timedelta(hours=horas)
        datos = dict(id=identificador, ruta_id=1, ruta=ruta, vehicle_id=bus, estado=estado, simulado=False,
                     conductor_id=7, fecha_inicio=inicio, fecha_inicio_real=inicio,
                     fecha_fin_real=inicio + timedelta(minutes=30) if estado != 'en_curso' else False,
                     distancia_real_km=4.0)
        datos.update(extra)
        registro = Registro(**datos)
        return registro

    viajes = [viaje(1, 'completado', 30), viaje(2, 'en_curso', 1), viaje(3, 'con_incidencias', 50),
              viaje(4, 'completado', 24 * 60), viaje(5, 'completado', 5, simulado=True),
              viaje(6, 'completado', 2, conductor_id=99, ruta_id=9)]
    posicion = Registro(id=1, recorrido_id=2, latitud=-1.25, longitud=-78.6, velocidad_kmh=20.04,
                        timestamp=AHORA - timedelta(minutes=5))
    paradas = [Registro(id=1, recorrido_id=viajes[0], cumplida=True, retraso_min=1,
                        parada_id=Registro(id=1, tolerancia_min=5))]
    incidencias = [Registro(id=1, recorrido_id=1, tipo='retraso', validacion='pendiente', timestamp=AHORA),
                   Registro(id=2, recorrido_id=1, tipo='retraso', validacion='falso', timestamp=AHORA)]

    class Paradas(Tabla):
        def search(self, dominio=(), **kw):
            return Filas(paradas)

    class Recorridos(Tabla):
        def search(self, dominio=(), **kw):
            return Lote(super().search(dominio, **kw))

    class Lote(Filas):
        @property
        def ids(self):
            return [r.id for r in self]

        def __getitem__(self, clave):
            valor = super().__getitem__(clave)
            return Lote(valor) if isinstance(clave, slice) else valor

        def filtered(self, criterio):
            return Lote(r for r in self if criterio(r))

    tabla = Recorridos(viajes)
    conductor = [True]
    usuario = Registro(id=7, name='Ana', tz=False, has_group=lambda g: conductor[0])
    env = Entorno({
        'fleet.recorrido': tabla, 'fleet.cumplimiento.parada': Paradas(),
        'fleet.incidencia': Tabla(incidencias, campos={'tipo': SimpleNamespace(selection=[('retraso', 'Retraso')])}),
        'fleet.posicion.gps': Tabla([posicion]),
        'fleet.mobile.app': Tabla(_seguidas=lambda u: SimpleNamespace(ids=[1]),
                                  _puntos=lambda t: [{'lat': 0, 'lng': 0}])})
    reportes = modelo(m.FleetMobileReports, env)
    return SimpleNamespace(m=m, r=reportes, usuario=usuario, conductor=conductor, tabla=tabla, viajes=viajes,
                           ruta=ruta, monkeypatch=monkeypatch)


def preparar(mundo):
    """Los dominios comparan identificadores; las filas del informe leen la relación completa."""
    original = mundo.r._trips

    def trips(usuario):
        filas = original(usuario)
        for f in filas:
            f.ruta_id = mundo.ruta
        return filas

    mundo.r._trips = trips


def test_solo_viajes_reales_propios_de_los_ultimos_30_dias(mundo):
    assert sorted(mundo.r._trips(mundo.usuario).ids) == [1, 2, 3]
    mundo.conductor[0] = False
    assert sorted(mundo.r._trips(mundo.usuario).ids) == [1, 2, 3]


def test_el_informe_resume_sin_incidencias_falsas_ni_datos_privados(mundo):
    preparar(mundo)
    datos = mundo.r._report(mundo.usuario)
    assert datos['scope'] == 'driver'
    assert datos['timezone'] == 'America/Guayaquil'
    assert not datos['truncated']
    assert datos['kpis']['completed'] == 2
    assert datos['kpis']['live'] == 1
    assert datos['kpis']['punctuality_pct'] == 100.0
    assert datos['kpis']['incidents'] == 1
    assert datos['incident_types'] == [{'name': 'Retraso', 'count': 1}]
    assert datos['positions'][0]['position']['stale'] is True
    assert datos['positions'][0]['vehicle'] == 'Vehículo'
    assert [d['duration'] for d in datos['durations']] == [30.0, 30.0]
    assert sum(d['count'] for d in datos['daily']) == 3
    assert len(datos['daily']) == 7
    assert 'conductor_id' not in str(datos)


def test_traza_solo_de_un_viaje_dentro_del_alcance(mundo):
    preparar(mundo)
    assert mundo.r._trip(mundo.usuario, 6) is False
    traza = mundo.r._trip(mundo.usuario, 1)
    assert traza['route'] == 'Norte'
    assert traza['points']
    assert traza['sampled']


def grafana(mundo, respuesta=None, error=None):
    llamadas = []

    def post(url, **kw):
        llamadas.append((url, kw))
        if error:
            raise error
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: respuesta)

    mundo.monkeypatch.setattr(mundo.m.requests, 'post', post)
    return llamadas


def marco(valores):
    nombres = ('completed', 'distance_km', 'duration_min')
    return {'results': {'A': {'frames': [{'schema': {'fields': [{'name': n} for n in nombres]},
                                          'data': {'values': [[v] for v in valores]}}]}}}


@pytest.mark.parametrize('variable', ['GRAFANA_REPORTS_TOKEN', 'GRAFANA_REPORTS_PASSWORD'])
def test_grafana_consulta_solo_los_viajes_del_usuario(mundo, variable):
    mundo.monkeypatch.delenv('GRAFANA_REPORTS_TOKEN', raising=False)
    mundo.monkeypatch.delenv('GRAFANA_REPORTS_PASSWORD', raising=False)
    mundo.monkeypatch.setenv(variable, 'valor-de-prueba')
    mundo.monkeypatch.setenv('GRAFANA_INTERNAL_URL', 'http://grafana:3000')
    llamadas = grafana(mundo, marco([2, 8.0, 30.0]))
    datos = mundo.r._grafana(mundo.usuario)
    assert datos['available']
    assert datos['kpis'] == {'completed': 2, 'distance_km': 8.0, 'duration_min': 30.0}
    sql = llamadas[0][1]['json']['queries'][0]['rawSql']
    assert 'IN (' in sql
    assert '99' not in sql
    assert llamadas[0][1]['allow_redirects'] is False


def test_grafana_sin_viajes_sin_configurar_o_caido(mundo):
    mundo.monkeypatch.delenv('GRAFANA_REPORTS_TOKEN', raising=False)
    mundo.monkeypatch.delenv('GRAFANA_REPORTS_PASSWORD', raising=False)
    mundo.monkeypatch.delenv('GRAFANA_INTERNAL_URL', raising=False)
    assert mundo.r._grafana(mundo.usuario) == {'available': False, 'reason': 'unconfigured'}
    mundo.monkeypatch.setenv('GRAFANA_REPORTS_TOKEN', 'x')
    # Sin la dirección interna tampoco se consulta.
    assert mundo.r._grafana(mundo.usuario) == {'available': False, 'reason': 'unconfigured'}
    mundo.monkeypatch.setenv('GRAFANA_INTERNAL_URL', 'http://grafana:3000')
    grafana(mundo, error=requests.ConnectionError())
    assert mundo.r._grafana(mundo.usuario)['reason'] == 'unavailable'
    mundo.tabla.registros.clear()
    assert mundo.r._grafana(mundo.usuario)['reason'] == 'empty'


@pytest.mark.parametrize('payload', [
    {'results': {'A': {'error': 'x'}}}, {'results': {'A': {'frames': []}}},
    {'results': {'A': {'frames': [{'schema': {'fields': []}, 'data': {'values': []}}]}}},
    marco([-1, 0, 0]), marco(['a', 0, 0]), marco([float('nan'), 0, 0])])
def test_respuestas_de_grafana_no_validas(mundo, payload):
    with pytest.raises((ValueError, KeyError, IndexError)):
        mundo.m.grafana_values(payload)
