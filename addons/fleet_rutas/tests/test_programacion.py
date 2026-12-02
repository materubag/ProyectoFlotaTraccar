"""Programación de recorridos: validación, cruces de horario, horarios repetidos y anulación."""
from datetime import timedelta

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Registro, Tabla, modelo

AHORA = doble._Datetime.fijo  # 29/11/2026 15:00 UTC


@pytest.fixture
def mundo(monkeypatch):
    importar = doble.instalar(monkeypatch)
    m = importar('models.fleet_asignacion')
    paradas = Filas([Registro(id=1, secuencia=1, minutos_desde_salida=0), Registro(id=2, secuencia=2, minutos_desde_salida=30)])
    ruta = Registro(id=1, name='Norte', estado='activa', parada_ids=paradas, duracion_estimada_min=20,
                    zona_horaria='America/Guayaquil')
    bus = Registro(id=1, license_plate='TBA-1', display_name='Bus 1', traccar_tracking_enabled=True)
    bus2 = Registro(id=2, license_plate='TBA-2', display_name='Bus 2', traccar_tracking_enabled=True)
    sin_gps = Registro(id=3, license_plate='X', display_name='X', traccar_tracking_enabled=False)
    chofer = Registro(id=5, name='Luis')
    viajes = Tabla()
    env = Entorno({'fleet.ruta': Tabla([ruta]), 'fleet.vehicle': Tabla([bus, bus2, sin_gps]),
                   'res.users': Tabla([chofer]), 'fleet.recorrido': viajes})
    # Las reglas de horario se prueban sin conductor; su obligatoriedad tiene prueba propia.
    env.context = {'sin_conductor': True}

    def nuevo(valores):
        registro = Registro(
            id=100 + len(viajes.registros), estado='programado', fecha_fin_real=False, simulado=False,
            serie=valores.get('serie', False), fecha_inicio=valores['fecha_inicio'],
            fecha_fin_estimada=valores['fecha_fin_estimada'], ruta_id=ruta,
            vehicle_id=env['fleet.vehicle'].browse(valores['vehicle_id']),
            conductor_id=env['res.users'].browse(valores['conductor_id']) if valores['conductor_id'] else Registro(id=0))
        registro.action_cancelar = lambda: registro.write({'estado': 'cancelado'})
        viajes.registros.append(registro)
        return registro

    def crear(valores):
        return Filas(nuevo(v) for v in valores) if isinstance(valores, list) else nuevo(valores)

    def explorar(ids=()):
        encontrado = [r for r in viajes.registros if r.id == ids]
        return encontrado[0] if encontrado else Registro(id=0)

    programador = modelo(m.FleetRecorridoAsignacion, env, search=viajes.search, create=crear, browse=explorar,
                         check_access_rights=lambda *a: True)
    return Registro(id=1, m=m, p=programador, ruta=ruta, bus=bus, chofer=chofer, viajes=viajes,
                    error=doble.UserError)


def test_programar_exige_conductor_salvo_en_la_asignacion_rapida(mundo):
    mundo.p.env.context.clear()
    entrada = datos()
    with pytest.raises(doble.UserError, match='conductor'):
        mundo.p.guardar_asignacion(entrada)
    with pytest.raises(doble.UserError, match='conductor'):
        mundo.p.programar_horario({'ruta_id': 1, 'desde': '2026-12-07', 'hasta': '2026-12-07', 'dias': [0],
                                   'salidas': [{'hora': '07:00', 'vehicle_id': 1}]})
    assert mundo.p.guardar_asignacion(datos(conductor_id=5))


def datos(**cambios):
    base = {'ruta_id': 1, 'vehicle_id': 1, 'fecha_inicio': AHORA + timedelta(days=1), 'conductor_id': False}
    base.update(cambios)
    return base


