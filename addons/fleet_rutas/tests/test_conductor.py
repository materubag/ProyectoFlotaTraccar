"""Reglas del conductor: turno, inicio, novedades, historial, horario y justificaciones."""
from datetime import timedelta

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Registro, Tabla, modelo

AHORA = doble._Datetime.fijo  # 29/11/2026 15:00 UTC (domingo, 10:00 en Ecuador)
TIPOS = [('retraso', 'Retraso'), ('novedad', 'Novedad del conductor'), ('desviacion', 'Desviación')]


@pytest.fixture
def mundo(monkeypatch):
    importar = doble.instalar(monkeypatch)
    m = importar('models.fleet_mobile_driver')
    conductor = Registro(id=5, name='Ana', tz='America/Guayaquil')
    parada = Registro(id=1, name='Salida', latitud=-1.25, longitud=-78.62, secuencia=1, minutos_desde_salida=0)
    destino = Registro(id=2, name='Campus', latitud=-1.25, longitud=-78.61, secuencia=2, minutos_desde_salida=15)
    vehiculo = Registro(id=3, license_plate='TBA-1', display_name='Bus')
    ruta = Registro(id=4, name='Ruta Norte', trazado_vigente=False, duracion_estimada_min=30,
                    puntos_referencia=lambda: [(-1.25, -78.62), (-1.25, -78.61)])

    def recorrido(identificador, estado='programado', salida=AHORA, **extra):
        datos = dict(id=identificador, estado=estado, fecha_inicio=salida, ruta_id=ruta, vehicle_id=vehiculo,
                     conductor_id=conductor, cumplimiento_parada_ids=Filas(), incidencia_ids=Filas(),
                     fecha_fin_estimada=salida + timedelta(minutes=30), fecha_inicio_real=None,
                     fecha_fin_real=None, distancia_real_km=0.0,
                     paradas_del_recorrido=lambda: Filas([parada, destino]),
                     hora_programada=lambda p: salida)
        datos.update(extra)
        return Registro(**datos)

    recorridos = Tabla()
    posiciones = Tabla()
    incidencias = Tabla(campos={'tipo': Registro(selection=TIPOS)})
    puntos = Registro(id=1, _puntos=lambda r: [{'lat': -1.25, 'lng': -78.62}])
    env = Entorno({'fleet.recorrido': recorridos, 'fleet.posicion.gps': posiciones,
                   'fleet.incidencia': incidencias, 'fleet.mobile.app': puntos}, user=conductor)
    return Registro(id=1, m=m, driver=modelo(m.FleetMobileDriver, env), conductor=conductor, ruta=ruta,
                    vehiculo=vehiculo, parada=parada, destino=destino, recorrido=recorrido,
                    recorridos=recorridos, posiciones=posiciones, incidencias=incidencias, env=env,
                    error=doble.UserError)


def posicion(mundo, segundos=0, recorrido=None, **extra):
    datos = dict(id=len(mundo.posiciones.registros) + 1, vehicle_id=mundo.vehiculo, recorrido_id=recorrido or False,
                 timestamp=AHORA - timedelta(seconds=segundos), latitud=-1.25, longitud=-78.62,
                 velocidad_kmh=20.0, precision_m=8.2)
    datos.update(extra)
    mundo.posiciones.registros.append(Registro(**datos))


def incidencia(mundo, viaje, identificador, tipo='retraso', **extra):
    datos = dict(id=identificador, tipo=tipo, severidad='media', timestamp=AHORA, recorrido_id=viaje,
                 parada_id=Registro(id=0, name=False), descripcion='x', latitud=0, longitud=0, resuelta=False,
                 validacion='pendiente', justificacion=False, justificacion_fecha=None,
                 _fields={'tipo': Registro(selection=TIPOS)})
    datos.update(extra)
    registro = Registro(**datos)
    viaje.incidencia_ids.append(registro)
    mundo.incidencias.registros.append(registro)
    return registro


def test_turno_solo_incluye_los_recorridos_propios_de_hoy(mundo):
    otro = Registro(id=99)
    mundo.recorridos.registros += [
        mundo.recorrido(1), mundo.recorrido(2, salida=AHORA + timedelta(days=1)),
        mundo.recorrido(3, conductor_id=otro), mundo.recorrido(4, estado='cancelado')]
    turno = mundo.driver._turno(mundo.conductor)
    assert [t['id'] for t in turno['trips']] == [1]
    viaje = turno['trips'][0]
    assert viaje['can_start']
    assert viaje['vehicle'] == 'TBA-1'
    assert [s['state'] for s in viaje['stops']] == ['pendiente', 'pendiente']
    assert viaje['gps']['state'] == 'sin_senal'
    assert viaje['position'] is None
    assert {c['id'] for c in turno['categories']} == {'trafico', 'averia', 'desvio', 'otro'}


