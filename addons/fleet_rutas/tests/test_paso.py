# -*- coding: utf-8 -*-
"""Paso por paradas con posiciones espaciadas (sin Odoo)."""
import math
from datetime import datetime, timedelta

from fleet_paso import (avance_en_ruta, compatible_con_avance, factor_de_ritmo, paradas_cruzadas,
                        proyectar_intervalos, estado_gps, diagnostico_reenvio)

LAT0, LON0 = -1.34, -78.59
M = 6371000 * math.pi / 180
T0 = datetime(2026, 11, 28, 22, 0)


def geo(x, y=0):
    return LAT0 + y / M, LON0 + x / (M * math.cos(math.radians(LAT0)))


RECTA = [geo(0), geo(1500)]
# Ida y vuelta: el último tramo pasa a 30 m del primero.
LAZO = [geo(0), geo(600), geo(600, 400), geo(300, 400), geo(300, 30)]


def lectura(segundo, x, y=0, linea=RECTA, previo=None, hace=None):
    lat, lon = geo(x, y)
    return {'timestamp': T0 + timedelta(seconds=segundo), 'lat': lat, 'lon': lon,
            'avance': avance_en_ruta(linea, lat, lon, previo, hace)}


def parada(i, avance, separacion=0, radio=50):
    return {'id': i, 'avance': avance, 'separacion': separacion, 'radio': radio}


PARADAS = [parada(i, i * 300) for i in range(6)]


def ids(a, b, paradas=PARADAS):
    return [i for i, _ in paradas_cruzadas(a, b, paradas)]


def test_marca_las_paradas_entre_dos_lecturas_con_hora_interpolada():
    cruces = paradas_cruzadas(lectura(0, 100), lectura(60, 700), PARADAS)
    assert [i for i, _ in cruces] == [1, 2]
    assert abs((cruces[0][1] - T0).total_seconds() - 20) <= 1
    assert abs((cruces[1][1] - T0).total_seconds() - 50) <= 1


def test_no_rellena_un_hueco_mayor_que_la_perdida_de_senal():
    assert ids(lectura(0, 100), lectura(121, 700)) == []
    assert ids(lectura(0, 100), lectura(120, 700)) == [1, 2]


def test_no_rellena_si_una_lectura_esta_fuera_de_la_ruta():
    assert lectura(30, 700, 90)['avance'] is None
    assert ids(lectura(0, 100), lectura(30, 700, 90)) == []


def test_no_rellena_con_velocidad_imposible_ni_hacia_atras():
    assert ids(lectura(0, 100), lectura(5, 700)) == []
    assert ids(lectura(0, 700), lectura(60, 100)) == []


def test_ignora_una_parada_alejada_del_trazado():
    assert ids(lectura(0, 100), lectura(60, 700), [parada(1, 300, separacion=80)]) == []


def test_en_una_calle_recorrida_dos_veces_elige_el_primer_paso():
    avance = avance_en_ruta(LAZO, *geo(300, 15))
    assert abs(avance - 300) < 40
    assert not compatible_con_avance(avance, 1670, 50)
    assert compatible_con_avance(avance, 320, 50)


def test_no_salta_a_un_tramo_posterior_en_pocos_segundos():
    assert avance_en_ruta(LAZO, *geo(450, 400), previo=100, segundos=5) is None
    assert avance_en_ruta(LAZO, *geo(450, 400), previo=100, segundos=120) is not None


def test_sin_avance_conocido_no_descarta_la_lectura_en_el_radio():
    assert compatible_con_avance(None, 1670, 50)


def test_el_ritmo_observado_se_acota_y_tolera_ruido():
    assert factor_de_ritmo(5, 5.3) == 1.0
    assert factor_de_ritmo(4, 6) == 1.5
    assert factor_de_ritmo(1, 6) == 2.0
    assert factor_de_ritmo(20, 5) == 0.5
    assert factor_de_ritmo(None, 5) == 1.0


def test_el_ritmo_pesa_menos_en_las_paradas_lejanas():
    tramos = proyectar_intervalos([100, 100, 100], 1.5)
    assert tramos == sorted(tramos, reverse=True)
    assert abs(tramos[0] - 130) < 1e-6
    assert 100 < tramos[-1] < 115
    assert proyectar_intervalos([100, 100], 1.0) == [100, 100]


def muestras(cada, kmh=28, n=6):
    return [(T0 - timedelta(seconds=i * cada), kmh) for i in range(n)]


def test_estado_del_gps():
    assert estado_gps(muestras(1), T0, T0)['state'] == 'ok'
    lenta = estado_gps(muestras(50), T0, T0)
    assert (lenta['state'], lenta['interval']) == ('lenta', 50)
    assert estado_gps(muestras(60, kmh=0), T0, T0)['state'] == 'ok'
    assert estado_gps(muestras(1), T0, T0 + timedelta(seconds=121))['state'] == 'sin_senal'
    assert estado_gps([], None, T0) == {'state': 'sin_senal', 'age': None, 'interval': None}


def test_diagnostico_del_reenvio():
    hace = lambda minutos: T0 - timedelta(minutes=minutos)
    assert diagnostico_reenvio(hace(1), hace(1), T0)[0] == 'ok'
    assert diagnostico_reenvio(hace(60), hace(1), T0)[0] == 'sin_reenvio'
    assert diagnostico_reenvio(None, hace(1), T0)[0] == 'sin_reenvio'
    assert diagnostico_reenvio(hace(60), hace(60), T0)[0] == 'sin_datos'
    assert diagnostico_reenvio(None, None, T0)[0] == 'sin_datos'