def test_crea_y_modifica_un_recorrido(mundo):
    creado = mundo.p.guardar_asignacion(datos(conductor_id=5))
    viaje = mundo.viajes.registros[0]
    assert creado == viaje.id
    assert viaje.fecha_fin_estimada - viaje.fecha_inicio == timedelta(minutes=30)
    nueva = AHORA + timedelta(days=2)
    viaje.write = lambda valores: viaje.__dict__.update(valores)
    assert mundo.p.guardar_asignacion(datos(vehicle_id=2, fecha_inicio=nueva), viaje.id) == viaje.id
    assert viaje.fecha_inicio == nueva
    assert viaje.vehicle_id == 2


@pytest.mark.parametrize('cambios,mensaje', [
    ({'ruta_id': 0}, 'Indique'), ({'fecha_inicio': False}, 'Indique'), ({'vehicle_id': 3}, 'seguimiento'),
    ({'fecha_inicio': AHORA - timedelta(hours=1)}, 'pasado')])
def test_rechaza_datos_invalidos(mundo, cambios, mensaje):
    entrada = datos(**cambios)
    with pytest.raises(mundo.error, match=mensaje):
        mundo.p.guardar_asignacion(entrada)


def test_rechaza_ruta_inactiva_o_sin_paradas(mundo):
    mundo.ruta.estado = 'borrador'
    entrada = datos()
    with pytest.raises(mundo.error, match='activa'):
        mundo.p.guardar_asignacion(entrada)


def test_no_modifica_recorridos_iniciados_o_inexistentes(mundo):
    mundo.p.guardar_asignacion(datos())
    mundo.viajes.registros[0].estado = 'en_curso'
    entrada = datos()
    with pytest.raises(mundo.error, match='programado'):
        mundo.p.guardar_asignacion(entrada, mundo.viajes.registros[0].id)
    entrada = datos()
    with pytest.raises(mundo.error, match='no existe'):
        mundo.p.guardar_asignacion(entrada, 999)


def test_el_cruce_describe_el_horario_ocupado(mundo):
    mundo.p.guardar_asignacion(datos(conductor_id=5))
    choque = datos(fecha_inicio=AHORA + timedelta(days=1, minutes=10))
    with pytest.raises(mundo.error) as fallo:
        mundo.p.guardar_asignacion(choque)
    mensaje = str(fallo.value)
    assert mensaje.startswith('El vehículo ya está asignado: 30/11/2026 de 10:00 a 10:30')
    assert 'ruta "Norte"' in mensaje
    assert 'bus TBA-1' in mensaje
    assert 'conductor Luis' in mensaje
    with pytest.raises(mundo.error, match='El conductor ya está asignado'):
        mundo.p.guardar_asignacion(dict(choque, vehicle_id=2, conductor_id=5))
    # Salir justo al terminar el anterior es válido.
    assert mundo.p.guardar_asignacion(datos(fecha_inicio=AHORA + timedelta(days=1, minutes=30)))


def test_la_restriccion_del_modelo_ignora_simulados_y_vencidos(mundo):
    mundo.p.guardar_asignacion(datos())
    existente = mundo.viajes.registros[0]
    repetido = Registro(id=200, estado='programado', simulado=False, fecha_inicio=existente.fecha_inicio,
                        fecha_fin_estimada=None, ruta_id=mundo.ruta, vehicle_id=existente.vehicle_id,
                        conductor_id=Registro(id=0))
    for cambios in ({'simulado': True}, {'estado': 'cancelado'}, {'fecha_inicio': AHORA - timedelta(days=1)}):
        mundo.m.FleetRecorridoAsignacion._check_horario_libre(Mismo(mundo.p, [Registro(**dict(repetido.__dict__, **cambios))]))
    entrada = Mismo(mundo.p, [repetido])
    with pytest.raises(mundo.error, match='ya está asignado'):
        mundo.m.FleetRecorridoAsignacion._check_horario_libre(entrada)


class Mismo(list):
    """self con varios registros y los métodos del programador."""

    def __init__(self, programador, filas):
        super().__init__(filas)
        self._comprobar_cruce = programador._comprobar_cruce


