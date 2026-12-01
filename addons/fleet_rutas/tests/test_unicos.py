"""Datos que no se repiten y vehículos sin conductor fijo."""
from types import SimpleNamespace

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Registro, Tabla


@pytest.fixture
def unicos(monkeypatch):
    return doble.instalar(monkeypatch)('models.fleet_unicos')


def rutas(*nombres):
    return Tabla([Registro(id=i, name=n, code=False, display_name=n) for i, n in enumerate(nombres, 1)])


def test_clave_ignora_mayusculas_espacios_y_separadores_de_identificadores(unicos):
    assert unicos.clave('  Ruta   Centro ') == unicos.clave('ruta centro')
    assert unicos.clave('PBA-1234', True) == unicos.clave('pba 12.34', True)
    assert unicos.clave('Ruta A-1') != unicos.clave('Ruta A1')


def test_repetido_excluye_el_propio_registro_y_los_vacios(unicos):
    tabla = rutas('Ficoa - UTA', 'Huachi')
    assert unicos.repetido(tabla, 'name', ' ficoa -  uta ').id == 1
    assert unicos.repetido(tabla, 'name', 'Ficoa - UTA', excluir=[1]) is None
    assert unicos.repetido(tabla, 'name', '') is None
    assert unicos.repetido(tabla, 'code', 'X') is None


def test_nombre_libre_numera_los_repetidos(unicos):
    tabla = rutas('Huachi', 'Huachi 2')
    assert unicos.nombre_libre(tabla, 'Ficoa') == 'Ficoa'
    assert unicos.nombre_libre(tabla, 'huachi') == 'huachi 3'


def registro(tabla, propio, **datos):
    return Registro(id=propio or 99, env=Entorno({'fleet.ruta': tabla}), _name='fleet.ruta',
                    _origin=SimpleNamespace(ids=[propio] if propio else []), **datos)


def test_guardar_un_dato_repetido_se_rechaza(unicos):
    tabla = rutas('Huachi')
    entrada = [registro(tabla, 2, name='HUACHI', code=False)]
    with pytest.raises(doble.ValidationError, match='Ya existe el nombre de ruta'):
        unicos.FleetRutaUnica._check_ruta_unica(entrada)
    unicos.FleetRutaUnica._check_ruta_unica([registro(tabla, 1, name='Huachi', code=False)])


def test_el_formulario_avisa_antes_de_guardar(unicos):
    tabla = rutas('Huachi')
    aviso = unicos.FleetRutaUnica._onchange_nombre_ruta(registro(tabla, None, name='huachi', code=False))
    assert 'Cámbielo' in aviso['warning']['message']
    assert unicos.FleetRutaUnica._onchange_nombre_ruta(registro(tabla, None, name='Otra', code=False)) is None


def test_el_conductor_no_se_guarda_en_el_vehiculo(unicos, monkeypatch):
    base = unicos.FleetVehicleUnico.__mro__[1]
    monkeypatch.setattr(base, 'write', lambda self, vals: vals, raising=False)
    monkeypatch.setattr(base, 'create', lambda self, lista: lista, raising=False)
    vehiculo = unicos.FleetVehicleUnico.__new__(unicos.FleetVehicleUnico)
    vehiculo.env = Entorno()
    datos = {'license_plate': 'PBA-1', 'driver_id': 7, 'future_driver_id': 8}
    assert vehiculo.write(datos) == {'license_plate': 'PBA-1'}
    assert vehiculo.create([datos]) == [{'license_plate': 'PBA-1'}]


@pytest.mark.parametrize('placa, valida', [
    ('ABC-1234', True), ('PBA-0001', True), ('=A', False), ('ABC1234', False), ('ABC-123', False),
    ('AB-1234', False), ('ABCD-1234', False), ('ABC-12345', False), ('abc-1234', False), (False, True),
])
def test_placa_en_formato_ecuatoriano(unicos, placa, valida):
    vehiculo = unicos.FleetVehicleUnico
    registros = [Registro(id=1, license_plate=placa)]

    class Vehiculos(list):
        env = Entorno()

    if valida:
        vehiculo._check_formato_placa(Vehiculos(registros))
    else:
        entrada = Vehiculos(registros)
        with pytest.raises(doble.ValidationError, match='ABC-1234'):
            vehiculo._check_formato_placa(entrada)


def test_los_procesos_internos_conservan_su_identificador(unicos):
    class Vehiculos(list):
        env = Entorno()

    Vehiculos.env.su = True
    unicos.FleetVehicleUnico._check_formato_placa(Vehiculos([Registro(id=1, license_plate='DEMO-UTA-01')]))


def test_la_placa_se_pasa_a_mayusculas(unicos):
    assert unicos.mayusculas({'license_plate': ' abc-1234 '}) == {'license_plate': 'ABC-1234'}
    assert unicos.mayusculas({'license_plate': False}) == {'license_plate': False}


def test_solo_lo_que_escribe_una_persona_pasa_a_mayusculas(unicos):
    vehiculo = unicos.FleetVehicleUnico
    persona, proceso = type('V', (), {'env': Entorno()})(), type('V', (), {'env': Entorno()})()
    proceso.env.su = True
    datos = {'license_plate': 'bus de prueba', 'driver_id': 7}
    assert vehiculo._valores_vehiculo(persona, datos) == {'license_plate': 'BUS DE PRUEBA'}
    assert vehiculo._valores_vehiculo(proceso, datos) == {'license_plate': 'bus de prueba'}