def test_no_inicia_fuera_de_la_ventana_ni_recorridos_ajenos(mundo):
    lejano = mundo.recorrido(1, salida=AHORA + timedelta(hours=5))
    iniciado = mundo.recorrido(2, estado='en_curso')
    mundo.recorridos.registros += [lejano, iniciado]
    for identificador in (1, 2, 77):
        with pytest.raises(mundo.error):
            mundo.driver._iniciar(mundo.conductor, identificador)


def test_sin_gps_pide_confirmacion_y_con_confirmacion_inicia(mundo):
    iniciados = []
    viaje = mundo.recorrido(1, action_iniciar=lambda momento: iniciados.append(momento))
    mundo.recorridos.registros.append(viaje)
    aviso = mundo.driver._iniciar(mundo.conductor, 1)
    assert aviso == {'ok': False, 'needs_confirm': True, 'message': aviso['message']}
    assert not iniciados
    assert mundo.driver._iniciar(mundo.conductor, 1, forzar=True)['ok']
    assert iniciados == [AHORA]


def test_finalizar_exige_recorrido_en_curso(mundo):
    cierres = []
    mundo.recorridos.registros += [mundo.recorrido(1),
                                   mundo.recorrido(2, estado='en_curso', action_completar=lambda: cierres.append(2))]
    with pytest.raises(mundo.error):
        mundo.driver._finalizar(mundo.conductor, 1)
    assert mundo.driver._finalizar(mundo.conductor, 2)['ok']
    assert cierres == [2]


def test_novedad_valida_categoria_estado_y_repeticion(mundo):
    mundo.recorridos.registros += [mundo.recorrido(1, estado='en_curso'), mundo.recorrido(2)]
    posicion(mundo, recorrido=mundo.recorridos.registros[0])
    with pytest.raises(mundo.error):
        mundo.driver._reportar(mundo.conductor, 2, 'averia', '')
    with pytest.raises(mundo.error):
        mundo.driver._reportar(mundo.conductor, 1, 'inventada', '')
    assert mundo.driver._reportar(mundo.conductor, 1, 'averia', '  Llanta   baja ')['ok']
    creada = mundo.incidencias.registros[-1]
    assert creada.descripcion == 'Avería del vehículo: Llanta baja'
    assert creada.severidad == 'alta'
    assert creada.latitud == -1.25
    creada.recorrido_id = 1
    with pytest.raises(mundo.error, match='hace poco'):
        mundo.driver._reportar(mundo.conductor, 1, 'averia', None)


def test_seguimiento_en_curso_indica_siguiente_parada_y_distancia(mundo):
    estimacion = {'motivo': None, 'paradas': [
        {'id': 1, 'nombre': 'Salida', 'estado': 'visitada', 'programada': AHORA, 'llegada': AHORA,
         'estimada': None, 'minutos': None, 'retraso_min': None, 'tolerancia_min': 5},
        {'id': 2, 'nombre': 'Campus', 'estado': 'pendiente', 'programada': AHORA - timedelta(minutes=3),
         'llegada': None, 'estimada': None, 'minutos': None, 'retraso_min': None, 'tolerancia_min': 5}]}
    viaje = mundo.recorrido(1, estado='en_curso', estimar_llegadas=lambda ahora: estimacion)
    posicion(mundo, segundos=5, recorrido=viaje)
    datos = mundo.driver._datos(viaje, AHORA)
    assert datos['next']['name'] == 'Campus'
    assert datos['next']['delay'] == 3.0
    assert 1000 < datos['next']['metres'] < 1200
    assert datos['position']['speed'] == 20
    assert datos['position']['stale'] is False


def test_distancia_se_omite_sin_senal_o_fuera_de_ruta(mundo):
    viaje = mundo.recorrido(1, estado='en_curso')
    assert mundo.driver._distancia(viaje, mundo.destino, AHORA) is None
    posicion(mundo, recorrido=viaje, latitud=-1.30)
    assert mundo.driver._distancia(viaje, mundo.destino, AHORA) is None
    mundo.ruta.puntos_referencia = lambda: [(-1.25, -78.62)]
    assert mundo.driver._distancia(viaje, mundo.destino, AHORA) is None


def test_recorrido_terminado_marca_paradas_omitidas(mundo):
    hecha = Registro(id=1, parada_id=mundo.parada, cumplida=True, timestamp_llegada=AHORA)
    viaje = mundo.recorrido(1, estado='con_incidencias', cumplimiento_parada_ids=Filas([hecha]))
    datos = mundo.driver._datos(viaje, AHORA)
    assert [s['state'] for s in datos['stops']] == ['visitada', 'omitida']
    assert datos['position'] is None
    assert datos['next'] is None


@pytest.mark.parametrize('cambios,admite', [
    ({}, True), ({'tipo': 'novedad'}, False), ({'resuelta': True}, False), ({'validacion': 'falso'}, False)])
def test_que_incidencias_admiten_justificacion(mundo, cambios, admite):
    viaje = mundo.recorrido(1, estado='completado')
    assert mundo.driver._justificable(incidencia(mundo, viaje, 1, **cambios)) is admite


