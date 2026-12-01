# -*- coding: utf-8 -*-
"""Conversión entre las horas UTC que guarda Odoo y la hora local de rutas y usuarios."""
from datetime import timezone
from zoneinfo import ZoneInfo, available_timezones

ZONA = 'America/Guayaquil'


def a_local(momento_utc, zona=None):
    """Fecha UTC sin zona (como la de la base) a la hora local, con su zona."""
    return momento_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zona or ZONA))


def a_utc(momento_local, zona=None):
    """Hora local sin zona a UTC sin zona, lista para guardar."""
    return momento_local.replace(tzinfo=ZoneInfo(zona or ZONA)).astimezone(timezone.utc).replace(tzinfo=None)


def zona_valida(nombre):
    return nombre in available_timezones()
