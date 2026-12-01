"""Ciclo de vida del recorrido: inicio, cierre, anulación, paradas con historial y posiciones."""
from datetime import timedelta
from unittest.mock import MagicMock

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Registro, Tabla, modelo
from test_seguimiento import T0, mundo, tipos  # noqa: F401  (mundo es la fixture del seguimiento)


@pytest.fixture
def ciclo(mundo):  # noqa: F811
    clase = mundo.m['fleet_ruta'].FleetRecorrido
    senal, metricas = MagicMock(), MagicMock()
    mundo.env['fleet.traccar.sync'] = Tabla(verificar_perdida_senal=senal)
    mundo.env['fleet.metricas.recorrido'] = Tabla(calcular_para_recorrido=metricas)
    return Registro(id=1, mundo=mundo, clase=clase, senal=senal, metricas=metricas)


def programado(ciclo, **extra):
    viaje = ciclo.mundo.nuevo(estado='programado', **extra)
    viaje._fields = {'estado': Registro(selection=[('en_curso', 'En curso'), ('completado', 'Completado')])}
    return viaje


def test_iniciar_bloquea_el_vehiculo_y_crea_el_control_de_paradas(ciclo):
    viaje = programado(ciclo)
    faltantes = viaje.cumplimiento_parada_ids
    viaje.cumplimiento_parada_ids = Filas()
    creados = ciclo.mundo.env['fleet.cumplimiento.parada']
    creados.registros.clear()
    ciclo.clase.action_iniciar(viaje, momento=T0)
    assert viaje.estado == 'en_curso'
    assert viaje.fecha_inicio_real == T0
    assert 'FOR UPDATE' in ciclo.mundo.env.cr.sentencias[-1][0]
    assert len(creados.registros) == len(faltantes) == 4
    viaje.cumplimiento_parada_ids = faltantes
    viaje._inicializar_cumplimiento_paradas()
    assert len(creados.registros) == 4


@pytest.mark.parametrize('cambio,mensaje', [
    (lambda c, v: v.write({'estado': 'completado'}), 'No se puede iniciar'),
    (lambda c, v: c.mundo.nuevo(2), 'ya tiene un recorrido en curso'),
    (lambda c, v: setattr(c.mundo.ruta, 'estado', 'suspendida'), 'debe estar activa')])
def test_inicios_rechazados(ciclo, cambio, mensaje):
    viaje = programado(ciclo)
    cambio(ciclo, viaje)
    with pytest.raises(doble.UserError, match=mensaje):
        ciclo.clase.action_iniciar(viaje)


def test_completar_calcula_distancia_velocidad_metricas_e_incidencias(ciclo):
    viaje = ciclo.mundo.nuevo()
    ciclo.mundo.leer(viaje, 0, 0)
    ciclo.mundo.leer(viaje, 600, 1000)
    ciclo.clase.action_completar(viaje, momento=T0 + timedelta(minutes=20))
    assert viaje.estado == 'con_incidencias'
    assert viaje.distancia_real_km == pytest.approx(1.0, 0.05)
    assert viaje.velocidad_promedio_real == pytest.approx(3.0, 0.1)
    assert {'parada_omitida', 'incompleto', 'retraso'} <= set(tipos(viaje))
    ciclo.senal.assert_called_once_with(viaje.id)
    ciclo.metricas.assert_called_once_with(viaje.id)
    with pytest.raises(doble.UserError):
        ciclo.clase.action_completar(viaje)


def test_completar_sin_problemas_queda_completado(ciclo):
    viaje = ciclo.mundo.nuevo()
    for i in range(13):
        ciclo.mundo.leer(viaje, i * 60, i * 250)
    ciclo.clase.action_completar(viaje, momento=T0 + timedelta(minutes=12))
    assert viaje.estado == 'completado'
    assert tipos(viaje) == []


def test_inicio_tardio_se_registra_como_retraso(ciclo):
    viaje = ciclo.mundo.nuevo(retraso_inicio_min=9)
    viaje._registrar_incidencias_cierre(T0 + timedelta(minutes=12))
    retraso = next(i for i in viaje.incidencia_ids if i.tipo == 'retraso')
    assert retraso.valor_detectado == 9
    assert retraso.unidad == 'min'


def test_anular_solo_antes_de_terminar(ciclo):
    viaje = programado(ciclo)
    ciclo.clase.action_cancelar(viaje)
    assert viaje.estado == 'cancelado'
    with pytest.raises(doble.UserError):
        ciclo.clase.action_cancelar(viaje)


def test_no_se_cambia_ruta_ni_vehiculo_de_un_viaje_iniciado(ciclo):
    viaje = ciclo.mundo.nuevo()
    with pytest.raises(doble.UserError, match='ya iniciado'):
        ciclo.clase.write(viaje, {'vehicle_id': 99})
    assert ciclo.clase.write(viaje, {'vehicle_id': viaje.vehicle_id.id}) is True


