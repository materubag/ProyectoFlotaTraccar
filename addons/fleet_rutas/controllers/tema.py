"""Colores configurados para las páginas propias (mapas, editor y trazado)."""
import re

from odoo.http import request


def con_tema(html):
    """Sustituye el color principal de la página por el elegido en Ajustes."""
    color = request.env['ir.config_parameter'].sudo().get_param('fleet_rutas.color_primary', '#0057ff')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color or ''):
        color = '#0057ff'
    return html.replace('#714b67', color)
