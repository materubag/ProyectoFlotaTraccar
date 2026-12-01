"""Rutas, paradas y trazado de referencia."""
import json
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
import requests

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla

AHORA = doble._Datetime.fijo


@pytest.fixture
def modulos(monkeypatch):
    importar = doble.instalar(monkeypatch)
    return Registro(id=1, ruta=importar('models.fleet_ruta'), trazado=importar('models.fleet_trazado'),
                    monkeypatch=monkeypatch)


def parada(clase, identificador, lng, minutos=0, **extra):
    datos = dict(id=identificador, name='P%d' % identificador, secuencia=identificador, latitud=-1.25,
                 longitud=lng, minutos_desde_salida=minutos, radio_proximidad_m=50.0, tolerancia_min=5, tipo='intermedia')
    datos.update(extra)
    return clase(**datos)


def ruta_con_paradas(modulos, **extra):
    Ruta = type('Ruta', (modulos.trazado.FleetRutaTrazado, Registro), {})
    paradas = Filas([parada(Registro, 1, -78.62), parada(Registro, 2, -78.61, 15)])
    ruta = Ruta(id=1, parada_ids=paradas, trazado=False, trazado_firma=False, trazado_vigente=False,
                check_access_rights=lambda modo: True, env=None)
    for nombre, valor in extra.items():
        setattr(ruta, nombre, valor)
    return ruta


def test_validaciones_de_ruta_y_parada(modulos):
    m = modulos.ruta
    buena = Registro(id=1, zona_horaria='America/Guayaquil', distancia_estimada_km=1, duracion_estimada_min=10)
    m.FleetRuta._check_ruta([buena])
    for cambios in ({'zona_horaria': 'Marte/Base'}, {'distancia_estimada_km': -1}, {'duracion_estimada_min': -5}):
        entrada = [Registro(**dict(buena.__dict__, **cambios))]
        with pytest.raises(doble.ValidationError):
            m.FleetRuta._check_ruta(entrada)
    correcta = parada(Registro, 1, -78.62)
    m.FleetParada._check_coordenadas([correcta])
    m.FleetParada._check_parametros([correcta])
    for cambios, regla in (({'latitud': 91}, '_check_coordenadas'), ({'longitud': 181}, '_check_coordenadas'),
                           ({'minutos_desde_salida': 1440}, '_check_parametros'),
                           ({'radio_proximidad_m': 0}, '_check_parametros'),
                           ({'tolerancia_min': -1}, '_check_parametros')):
        accion = getattr(m.FleetParada, regla)
        entrada = [parada(Registro, 1, -78.62, **cambios)]
        with pytest.raises(doble.ValidationError):
            accion(entrada)


def test_calculos_derivados_de_la_ruta(modulos):
    m = modulos.ruta
    ruta = Registro(id=1, name='Norte', code='R1', distancia_estimada_km=10, duracion_estimada_min=30,
                    parada_ids=Filas([Registro(id=1, active=True), Registro(id=2, active=False)]))
    m.FleetRuta._compute_total_paradas([ruta])
    m.FleetRuta._compute_velocidad_promedio([ruta])
    assert ruta.total_paradas == 1
    assert ruta.velocidad_promedio_kmh == 20
    ruta.duracion_estimada_min = 0
    m.FleetRuta._compute_velocidad_promedio([ruta])
    assert ruta.velocidad_promedio_kmh == 0
    assert m.FleetRuta.name_get([ruta, Registro(id=2, name='Sur', code=False)]) == [(1, '[R1] Norte'), (2, 'Sur')]
    for accion, estado in (('action_activar', 'activa'), ('action_suspender', 'suspendida'),
                           ('action_mantenimiento', 'mantenimiento')):
        getattr(m.FleetRuta, accion)(ruta)
        assert ruta.estado == estado


def test_reemplazar_paradas_conserva_las_iguales(modulos):
    m = modulos.ruta
    Parada = type('Parada', (m.FleetParada, Registro), {})
    Parada.write = lambda self, valores: self.__dict__.update(valores)
    anteriores = [parada(Parada, 1, -78.62), parada(Parada, 2, -78.61)]
    tabla = Tabla(anteriores)
    en_curso = Tabla()
    ruta = Registro(id=1, parada_ids=Filas(anteriores), invalidate_recordset=lambda campos: None,
                    env=Entorno({'fleet.parada': tabla, 'fleet.recorrido': en_curso}))
    igual = {k: getattr(anteriores[0], k) for k in ('name', 'tipo', 'secuencia', 'latitud', 'longitud',
                                                    'minutos_desde_salida', 'radio_proximidad_m', 'tolerancia_min')}
    igual['name'] = 'Renombrada'
    cambiada = dict(igual, secuencia=2, latitud=-1.30, name='Nueva')
    en_curso.registros.append(Registro(id=5, ruta_id=1, estado='en_curso'))
    with pytest.raises(doble.UserError, match='en curso'):
        m.FleetRuta.reemplazar_paradas(ruta, [igual, cambiada])
    en_curso.registros.clear()
    m.FleetRuta.reemplazar_paradas(ruta, [igual, cambiada])
    assert anteriores[0].name == 'Renombrada'
    assert anteriores[1].borrado
    assert tabla.registros[-1].name == 'Nueva'
    assert tabla.registros[-1].ruta_id == 1