def horario(**cambios):
    base = {'ruta_id': 1, 'desde': '2026-12-07', 'hasta': '2026-12-13', 'dias': [0, 1, 2],
            'excluir': ['2026-12-08'], 'salidas': [{'hora': '07:00', 'vehicle_id': 1},
                                                   {'hora': '09:00', 'vehicle_id': 1, 'conductor_id': 5}]}
    base.update(cambios)
    return base


def test_horario_revisa_sin_crear_y_crea_en_hora_local(mundo):
    plan = mundo.p.programar_horario(horario(), True)
    assert plan['crear'] == 4
    assert not plan['serie']
    assert not mundo.viajes.registros
    assert plan['recorridos'][1] == {'fecha': '2026-12-07', 'hora': '09:00', 'vehiculo': 'TBA-1', 'conductor': 'Luis'}
    hecho = mundo.p.programar_horario(horario(), False)
    assert len(mundo.viajes.registros) == 4
    assert len({v.serie for v in mundo.viajes.registros}) == 1
    assert hecho['serie']
    assert mundo.viajes.registros[0].fecha_inicio.hour == 12


def test_horario_marca_los_cruces_y_no_crea_sin_confirmacion(mundo):
    seguidas = horario(salidas=[{'hora': '07:00', 'vehicle_id': 1}, {'hora': '07:10', 'vehicle_id': 1}])
    plan = mundo.p.programar_horario(seguidas, True)
    assert plan['crear'] == 2
    assert [o['ocupado'] for o in plan['omitidos']] == [True, True]
    assert 'las 07:00' in plan['omitidos'][0]['motivo']
    with pytest.raises(mundo.error, match='horarios ocupados'):
        mundo.p.programar_horario(seguidas, False)
    assert mundo.p.programar_horario(dict(seguidas, solo_libres=True), False)['crear'] == 2
    repetido = mundo.p.programar_horario(seguidas, True)
    assert repetido['crear'] == 0
    with pytest.raises(mundo.error, match='Ninguna salida'):
        mundo.p.programar_horario(seguidas, False)


def test_horario_informa_las_salidas_pasadas_sin_marcarlas_como_ocupadas(mundo):
    plan = mundo.p.programar_horario(horario(desde='2026-11-02', hasta='2026-11-04', excluir=[]), True)
    assert plan['crear'] == 0
    assert not any(o['ocupado'] for o in plan['omitidos'])


@pytest.mark.parametrize('cambios,mensaje', [
    ({'dias': []}, 'Indique'), ({'salidas': []}, 'Indique'), ({'salidas': [{'hora': '07:00'}]}, 'vehículo'),
    ({'salidas': [{'hora': 'tarde', 'vehicle_id': 1}]}, 'Revise'), ({'desde': 'ayer'}, 'Revise'),
    ({'hasta': '2026-12-01'}, 'periodo'), ({'hasta': '2028-01-01'}, 'periodo'),
    ({'salidas': [{'hora': '07:00', 'vehicle_id': 1}] * 13}, 'salidas por día'),
    ({'hasta': '2027-05-30', 'dias': list(range(7)),
      'salidas': [{'hora': '07:00', 'vehicle_id': 1}, {'hora': '09:00', 'vehicle_id': 1}]}, 'acorte')])
def test_horario_valida_los_limites(mundo, cambios, mensaje):
    entrada = horario(**cambios)
    with pytest.raises(mundo.error, match=mensaje):
        mundo.p.programar_horario(entrada, True)


def test_anular_serie_afecta_a_este_y_los_siguientes(mundo):
    mundo.p.programar_horario(horario(), False)
    ordenados = sorted(mundo.viajes.registros, key=lambda v: v.fecha_inicio)
    assert mundo.p.anular_serie(ordenados[2].id) == 2
    assert [v.estado for v in ordenados] == ['programado', 'programado', 'cancelado', 'cancelado']
    suelto = mundo.p.guardar_asignacion(datos(vehicle_id=2))
    with pytest.raises(mundo.error, match='no pertenece'):
        mundo.p.anular_serie(suelto)
