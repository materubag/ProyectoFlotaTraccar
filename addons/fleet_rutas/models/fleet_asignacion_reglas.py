# -*- coding: utf-8 -*-
"""Reglas de asignación de recorridos, sin dependencias de Odoo para poder probarlas."""
from datetime import timedelta

# Margen para guardar una salida "ahora" sin que cuente como pasada.
MARGEN_PASADO_MIN = 5
# Duración supuesta si la ruta no indica ninguna.
DURACION_POR_DEFECTO_MIN = 30


def duracion_min(duracion_estimada, horas_paradas):
    """
    Minutos que ocupa un recorrido: lo mayor entre la duración de la ruta y el
    tiempo entre la primera y la última parada (horas decimales, en orden).
    """
    segun_paradas = 0
    if len(horas_paradas) > 1:
        segun_paradas = (round(horas_paradas[-1] * 60) - round(horas_paradas[0] * 60)) % 1440
    return max(int(duracion_estimada or 0), segun_paradas) or DURACION_POR_DEFECTO_MIN


def se_solapan(inicio_a, fin_a, inicio_b, fin_b):
    """Dos intervalos que solo se tocan en un extremo no se solapan."""
    return inicio_a < fin_b and inicio_b < fin_a


def fin_ocupado(inicio, fin_estimado, en_curso, ahora):
    """Hasta cuándo ocupa un recorrido al vehículo. En curso, al menos hasta ahora."""
    fin = fin_estimado or inicio + timedelta(minutes=DURACION_POR_DEFECTO_MIN)
    if en_curso:
        fin = max(fin, ahora + timedelta(minutes=1))
    return fin


def es_pasado(inicio, ahora):
    return inicio < ahora - timedelta(minutes=MARGEN_PASADO_MIN)


# Límites de un horario repetido.
HORARIO_MAX_DIAS = 200
HORARIO_MAX_SALIDAS = 12
HORARIO_MAX_RECORRIDOS = 300


def fechas_horario(desde, hasta, dias, excluidas=()):
    """Fechas de servicio entre dos días inclusive. `dias`: 0 es lunes."""
    total = (hasta - desde).days + 1
    fechas = (desde + timedelta(days=i) for i in range(max(total, 0)))
    return [f for f in fechas if f.weekday() in dias and f not in excluidas]
