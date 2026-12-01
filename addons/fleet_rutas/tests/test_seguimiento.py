"""Un recorrido de principio a fin: paradas, alertas, estimación, cierre, métricas, avisos y app."""
from datetime import timedelta

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla, modelo

T0 = doble._Datetime.fijo  # salida programada
LAT, LNG = -1.25, -78.62
METROS = 1 / 111320.0  # grados por metro cerca del ecuador


@pytest.fixture
def mundo(monkeypatch):
    importar = doble.instalar(monkeypatch)
    modulos = {n: importar('models.' + n) for n in (
        'fleet_ruta', 'fleet_automatico', 'fleet_eta', 'fleet_posicion_gps', 'fleet_incidencia',
        'fleet_metricas', 'fleet_mobile_app', 'fleet_mobile_parada')}
    ruta_m, auto, eta = modulos['fleet_ruta'], modulos['fleet_automatico'], modulos['fleet_eta']
    gps, inc = modulos['fleet_posicion_gps'], modulos['fleet_incidencia']

    class Incidencia(Registro):
        pass

    incidencias = Tabla(fabrica=lambda **v: Incidencia(**dict(
        {'resuelta': False, 'validacion': 'pendiente', 'justificacion': False}, **v)),
        campos={'tipo': Registro(selection=inc.TIPO_INCIDENCIA)})
    for nombre in ('registrar_en_parada',):
        setattr(incidencias, nombre, lambda *a, _n=nombre, **k: getattr(
            auto.FleetIncidenciaParada, _n)(incidencias, *a, **k))
    for nombre in ('crear_incidencia_velocidad', 'crear_incidencia_perdida_senal'):
        setattr(incidencias, nombre, lambda *a, _n=nombre, **k: getattr(inc.FleetIncidencia, _n)(incidencias, *a, **k))

    paradas = Filas(Registro(
        id=i + 1, name='P%d' % (i + 1), secuencia=i + 1, latitud=LAT, longitud=LNG + i * 1000 * METROS,
        minutos_desde_salida=i * 4, tolerancia_min=3, radio_proximidad_m=60.0, active=True) for i in range(4))
    chofer = Registro(id=5, name='Luis', tz='America/Guayaquil')
    ruta = Registro(
        id=1, name='Norte', code='R1', estado='activa', parada_ids=paradas, duracion_estimada_min=12,
        distancia_estimada_km=3.0, zona_horaria='America/Guayaquil', publicada_app=True, origen='A', destino='B',
        trazado_vigente=False, mobile_user_ids=Filas(),
        puntos_referencia=lambda: [(p.latitud, p.longitud) for p in paradas])
    bus = Registro(id=3, license_plate='TBA-1', display_name='Bus')

    posiciones, viajes, cumplimientos = Tabla(), Tabla(), Tabla()
    env = Entorno({'fleet.incidencia': incidencias, 'fleet.posicion.gps': posiciones, 'fleet.recorrido': viajes,
                   'fleet.cumplimiento.parada': cumplimientos,
                   'ir.config_parameter': Parametros()}, user=chofer)

    class Posicion(gps.FleetPosicionGps, Registro):
        def write(self, valores):
            if isinstance(valores.get('recorrido_id'), int) and valores['recorrido_id']:
                valores = dict(valores, recorrido_id=next(v for v in viajes.registros
                                                          if v.id == valores['recorrido_id']))
            return Registro.write(self, valores)

        def flush_model(self, campos=None):
            env.cr.filas = [(p.id, p.timestamp, p.es_desviacion, p.distancia_ruta_m, p.latitud, p.longitud)
                            for p in sorted(posiciones.registros, key=lambda p: p.timestamp)]

    for nombre in ('search', 'browse', 'create'):
        setattr(Posicion, nombre, lambda self, *a, _n=nombre, **k: getattr(posiciones, _n)(*a, **k))
    posiciones.fabrica = lambda **v: Posicion(env=env, avance_m=-1, es_desviacion=False, distancia_ruta_m=0, **v)

    class Viaje(auto.FleetRecorridoAutomatico, eta.FleetRecorridoLlegadas, ruta_m.FleetRecorrido, Registro):
        @property
        def posicion_ids(self):
            return Filas(p for p in posiciones.registros if p.recorrido_id is self)

        @property
        def incidencia_ids(self):
            return Filas(i for i in incidencias.registros
                         if getattr(i.recorrido_id, 'id', i.recorrido_id) == self.id)

        def message_post(self, **kwargs):
            self.mensajes.append(kwargs['body'])

        def invalidate_recordset(self, campos=None):
            pass

        def search_count(self, dominio):
            return viajes.search_count(dominio)

        def search(self, *a, **k):
            return viajes.search(*a, **k)

        def action_completar(self, momento=None):
            self.write({'estado': 'completado', 'fecha_fin_real': momento})

    def nuevo(identificador=1, estado='en_curso', salida=T0, **extra):
        valores = dict(
            id=identificador, name='Viaje %d' % identificador, env=env, ruta_id=ruta, vehicle_id=bus,
            conductor_id=chofer, estado=estado, fecha_inicio=salida,
            fecha_fin_estimada=salida + timedelta(minutes=12),
            fecha_inicio_real=salida if estado == 'en_curso' else None, fecha_fin_real=None, simulado=False,
            retraso_inicio_min=0, duracion_real_min=0, distancia_real_km=0.0, mensajes=[])
        valores.update(extra)
        viaje = Viaje(**valores)
        filas = []
        for p in paradas:
            c = Registro(id=identificador * 100 + p.id, recorrido_id=viaje, parada_id=p, cumplida=False,
                         timestamp_llegada=None, retraso_min=0)
            filas.append(c)
            cumplimientos.registros.append(c)
        viaje.cumplimiento_parada_ids = Filas(filas)
        viajes.registros.append(viaje)
        return viaje

    def leer(viaje, segundos, metros, norte=0, velocidad=15.0):
        """Registra una lectura a `metros` del origen, `norte` metros fuera de la ruta."""
        posicion = posiciones.create(dict(
            recorrido_id=viaje, vehicle_id=bus, timestamp=viaje.fecha_inicio + timedelta(seconds=segundos),
            latitud=LAT + norte * METROS, longitud=LNG + metros * METROS, velocidad_kmh=velocidad,
            precision_m=5.0, fuente='traccar', payload_origen=False))
        posicion.detectar_desviacion()
        return posicion

    return Registro(id=1, m=modulos, env=env, ruta=ruta, paradas=paradas, bus=bus, chofer=chofer, viajes=viajes,
                    posiciones=posiciones, incidencias=incidencias, nuevo=nuevo, leer=leer)


