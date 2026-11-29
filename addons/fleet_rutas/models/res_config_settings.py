# -*- coding: utf-8 -*-
from odoo import models, fields, api

PALETA_TRAZABUS = {
    'primary': '#0057ff',
    'primary_hover': '#0046cc',
    'primary_soft': '#edf4ff',
    'background': '#fdfdfd',
    'card': '#ffffff',
    'text': '#385072',
    'sidebar': '#385072',
    'muted': '#6b6b6b',
}


class ResConfigSettings(models.TransientModel):
    """Configuración de personalización visual y colores de Transporte UTA."""
    _inherit = 'res.config.settings'

    traccar_webhook_url = fields.Char(
        string='URL pública del webhook',
        config_parameter='fleet_rutas.webhook_url',
        help='URL pública que Traccar llamará al recibir una posición nueva.',
    )
    traccar_webhook_secret = fields.Char(
        string='Secreto del webhook',
        config_parameter='fleet_rutas.webhook_secret',
        help='Secreto enviado por Traccar en X-Traccar-Secret.',
    )

    fleet_color_primary = fields.Char(
        string='Color de Acento / Primario',
        config_parameter='fleet_rutas.color_primary',
        default='#0057ff',
        help='Color de los botones primarios, enlaces activos y acento institucional (ej. #714b67 o #0f62fe).',
    )
    fleet_color_primary_hover = fields.Char(
        string='Color Primario Hover',
        config_parameter='fleet_rutas.color_primary_hover',
        default='#0046cc',
        help='Color cuando el cursor pasa sobre botones primarios.',
    )
    fleet_color_primary_soft = fields.Char(
        string='Color de Selección Suave',
        config_parameter='fleet_rutas.color_primary_soft',
        default='#edf4ff',
        help='Fondo para elementos seleccionados o rutas activas.',
    )
    fleet_color_background = fields.Char(
        string='Color de Fondo de Página',
        config_parameter='fleet_rutas.color_background',
        default='#fdfdfd',
        help='Color de fondo general del área de trabajo.',
    )
    fleet_color_card = fields.Char(
        string='Color de Paneles y Tarjetas',
        config_parameter='fleet_rutas.color_card',
        default='#ffffff',
        help='Color de fondo para tarjetas de métricas y tablas.',
    )
    fleet_color_text = fields.Char(
        string='Color de Texto Principal',
        config_parameter='fleet_rutas.color_text',
        default='#385072',
        help='Color principal de títulos, cifras y texto legible.',
    )

    fleet_color_sidebar = fields.Char(
        string='Color del Menú Lateral',
        config_parameter='fleet_rutas.color_sidebar',
        default='#385072',
        help='Fondo del menú lateral y color de la marca en la cabecera.',
    )
    fleet_color_muted = fields.Char(
        string='Color de Texto Secundario',
        config_parameter='fleet_rutas.color_muted',
        default='#6b6b6b',
        help='Etiquetas, textos de apoyo y detalles.',
    )

    @api.model
    def set_theme_colors(self, colors):
        """Permite guardar los colores de diseño desde el dashboard en ir.config_parameter."""
        ICP = self.env['ir.config_parameter'].sudo()
        for campo in PALETA_TRAZABUS:
            if colors.get(campo):
                ICP.set_param('fleet_rutas.color_%s' % campo, colors[campo])
        return True

    @api.model
    def get_theme_colors(self):
        """Retorna los colores configurados del sistema."""
        ICP = self.env['ir.config_parameter'].sudo()
        return {campo: ICP.get_param('fleet_rutas.color_%s' % campo, valor)
                for campo, valor in PALETA_TRAZABUS.items()}

    def action_apply_theme_trazabus(self):
        """Aplica la paleta de la marca Traza bus."""
        self.set_theme_colors(PALETA_TRAZABUS)
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_apply_theme_odoo(self):
        """Aplica la paleta oficial Morado Odoo."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('fleet_rutas.color_primary', '#714b67')
        ICP.set_param('fleet_rutas.color_primary_hover', '#5d3d54')
        ICP.set_param('fleet_rutas.color_primary_soft', '#f3ebf1')
        ICP.set_param('fleet_rutas.color_background', '#f4f4f4')
        ICP.set_param('fleet_rutas.color_card', '#ffffff')
        ICP.set_param('fleet_rutas.color_text', '#161616')
        ICP.set_param('fleet_rutas.color_sidebar', '#714b67')
        ICP.set_param('fleet_rutas.color_muted', '#6b6b6b')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_apply_theme_ibm(self):
        """Aplica la paleta Azul IBM Carbon."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('fleet_rutas.color_primary', '#0f62fe')
        ICP.set_param('fleet_rutas.color_primary_hover', '#0353e9')
        ICP.set_param('fleet_rutas.color_primary_soft', '#edf5ff')
        ICP.set_param('fleet_rutas.color_background', '#f4f4f4')
        ICP.set_param('fleet_rutas.color_card', '#ffffff')
        ICP.set_param('fleet_rutas.color_text', '#161616')
        ICP.set_param('fleet_rutas.color_sidebar', '#161616')
        ICP.set_param('fleet_rutas.color_muted', '#6b6b6b')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_apply_theme_transito(self):
        """Aplica la paleta Verde Tránsito."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('fleet_rutas.color_primary', '#0e6027')
        ICP.set_param('fleet_rutas.color_primary_hover', '#09411a')
        ICP.set_param('fleet_rutas.color_primary_soft', '#defbe6')
        ICP.set_param('fleet_rutas.color_background', '#f4f4f4')
        ICP.set_param('fleet_rutas.color_card', '#ffffff')
        ICP.set_param('fleet_rutas.color_text', '#161616')
        ICP.set_param('fleet_rutas.color_sidebar', '#09411a')
        ICP.set_param('fleet_rutas.color_muted', '#6b6b6b')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_apply_theme_marino(self):
        """Aplica la paleta Azul Marino."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('fleet_rutas.color_primary', '#1d4ed8')
        ICP.set_param('fleet_rutas.color_primary_hover', '#1e40af')
        ICP.set_param('fleet_rutas.color_primary_soft', '#e8eefc')
        ICP.set_param('fleet_rutas.color_background', '#f4f4f4')
        ICP.set_param('fleet_rutas.color_card', '#ffffff')
        ICP.set_param('fleet_rutas.color_text', '#161616')
        ICP.set_param('fleet_rutas.color_sidebar', '#1e3a8a')
        ICP.set_param('fleet_rutas.color_muted', '#6b6b6b')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_apply_theme_carbon(self):
        """Aplica la paleta Gris Carbón."""
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('fleet_rutas.color_primary', '#393939')
        ICP.set_param('fleet_rutas.color_primary_hover', '#262626')
        ICP.set_param('fleet_rutas.color_primary_soft', '#e8e8e8')
        ICP.set_param('fleet_rutas.color_background', '#f4f4f4')
        ICP.set_param('fleet_rutas.color_card', '#ffffff')
        ICP.set_param('fleet_rutas.color_text', '#161616')
        ICP.set_param('fleet_rutas.color_sidebar', '#262626')
        ICP.set_param('fleet_rutas.color_muted', '#6b6b6b')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

