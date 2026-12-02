"""Carga de los tres módulos, ajustes, avisos al crear incidencias y reglas menores."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla, modelo

ADDONS = Path(__file__).resolve().parents[2]


@pytest.fixture
def importar(monkeypatch):
    return doble.instalar(monkeypatch)


@pytest.mark.parametrize('addon,esperados', [
    ('fleet_rutas', ('models.fleet_ruta', 'models.fleet_unicos', 'controllers.mobile', 'controllers.analytics_pdf')),
    ('fleet_reports', ('models.res_config_settings', 'models.fleet_reports_dashboard')),
    ('fleet_traccar', ('models.res_config_settings', 'models.fleet_vehicle'))])
def test_cada_modulo_importa_todas_sus_partes(importar, monkeypatch, addon, esperados):
    pytest.importorskip('reportlab')
    nombre = 'carga_' + addon
    spec = importlib.util.spec_from_file_location(
        nombre, ADDONS / addon / '__init__.py', submodule_search_locations=[str(ADDONS / addon)])
    paquete = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, nombre, paquete)
    try:
        spec.loader.exec_module(paquete)
        for parte in esperados:
            assert '%s.%s' % (nombre, parte) in sys.modules, parte
    finally:
        for cargado in [n for n in sys.modules if n.startswith(nombre + '.')]:
            del sys.modules[cargado]


class Grupos:
    def __init__(self, *nombres):
        self.nombres = set(nombres)

    def __or__(self, otro):
        return Grupos(*(self.nombres | otro.nombres))

    def __and__(self, otro):
        return Grupos(*(self.nombres & otro.nombres))

    def __contains__(self, otro):
        return otro.nombres <= self.nombres

    def __bool__(self):
        return bool(self.nombres)


@pytest.mark.parametrize('grupos,permitido', [
    (('app',), True), (('driver',), True), (('interno',), True), (('app', 'interno'), False),
    (('driver', 'interno'), False)])
def test_una_cuenta_de_la_app_no_puede_ser_interna(importar, grupos, permitido):
    m = importar('models.fleet_mobile')
    referencias = {'fleet_rutas.group_mobile_user': Grupos('app'), 'fleet_rutas.group_mobile_driver': Grupos('driver'),
                   'base.group_user': Grupos('interno')}
    env = Entorno({'res.groups': Grupos()}, referencias=referencias)
    usuario = Registro(id=1, groups_id=Grupos(*grupos))

    class Usuarios(list):
        pass

    registros = Usuarios([usuario])
    registros.env = env
    if permitido:
        m.FleetMobileUser._check_mobile_role(registros)
    else:
        with pytest.raises(doble.ValidationError):
            m.FleetMobileUser._check_mobile_role(registros)


def test_solo_pasajeros_siguen_rutas(importar):
    m = importar('models.fleet_mobile')
    pasajero, otro = Registro(id=1, has_group=lambda g: True), Registro(id=2, has_group=lambda g: False)
    m.FleetMobileRuta._check_mobile_assignees([Registro(id=1, mobile_user_ids=[pasajero])])
    entrada = [Registro(id=1, mobile_user_ids=[otro])]
    with pytest.raises(doble.ValidationError):
        m.FleetMobileRuta._check_mobile_assignees(entrada)


def test_claves_web_push_solo_por_el_administrador_y_una_vez(importar, monkeypatch):
    m = importar('models.fleet_mobile')
    clave = MagicMock()
    clave.public_key.return_value.public_bytes.return_value = b'publica'
    clave.private_bytes.return_value = b'privada'
    ec = SimpleNamespace(generate_private_key=lambda curva: clave, SECP256R1=lambda: None)
    for nombre, valor in (
            ('cryptography', SimpleNamespace()), ('cryptography.hazmat', SimpleNamespace()),
            ('cryptography.hazmat.primitives', SimpleNamespace(serialization=MagicMock())),
            ('cryptography.hazmat.primitives.asymmetric', SimpleNamespace(ec=ec)),
            ('cryptography.hazmat.primitives.asymmetric.ec', ec),
            ('cryptography.hazmat.primitives.serialization', MagicMock())):
        monkeypatch.setitem(sys.modules, nombre, valor)
    parametros = Parametros()
    admin = [False]
    env = Entorno({'ir.config_parameter': parametros}, user=Registro(id=1, has_group=lambda g: admin[0]))
    ajustes = modelo(m.FleetMobileSettings, env)
    with pytest.raises(doble.AccessError):
        ajustes.action_generate_mobile_keys()
    admin[0] = True
    assert ajustes.action_generate_mobile_keys()['tag'] == 'reload'
    assert parametros.valores['fleet_rutas.vapid_public'] == 'cHVibGljYQ'
    with pytest.raises(doble.ValidationError):
        ajustes.action_generate_mobile_keys()


@pytest.mark.parametrize('cambios,avisos', [
    ({}, 1), ({'resuelta': True}, 0), ({'validacion': 'falso'}, 0), ({'publicada': False}, 0)])
def test_una_incidencia_nueva_encola_avisos_para_los_seguidores(importar, monkeypatch, cambios, avisos):
    m = importar('models.fleet_mobile')
    seguidor = Registro(id=4, active=True, has_group=lambda g: True)
    ruta = Registro(id=1, publicada_app=cambios.get('publicada', True), mobile_user_ids=Filas([seguidor]))
    incidencia = Registro(id=9, resuelta=cambios.get('resuelta', False), validacion=cambios.get('validacion', 'pendiente'),
                          ruta_id=ruta)
    cola = Tabla()
    env = Entorno({'fleet.mobile.push': Tabla([Registro(id=2, user_id=4)]), 'fleet.mobile.delivery': cola})
    monkeypatch.setattr(m.FleetMobileIncidence.__mro__[1], 'create', lambda self, lista: [incidencia], raising=False)
    assert modelo(m.FleetMobileIncidence, env).create([{}]) == [incidencia]
    assert len(cola.registros) == avisos


def test_avisos_de_dato_repetido_y_copias(importar, monkeypatch):
    u = importar('models.fleet_unicos')
    otro = Registro(id=1, license_plate='PBA-1', vin_sn='V1', traccar_unique_id='G1', traccar_device_id=5,
                    name='Norte', code='N', display_name='Otro')
    tabla = Tabla([otro])

    def formulario(modelo_odoo, **datos):
        return Registro(id=2, env=Entorno({modelo_odoo: tabla}), _name=modelo_odoo,
                        _origin=SimpleNamespace(ids=[]), **datos)

    vehiculo = formulario('fleet.vehicle', license_plate='pba 1', vin_sn='v1', traccar_unique_id='g1', traccar_device_id=5)
    clase = u.FleetVehicleUnico
    for metodo, palabra in ((clase._onchange_placa, 'placa'), (clase._onchange_chasis, 'chasis'),
                            (clase._onchange_dispositivo, 'dispositivo')):
        assert palabra in metodo(vehiculo)['warning']['message']
    with pytest.raises(doble.ValidationError, match='placa'):
        clase._check_datos_unicos([vehiculo])
    ruta = formulario('fleet.ruta', name='Sur', code=' n ')
    assert 'código' in u.FleetRutaUnica._onchange_codigo_ruta(ruta)['warning']['message']
    base = clase.__mro__[1]
    monkeypatch.setattr(base, 'copy', lambda self, default=None: default, raising=False)
    assert clase.__new__(clase).copy() == {'license_plate': False}
    copia = modelo(u.FleetRutaUnica, Entorno({'fleet.ruta': tabla}), name='Norte', ensure_one=lambda: None)
    assert copia.copy() == {'name': 'Norte (copia)'}
    assert copia.copy({'name': 'Elegido'}) == {'name': 'Elegido'}


@pytest.mark.parametrize('cumplida,retraso,estado,puntual', [
    (False, 0, 'omitida', False), (True, 6, 'tardía', False), (True, -6, 'adelantada', False),
    (True, 5, 'puntual', True), (True, -5, 'puntual', True)])
def test_cumplimiento_de_parada(importar, cumplida, retraso, estado, puntual):
    m = importar('models.fleet_cumplimiento_parada')
    Control = type('Control', (m.FleetCumplimientoParada, Registro), {})
    recorrido = Registro(id=1, name='Viaje', fecha_inicio=False, hora_programada=lambda p: 'hora')
    control = Control(id=1, cumplida=cumplida, retraso_min=retraso, recorrido_id=recorrido,
                      parada_id=Registro(id=2, name='Parque', tolerancia_min=5))
    assert control.estado_cumplimiento() == estado
    m.FleetCumplimientoParada._compute_puntual([control])
    m.FleetCumplimientoParada._compute_display_name([control])
    m.FleetCumplimientoParada._compute_hora_programada([control])
    assert control.puntual is puntual
    assert control.display_name == 'Parque (Viaje)'
    assert control.hora_programada is False
    recorrido.fecha_inicio = doble._Datetime.fijo
    m.FleetCumplimientoParada._compute_hora_programada([control])
    assert control.hora_programada == 'hora'