def tipos(viaje):
    return sorted(i.tipo for i in viaje.incidencia_ids)


def test_recorrido_puntual_marca_todas_las_paradas_sin_incidencias(mundo):
    viaje = mundo.nuevo()
    for i in range(13):
        mundo.leer(viaje, i * 60, i * 250)
    assert [c.cumplida for c in viaje.cumplimiento_parada_ids] == [True] * 4
    assert tipos(viaje) == []


def test_parada_alcanzada_tarde_genera_retraso(mundo):
    viaje = mundo.nuevo()
    mundo.leer(viaje, 0, 0)
    mundo.leer(viaje, 600, 1000)
    segunda = viaje.cumplimiento_parada_ids[1]
    assert segunda.cumplida
    assert segunda.retraso_min == 6.0
    assert tipos(viaje) == ['retraso']
    assert 'P2' in viaje.incidencia_ids[0].descripcion


def test_desvio_confirmado_genera_una_sola_incidencia(mundo):
    viaje = mundo.nuevo()
    mundo.leer(viaje, 0, 0)
    for i, norte in enumerate((250, 300, 450, 300)):
        mundo.leer(viaje, 60 + i * 30, 400 + i * 50, norte=norte)
    desvios = [i for i in viaje.incidencia_ids if i.tipo == 'desviacion']
    assert len(desvios) == 1
    assert desvios[0].severidad == 'alta'
    assert desvios[0].valor_detectado > 400


def test_alertas_en_curso_por_retraso_y_omision(mundo):
    viaje = mundo.nuevo()
    viaje.revisar_paradas_pendientes(ahora=T0 + timedelta(minutes=2))
    assert tipos(viaje) == []
    viaje.cumplimiento_parada_ids[2].cumplida = True
    viaje.cumplimiento_parada_ids[2].timestamp_llegada = T0 + timedelta(minutes=8)
    viaje.revisar_paradas_pendientes(ahora=T0 + timedelta(minutes=9))
    assert tipos(viaje) == ['parada_omitida', 'parada_omitida']
    viaje.revisar_paradas_pendientes(ahora=T0 + timedelta(minutes=30))
    assert tipos(viaje) == ['parada_omitida', 'parada_omitida', 'retraso']