def test_acciones_de_la_ficha(ciclo):
    viaje = ciclo.mundo.nuevo()
    assert ciclo.clase.action_ver_mapa(viaje)['url'] == '/fleet_rutas/mapa/1'
    assert ciclo.clase.action_view_posiciones(viaje)['res_model'] == 'fleet.posicion.gps'
    assert ciclo.clase.action_view_incidencias(viaje)['domain'] == [('recorrido_id', '=', 1)]
    ciclo.mundo.env['fleet.traccar.sync'].sincronizar_historial = lambda i: {'nuevos': i}
    assert 'nuevos' in ciclo.clase.action_sincronizar_historial(viaje)['params']['message']


@pytest.mark.parametrize('fechas', [
    {'fecha_fin_estimada': T0}, {'fecha_fin_real': T0, 'fecha_inicio_real': None},
    {'fecha_inicio_real': T0, 'fecha_fin_real': T0 - timedelta(minutes=1)}])
def test_fechas_incoherentes(ciclo, fechas):
    base = dict(id=1, fecha_inicio=T0, fecha_fin_estimada=None, fecha_inicio_real=None, fecha_fin_real=None)
    base.update(fechas)
    entrada = [Registro(**base)]
    with pytest.raises(doble.ValidationError):
        ciclo.clase._check_fechas(entrada)


def test_nombre_y_calculos_sin_datos(ciclo):
    vacio = Registro(id=1, ruta_id=False, vehicle_id=False, fecha_inicio=False, fecha_inicio_real=False,
                     fecha_fin_real=False, cumplimiento_parada_ids=Filas(), posicion_ids=[],
                     incidencia_ids=[1, 2])
    c = ciclo.clase
    for calculo in (c._compute_name, c._compute_duracion_real, c._compute_retraso_inicio,
                    c._compute_porcentaje_paradas, c._compute_tiene_desviacion, c._compute_total_incidencias):
        calculo([vacio])
    assert vacio.name == 'Nuevo Recorrido'
    assert vacio.duracion_real_min == 0
    assert vacio.retraso_inicio_min == 0
    assert vacio.porcentaje_paradas_cumplidas == 0
    assert not vacio.tiene_desviacion
    assert vacio.total_incidencias == 2


@pytest.fixture
def parada(mundo):  # noqa: F811
    ruta_m = mundo.m['fleet_ruta']
    historial = []

    class Parada(ruta_m.FleetParada, Registro):
        def _con_historial(self):
            return Filas(historial)

    nueva = Parada(id=1, name='Parque', latitud=-1.25, ruta_id=Registro(id=3), secuencia=1)
    nueva.__dict__['_CAMPOS_HISTORICOS'] = ruta_m.FleetParada._CAMPOS_HISTORICOS
    return Registro(id=1, p=nueva, historial=historial)


def test_una_parada_con_recorridos_no_se_mueve_pero_si_se_renombra(parada):
    parada.historial.append(parada.p)
    for cambio in ({'latitud': -1.30}, {'ruta_id': 4}, {'secuencia': 2}):
        with pytest.raises(doble.UserError, match='ya tiene recorridos'):
            parada.p.write(cambio)
    assert parada.p.write({'name': 'Otro nombre'}) is True
    assert parada.p.write({'latitud': -1.25, 'ruta_id': 3}) is True


def test_registrar_posicion_evita_duplicados_y_recorridos_inexistentes(mundo):  # noqa: F811
    gps = mundo.m['fleet_posicion_gps']
    tabla = Tabla([Registro(id=5, traccar_position_id=77, vehicle_id=3, timestamp=T0, latitud=-1.0, longitud=-78.0)])
    env = Entorno({'fleet.recorrido': Tabla([Registro(id=1)])})
    detectar = MagicMock()
    posiciones = modelo(gps.FleetPosicionGps, env, search=tabla.search, browse=lambda *a: Filas(),
                        create=lambda v: Registro(id=9, detectar_desviacion=detectar, **v))
    assert posiciones.registrar_posicion(1, 3, T0, -1, -78, traccar_position_id=77).id == 5
    assert not posiciones.registrar_posicion(404, 3, T0, -1, -78)
    nueva = posiciones.registrar_posicion(1, 3, T0, -1, -78, velocidad_kmh=12, traccar_position_id=78)
    assert nueva.traccar_position_id == 78
    assert nueva.velocidad_kmh == 12
    detectar.assert_called_once()
    libre = posiciones.registrar_posicion(False, 3, T0, -1, -78)
    assert libre.recorrido_id is False
    assert detectar.call_count == 1