def test_referencia_usa_rectas_sin_trazado_vigente(modulos):
    ruta = ruta_con_paradas(modulos)
    assert ruta.puntos_referencia() == [(-1.25, -78.62), (-1.25, -78.61)]
    ruta.trazado = json.dumps([[-1.25, -78.62], [-1.251, -78.615], [-1.25, -78.61]])
    ruta.trazado_firma = ruta._firma_paradas()
    modulos.trazado.FleetRutaTrazado._compute_trazado_vigente([ruta])
    assert ruta.trazado_vigente
    assert len(ruta.puntos_referencia()) == 3
    ruta.parada_ids[0].latitud = -1.26
    modulos.trazado.FleetRutaTrazado._compute_trazado_vigente([ruta])
    assert ruta.trazado_vigente is False


def test_guardar_y_quitar_trazado(modulos):
    ruta = ruta_con_paradas(modulos)
    ruta.env = Entorno({'fleet.recorrido': Tabla()})
    puntos = [[-1.25, -78.62], [-1.25, -78.61]]
    ruta.guardar_trazado(puntos, 'osrm')
    assert ruta.trazado_origen == 'osrm'
    assert 1.0 < ruta.distancia_estimada_km < 1.2
    for malos, origen in ((puntos, 'otro'), ([['a', 'b']], 'osrm'), (puntos[:1], 'osrm'),
                          ([[95, 0], [0, 0]], 'gps')):
        with pytest.raises(doble.UserError):
            ruta.guardar_trazado(malos, origen)
    ruta.env['fleet.recorrido'].registros.append(Registro(id=3, ruta_id=Registro(id=9)))
    with pytest.raises(doble.UserError, match='no pertenece'):
        ruta.guardar_trazado(puntos, 'gps', 3)
    ruta.quitar_trazado()
    assert ruta.trazado is False
    assert ruta.action_abrir_trazado()['url'] == '/fleet_rutas/trazado/1'


def respuesta(datos):
    r = MagicMock()
    r.json.return_value = datos
    return r


def test_propuesta_con_osrm(modulos):
    t = modulos.trazado
    ruta = ruta_con_paradas(modulos, env=Entorno({'ir.config_parameter': Parametros(
        fleet_rutas__osrm_url='http://osrm/')}))
    geometria = {'code': 'Ok', 'routes': [{'geometry': {'coordinates': [[-78.62, -1.25], [-78.61, -1.25]]}}]}

    def consultar(url, params=None, **kwargs):
        if '/nearest/' in url:
            return respuesta({'code': 'Ok', 'waypoints': [{'location': [-78.62, -1.25], 'distance': 3}]})
        return respuesta(geometria)

    modulos.monkeypatch.setattr(t.requests, 'get', consultar)
    propuesta = ruta.generar_trazado_osrm()
    assert propuesta['origen'] == 'osrm'
    assert propuesta['paradas_lejanas'] == []
    assert not propuesta['simulado']
    modulos.monkeypatch.setattr(t.requests, 'get', lambda *a, **k: respuesta({'code': 'NoRoute'}))
    with pytest.raises(doble.UserError, match='OSRM'):
        ruta.generar_trazado_osrm()
    ruta.parada_ids = Filas([ruta.parada_ids[0]])
    with pytest.raises(doble.UserError, match='dos paradas'):
        ruta.generar_trazado_osrm()


def test_ajuste_a_la_calzada_elige_la_combinacion_mas_corta(modulos):
    t = modulos.trazado
    puntos = [(-78.62, -1.25), (-78.61, -1.25)]

    def consultar(url, params=None, **kwargs):
        if '/table/' in url:
            return respuesta({'code': 'Ok', 'distances': [[0, 0, 900, 100], [0, 0, 800, 700],
                                                          [900, 800, 0, 0], [100, 700, 0, 0]]})
        lon = float(url.rsplit('/', 1)[1].split(',')[0])
        return respuesta({'code': 'Ok', 'waypoints': [
            {'location': [lon, -1.25], 'distance': 2}, {'location': [lon, -1.2501], 'distance': 12},
            {'location': [lon, -1.26], 'distance': 900}]})

    modulos.monkeypatch.setattr(t.requests, 'get', consultar)
    assert t.ajustar_paradas_a_calzada('http://osrm', puntos) == [(-78.62, -1.25), (-78.61, -1.2501)]

    def caido(*a, **k):
        raise requests.ConnectionError()

    modulos.monkeypatch.setattr(t.requests, 'get', caido)
    assert t.ajustar_paradas_a_calzada('http://osrm', puntos) == puntos
    muchos = puntos * 60
    assert t.ajustar_paradas_a_calzada('http://osrm', muchos) == muchos


def test_trazado_desde_recorrido(modulos):
    ruta = ruta_con_paradas(modulos)
    lecturas = Filas([Registro(id=i, latitud=-1.25, longitud=-78.62 + i * 0.001, precision_m=5,
                               timestamp=AHORA + timedelta(seconds=30 * i)) for i in range(1, 11)])
    lecturas.insert(0, Registro(id=99, latitud=-1.25, longitud=-78.62, precision_m=5, timestamp=AHORA))
    viaje = Registro(id=3, ruta_id=ruta, posicion_ids=lecturas, simulado=True)
    ruta.env = Entorno({'fleet.recorrido': Tabla([viaje])})
    propuesta = ruta.trazado_desde_recorrido(3)
    assert propuesta['origen'] == 'gps'
    assert propuesta['simulado']
    assert propuesta['recorrido_id'] == 3
    viaje.posicion_ids = Filas(lecturas[:5])
    with pytest.raises(doble.UserError, match='no pasa cerca'):
        ruta.trazado_desde_recorrido(3)
    viaje.posicion_ids = Filas()
    with pytest.raises(doble.UserError, match='suficientes'):
        ruta.trazado_desde_recorrido(3)
    with pytest.raises(doble.UserError, match='no pertenece'):
        ruta.trazado_desde_recorrido(44)