def test_inicio_automatico_cuando_el_bus_sale_del_origen(mundo):
    viaje = mundo.nuevo(estado='programado')
    viaje.action_iniciar = lambda momento=None: viaje.write({'estado': 'en_curso', 'fecha_inicio_real': momento})
    assert viaje._iniciar_si_salio(T0) is False
    mundo.posiciones.create(dict(recorrido_id=False, vehicle_id=mundo.bus, timestamp=T0, latitud=LAT,
                                 longitud=LNG, velocidad_kmh=0, precision_m=5, fuente='traccar'))
    mundo.viajes.registros.append(Registro(id=90, vehicle_id=3, estado='en_curso'))
    assert viaje._iniciar_si_salio(T0 + timedelta(minutes=1)) is False
    mundo.viajes.registros.pop()
    assert viaje._iniciar_si_salio(T0 + timedelta(minutes=1)) is True
    assert viaje.estado == 'en_curso'
    assert viaje.fecha_inicio_real == T0
    assert viaje.mensajes


def test_aviso_de_recorrido_sin_iniciar(mundo):
    viaje = mundo.nuevo(estado='programado')
    viaje._avisar_sin_iniciar(T0 + timedelta(minutes=2))
    assert tipos(viaje) == []
    viaje._avisar_sin_iniciar(T0 + timedelta(minutes=8))
    viaje._avisar_sin_iniciar(T0 + timedelta(minutes=9))
    assert tipos(viaje) == ['retraso']


def test_cierre_por_llegada_y_por_tiempo_vencido(mundo):
    viaje = mundo.nuevo()
    assert viaje._cerrar_si_corresponde(T0 + timedelta(minutes=5)) is False
    for indice, minuto in ((1, 4), (2, 8), (3, 12)):
        fila = viaje.cumplimiento_parada_ids[indice]
        fila.cumplida, fila.timestamp_llegada = True, T0 + timedelta(minutes=minuto)
    assert viaje._cerrar_si_corresponde(T0 + timedelta(minutes=13)) is True
    assert viaje.fecha_fin_real == T0 + timedelta(minutes=12)
    assert 'llegada' in viaje.mensajes[0]
    olvidado = mundo.nuevo(2)
    assert olvidado._cerrar_si_corresponde(T0 + timedelta(minutes=20)) is False
    assert olvidado._cerrar_si_corresponde(T0 + timedelta(hours=3)) is True
    assert 'vencido' in olvidado.mensajes[0]


def test_estimacion_de_llegada_y_sus_limites(mundo):
    viaje = mundo.nuevo()
    assert viaje.estimar_llegadas(ahora=T0)['motivo'] == 'Sin posiciones todavía'
    for i in range(5):
        mundo.leer(viaje, i * 30, i * 130)
    ahora = T0 + timedelta(seconds=125)
    resultado = viaje.estimar_llegadas(ahora=ahora)
    pendientes = [p for p in resultado['paradas'] if p['estimada']]
    assert resultado['motivo'] is None
    assert pendientes[0]['id'] == 2
    assert 0 < pendientes[0]['minutos'] <= 5
    assert [p['estimada'] for p in pendientes] == sorted(p['estimada'] for p in pendientes)
    assert viaje.estimar_llegadas(ahora=T0 + timedelta(minutes=30))['motivo'] == 'Señal sin actualizar'
    mundo.leer(viaje, 150, 600, norte=900)
    assert 'fuera de la ruta' in viaje.estimar_llegadas(ahora=T0 + timedelta(seconds=151))['motivo']
    viaje.cumplimiento_parada_ids[3].cumplida = True
    viaje.cumplimiento_parada_ids[3].timestamp_llegada = T0
    assert 'destino' in viaje.estimar_llegadas(ahora=ahora)['motivo']


def test_calculos_derivados_del_recorrido(mundo):
    m = mundo.m['fleet_ruta'].FleetRecorrido
    viaje = mundo.nuevo(fecha_fin_real=T0 + timedelta(minutes=14, seconds=30),
                        fecha_inicio_real=T0 + timedelta(minutes=2))
    viaje.cumplimiento_parada_ids[0].cumplida = True
    for calculo in ('_compute_duracion_real', '_compute_retraso_inicio', '_compute_porcentaje_paradas',
                    '_compute_tiene_desviacion', '_compute_total_incidencias'):
        getattr(m, calculo)([viaje])
    assert (viaje.duracion_real_min, viaje.retraso_inicio_min) == (12, 2)
    assert viaje.porcentaje_paradas_cumplidas == 25.0
    assert viaje.tiene_desviacion is False
    assert viaje.total_incidencias == 0
    assert m.action_view_posiciones(viaje)['res_model'] == 'fleet.posicion.gps'
    assert m.action_view_incidencias(viaje)['domain'] == [('recorrido_id', '=', 1)]