def test_incidencias_antiguas_no_se_justifican(mundo):
    viaje = mundo.recorrido(1, salida=AHORA - timedelta(days=60))
    assert mundo.driver._justificable(incidencia(mundo, viaje, 1)) is False


def test_justificar_guarda_texto_normalizado_y_autor(mundo):
    viaje = mundo.recorrido(1, estado='completado')
    mundo.recorridos.registros.append(viaje)
    evento = incidencia(mundo, viaje, 8)
    with pytest.raises(mundo.error, match='entre 10 y 500'):
        mundo.driver._justificar(mundo.conductor, 8, 'corto')
    with pytest.raises(mundo.error, match='entre 10 y 500'):
        mundo.driver._justificar(mundo.conductor, 8, 'x' * 501)
    assert mundo.driver._justificar(mundo.conductor, 8, '  Calle   cerrada por obras ')['ok']
    assert evento.justificacion == 'Calle cerrada por obras'
    assert evento.justificacion_user_id == 5
    entrada = Registro(id=6)
    with pytest.raises(mundo.error, match='no pertenece'):
        mundo.driver._justificar(entrada, 8, 'Texto suficientemente largo')
    with pytest.raises(mundo.error):
        mundo.driver._justificar(mundo.conductor, 404, 'Texto suficientemente largo')
    evento.resuelta = True
    with pytest.raises(mundo.error, match='ya no admite'):
        mundo.driver._justificar(mundo.conductor, 8, 'Texto suficientemente largo')


def test_historial_pagina_y_cuenta_pendientes(mundo):
    for i in range(17):
        viaje = mundo.recorrido(i + 1, estado='completado', salida=AHORA - timedelta(hours=i))
        mundo.recorridos.registros.append(viaje)
    primero = mundo.recorridos.registros[0]
    incidencia(mundo, primero, 1)
    incidencia(mundo, primero, 2, tipo='novedad')
    incidencia(mundo, primero, 3, justificacion='ya explicada')
    pagina = mundo.driver._historial(mundo.conductor)
    assert len(pagina['items']) == 15
    assert pagina['more'] is True
    assert pagina['items'][0]['incidents'] == 3
    assert pagina['items'][0]['pending'] == 1
    resto = mundo.driver._historial(mundo.conductor, offset=15)
    assert len(resto['items']) == 2
    assert resto['more'] is False


def test_detalle_incluye_mapa_e_incidencias(mundo):
    viaje = mundo.recorrido(1, estado='completado', fecha_inicio_real=AHORA, fecha_fin_real=AHORA,
                            distancia_real_km=3.2)
    mundo.recorridos.registros.append(viaje)
    incidencia(mundo, viaje, 4)
    ficha = mundo.driver._detalle(mundo.conductor, 1)
    assert ficha['distance'] == 3.2
    assert ficha['approximate'] is True
    assert ficha['incidents'][0]['type'] == 'Retraso'
    assert ficha['incidents'][0]['can_justify']
    assert ficha['limits'] == {'min': 10, 'max': 500}
    assert ficha['track']


def test_semana_agrupa_por_dia_local_y_limita_el_rango(mundo):
    lunes = AHORA - timedelta(days=6)
    mundo.recorridos.registros += [
        mundo.recorrido(1, salida=lunes), mundo.recorrido(2, estado='cancelado'),
        # 03:00 UTC del lunes siguiente todavía es domingo en Ecuador.
        mundo.recorrido(3, salida=AHORA.replace(hour=3) + timedelta(days=1), fecha_fin_estimada=None),
        mundo.recorrido(4, salida=AHORA + timedelta(days=9))]
    semana = mundo.driver._semana(mundo.conductor, 0)
    assert semana['from'] == '2026-11-23'
    assert semana['to'] == '2026-11-29'
    assert [t['id'] for t in semana['days'][0]['trips']] == [1]
    domingo = semana['days'][6]['trips']
    assert domingo[0]['id'] == 3
    assert domingo[0]['start'] == '22:00'
    assert domingo[0]['end'] == '22:30'
    assert semana['total'] == 2
    assert mundo.driver._semana(mundo.conductor, -99)['offset'] == -4
    assert mundo.driver._semana(mundo.conductor, '99')['offset'] == 12


def test_conductores_disponibles_exige_administrador(mundo):
    grupo = Registro(id=9)
    usuarios = Tabla([Registro(id=1, name='Luis', share=True, groups_id=Filas([grupo])),
                      Registro(id=2, name='Admin', share=False, groups_id=Filas())])
    usuario = Registro(id=2, has_group=lambda g: True)
    env = Entorno({'res.users': usuarios}, user=usuario, referencias={'fleet_rutas.group_mobile_driver': grupo})
    nombres = modelo(mundo.m.FleetRecorridoConductor, env).conductores_disponibles()
    assert [u['name'] for u in nombres] == ['Admin', 'Luis (app)']
    usuario.has_group = lambda g: False
    sujeto = modelo(mundo.m.FleetRecorridoConductor, env)
    with pytest.raises(doble.AccessError):
        sujeto.conductores_disponibles()
