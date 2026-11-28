# -*- coding: utf-8 -*-
"""Reglas de asignación de recorridos (sin Odoo)."""
from datetime import datetime, timedelta

from fleet_asignacion_reglas import duracion_min, es_pasado, fin_ocupado, se_solapan

AHORA = datetime(2026, 11, 28, 12, 0)


def en(minutos):
    return AHORA + timedelta(minutes=minutos)


def test_duracion_usa_el_mayor_entre_ruta_y_paradas():
    assert duracion_min(30, [8.0, 8.75]) == 45
    assert duracion_min(60, [8.0, 8.5]) == 60


def test_duracion_cruza_la_medianoche_y_tiene_valor_por_defecto():
    assert duracion_min(0, [23.75, 0.25]) == 30
    assert duracion_min(0, []) == 30
    assert duracion_min(None, [8.0]) == 30


def test_solape_y_salidas_consecutivas():
    assert se_solapan(en(0), en(30), en(29), en(60))
    assert se_solapan(en(0), en(60), en(10), en(20))
    assert not se_solapan(en(0), en(30), en(30), en(60))


def test_un_recorrido_en_curso_ocupa_al_menos_hasta_ahora():
    assert fin_ocupado(en(-90), en(-60), True, AHORA) > AHORA
    assert fin_ocupado(en(-90), en(-60), False, AHORA) == en(-60)
    assert fin_ocupado(en(0), False, False, AHORA) == en(30)


def test_salida_pasada_con_margen():
    assert not es_pasado(en(-5), AHORA)
    assert es_pasado(en(-6), AHORA)