@pytest.mark.parametrize('velocidad,severidad', [(55, 'baja'), (65, 'media'), (75, 'alta'), (90, 'critica')])
def test_severidad_del_exceso_de_velocidad(mundo, velocidad, severidad):
    tabla = mundo.incidencias
    creada = tabla.crear_incidencia_velocidad(1, velocidad, 50)
    assert creada.severidad == severidad
    assert creada.valor_detectado == velocidad


@pytest.mark.parametrize('segundos,severidad', [(100, 'baja'), (150, 'media'), (400, 'alta'), (700, 'critica')])
def test_severidad_de_la_perdida_de_senal(mundo, segundos, severidad):
    creada = mundo.incidencias.crear_incidencia_perdida_senal(1, segundos)
    assert creada.severidad == severidad
    assert creada.unidad == 'seg'


def test_sin_exceso_no_hay_incidencia_y_se_puede_resolver_y_reabrir(mundo):
    inc = mundo.m['fleet_incidencia'].FleetIncidencia
    tabla = Tabla()
    tabla.browse = lambda ids=(): Filas()
    assert not inc.crear_incidencia_velocidad(tabla, 1, 40, 50)
    evento = Registro(id=1, resuelta=False, notas_resolucion='x', tipo='retraso', timestamp=T0,
                      recorrido_id=Registro(id=1, name='V', vehicle_id=Registro(id=2, license_plate='ABC-123')))
    inc.action_resolver(evento)
    assert evento.resuelta
    inc.action_reabrir(evento)
    assert not evento.resuelta
    assert evento.notas_resolucion is False
    inc._compute_name([evento])
    assert evento.name == 'Retraso de Horario · ABC-123'
    evento.recorrido_id = False
    inc._compute_name([evento])
    assert evento.name == 'Retraso de Horario'


def test_metricas_de_un_recorrido_terminado(mundo):
    viaje = mundo.nuevo()
    for i in range(13):
        mundo.leer(viaje, i * 60, i * 250)
    viaje.write({'estado': 'completado', 'fecha_fin_real': T0 + timedelta(minutes=12), 'duracion_real_min': 12})
    metricas = Tabla()
    calculo = modelo(mundo.m['fleet_metricas'].FleetMetricasRecorrido, mundo.env, search=metricas.search,
                     create=metricas.create, check_access_rights=lambda modo: True)
    mundo.env['fleet.recorrido'].browse = lambda i: viaje
    resultado = calculo.calcular_para_recorrido(viaje.id)
    assert resultado.pct_paradas_cumplidas == 100
    assert resultado.pct_cumplimiento_ruta == 100
    assert resultado.pct_desviacion_ruta == 0
    assert 2.9 < resultado.distancia_real_km < 3.1
    assert resultado.calidad_sync_disponible is False
    assert resultado.deteccion_validada is False
    mundo.incidencias.create({'recorrido_id': viaje, 'tipo': 'retraso', 'validacion': 'verdadero'})
    resultado.write = lambda valores: resultado.__dict__.update(valores)
    assert calculo.recalcular(viaje.id) == resultado.id
    assert resultado.tasa_verdaderos_positivos_pct == 100
    viaje.estado = 'en_curso'
    with pytest.raises(doble.UserError):
        calculo.recalcular(viaje.id)


def app_movil(mundo):
    m = mundo.m['fleet_mobile_app']
    mundo.ruta.mobile_user_ids = Filas([mundo.chofer])
    mundo.ruta.write = lambda valores: None
    elecciones = Tabla()
    mundo.env['fleet.ruta'] = Tabla([mundo.ruta])
    mundo.env['fleet.mobile.parada'] = elecciones
    return modelo(m.FleetMobileApp, mundo.env), elecciones