def test_misma_lectura_con_otro_identificador(mundo):  # noqa: F811
    gps = mundo.m['fleet_posicion_gps']
    escrita = Registro(id=5, vehicle_id=3, timestamp=T0, latitud=-1.0, longitud=-78.0, traccar_position_id=False)
    posiciones = modelo(gps.FleetPosicionGps, Entorno(), search=Tabla([escrita]).search, browse=lambda *a: Filas())
    assert posiciones.buscar_equivalente(3, T0.replace(microsecond=500), -1.0, -78.0, traccar_id=8) is escrita
    assert escrita.traccar_position_id == 8
    assert not posiciones.buscar_equivalente(3, T0, -1.1, -78.0)
    assert not posiciones.buscar_equivalente(3, T0 + timedelta(seconds=2), -1.0, -78.0)


@pytest.mark.parametrize('cambio', [
    {'latitud': 91}, {'longitud': float('nan')}, {'velocidad_kmh': -1}, {'velocidad_kmh': float('inf')},
    {'recorrido_id': Registro(id=1, vehicle_id=2)}])
def test_posiciones_invalidas(mundo, cambio):  # noqa: F811
    datos = dict(id=1, latitud=-1.0, longitud=-78.0, velocidad_kmh=10, recorrido_id=False, vehicle_id=1)
    gps = mundo.m['fleet_posicion_gps']
    gps.FleetPosicionGps._check_datos_gps([Registro(**datos)])
    entrada = [Registro(**dict(datos, **cambio))]
    with pytest.raises(doble.ValidationError):
        gps.FleetPosicionGps._check_datos_gps(entrada)


def test_un_fallo_en_un_recorrido_no_detiene_la_revision(mundo):  # noqa: F811
    auto = mundo.m['fleet_automatico']
    revisados = []

    def viaje(identificador, estado, falla):
        def hacer(*args, **kwargs):
            if falla:
                raise RuntimeError('fallo')
            revisados.append(identificador)
        return Registro(id=identificador, estado=estado, simulado=False, fecha_inicio=T0, _iniciar_si_salio=lambda a: False,
                        _avisar_sin_iniciar=hacer, revisar_paradas_pendientes=hacer,
                        _cerrar_si_corresponde=lambda a: True)

    mundo.env['fleet.traccar.sync'] = Tabla(verificar_perdida_senal=lambda *a, **k: None)
    tabla = Tabla([viaje(1, 'programado', True), viaje(2, 'programado', False),
                   viaje(3, 'en_curso', True), viaje(4, 'en_curso', False)])
    revisor = modelo(auto.FleetRecorridoAutomatico, mundo.env, search=tabla.search)
    assert revisor.revisar_recorridos(ahora=T0) is True
    assert revisados == [2, 4]


@pytest.mark.parametrize('simulado,fin,ultima,minutos,esperado', [
    (True, 23, 13, 83, 13),
    (True, 23, None, 83, 0),
    (True, 23, 13, 82, None),
    (True, 23, 69, 83, None),
    (True, None, 10, 60, 10),
    (False, 23, 13, 83, None),
])
def test_cierre_simulado_respeta_fin_previsto_y_ultima_lectura(
        mundo, simulado, fin, ultima, minutos, esperado):
    auto = mundo.m['fleet_automatico']
    completar = MagicMock()
    posiciones = [] if ultima is None else [
        Registro(id=1, recorrido_id=10, timestamp=T0 + timedelta(minutes=ultima))]
    mundo.env['fleet.posicion.gps'] = Tabla(posiciones)
    recorrido = modelo(
        auto.FleetRecorridoAutomatico, mundo.env, id=10, estado='en_curso', simulado=simulado,
        fecha_inicio_real=T0, fecha_fin_estimada=T0 + timedelta(minutes=fin) if fin else False,
        ensure_one=lambda: None, action_completar=completar, message_post=MagicMock())

    assert recorrido._cerrar_simulado_vencido(T0 + timedelta(minutes=minutos)) is (esperado is not None)
    if esperado is None:
        completar.assert_not_called()
        recorrido.message_post.assert_not_called()
    else:
        completar.assert_called_once_with(momento=T0 + timedelta(minutes=esperado))
        recorrido.message_post.assert_called_once()


def test_revision_solo_intenta_cerrar_simulados_en_curso(mundo):
    auto = mundo.m['fleet_automatico']
    simulado = Registro(id=1, estado='en_curso', simulado=True, _cerrar_simulado_vencido=MagicMock())
    programado = Registro(id=2, estado='programado', simulado=True, fecha_inicio=T0)
    tabla = Tabla([simulado, programado])
    revisor = modelo(auto.FleetRecorridoAutomatico, mundo.env, search=tabla.search)

    assert revisor.revisar_recorridos(ahora=T0) is True
    simulado._cerrar_simulado_vencido.assert_called_once_with(T0)


def test_la_evaluacion_de_estimaciones_compara_con_la_llegada_real(mundo):  # noqa: F811
    viaje = mundo.nuevo()
    for i in range(13):
        mundo.leer(viaje, i * 60, i * 250)
    errores = viaje.evaluar_estimaciones()
    assert errores
    assert all(error >= 0 and horario >= 0 and horizonte > 0 for error, horario, horizonte in errores)
    assert sum(e for e, _, _ in errores) / len(errores) < 90