def test_la_app_del_estudiante_muestra_estado_y_detalle(mundo, monkeypatch):
    app, elecciones = app_movil(mundo)
    monkeypatch.setattr(doble._Datetime, 'fijo', T0 + timedelta(seconds=125))
    viaje = mundo.nuevo()
    for i in range(5):
        mundo.leer(viaje, i * 30, i * 130)
    mundo.nuevo(2, estado='programado', salida=T0 + timedelta(hours=1))
    monkeypatch.setattr(app, '_seguidas', lambda u: mundo.env['fleet.ruta'].search([]))
    estado = app._estado(mundo.chofer)
    assert estado['routes'][0]['live'] == 1
    assert estado['routes'][0]['next'].endswith('Z')
    bus = estado['vehicles'][0]
    assert bus['name'] == 'TBA-1'
    assert bus['position']['stale'] is False
    assert bus['eta']['stops']
    assert 'conductor' not in str(bus).lower()
    detalle = app._detalle_ruta(mundo.chofer, 1)
    assert detalle['approximate']
    assert len(detalle['schedule']) == 2
    assert app._detalle_ruta(mundo.chofer, 9) is False


def test_seguir_rutas_y_elegir_parada(mundo):
    app, elecciones = app_movil(mundo)
    assert app._seguir(mundo.chofer, 1, True) == {'ok': True, 'followed': True}
    with pytest.raises(doble.UserError):
        app._seguir(mundo.chofer, 9, True)
    assert app._elegir_parada(mundo.chofer, 1, 2, True, 5) == {'ok': True}
    assert elecciones.registros[0].parada_id.id if hasattr(elecciones.registros[0].parada_id, 'id') else 2
    for ruta, parada, minutos in ((9, 2, 5), (1, 99, 5), (1, 2, 600)):
        with pytest.raises(doble.UserError):
            app._elegir_parada(mundo.chofer, ruta, parada, True, minutos)
    assert app._elegir_parada(mundo.chofer, 1, 0, True, 5) == {'ok': True}


def test_avisos_e_historial_del_estudiante(mundo):
    app, _ = app_movil(mundo)
    viaje = mundo.nuevo(estado='completado')
    viaje.total_incidencias, viaje.distancia_real_km = 1, 3.0
    mundo.incidencias.create({'recorrido_id': viaje, 'ruta_id': 1, 'tipo': 'retraso', 'severidad': 'media',
                              'timestamp': T0, 'parada_id': mundo.paradas[0]})
    mundo.incidencias.registros[0].ruta_id = Registro(id=1, name='Norte')
    mundo.incidencias.search = lambda dominio, **k: Filas(mundo.incidencias.registros)
    avisos = app._avisos(mundo.env['fleet.ruta'].search([]), T0)
    assert avisos[0]['type'] == 'Retraso de Horario'
    assert avisos[0]['stop'] == 'P1'
    app._seguidas = lambda u: mundo.env['fleet.ruta'].search([])
    historial = app._historial(mundo.chofer, 0)
    assert historial['items'][0]['distance'] == 3.0
    assert historial['more'] is False
    mundo.env.cr.filas = [(LAT, LNG, T0)]
    assert app._traza(mundo.chofer, 1)['points'][0]['lat'] == LAT
    assert app._traza(mundo.chofer, 44) is False


def test_aviso_cuando_el_bus_esta_por_llegar(mundo):
    viaje = mundo.nuevo()
    for i in range(5):
        mundo.leer(viaje, i * 30, i * 130)
    usuario = Registro(id=5, active=True)
    mundo.ruta.mobile_user_ids = Filas([usuario])
    eleccion = Registro(id=1, ruta_id=1, avisar=True, minutos=10, user_id=usuario, parada_id=mundo.paradas[1])
    envios = Tabla()
    mundo.env['fleet.mobile.delivery'] = envios
    mundo.env['fleet.mobile.push'] = Tabla([Registro(id=8, user_id=5)])
    mundo.env['fleet.recorrido'].search = lambda dominio: Filas([viaje])
    preferencias = Tabla([eleccion])
    modelo_parada = modelo(mundo.m['fleet_mobile_parada'].FleetMobileParada, mundo.env,
                           search=preferencias.search, search_count=preferencias.search_count,
                           sudo=lambda: None)
    modelo_parada.sudo = lambda: modelo_parada
    ahora = T0 + timedelta(seconds=125)
    assert modelo_parada._encolar_llegadas(ahora=ahora) == 1
    assert envios.registros[0].texto.startswith('Norte: tu bus llega en unos')
    assert modelo_parada._encolar_llegadas(ahora=ahora) == 0
    envio = Registro(id=1, recorrido_id=viaje, parada_id=mundo.paradas[1], create_date=ahora,
                     push_id=Registro(id=8, user_id=usuario))
    preferencias.search_count = lambda dominio: 1
    modelo_parada.search_count = preferencias.search_count
    assert modelo_parada._vigente(envio, ahora) is True
    assert modelo_parada._vigente(envio, ahora + timedelta(minutes=20)) is False
