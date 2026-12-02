# -*- coding: utf-8 -*-
"""Deja la interfaz en español (Ecuador) una sola vez; después se respeta lo que elija cada usuario."""
from odoo import api, models

IDIOMA = 'es_EC'
MARCA = 'fleet_rutas.idioma_configurado'


class FleetIdioma(models.Model):
    _inherit = 'res.lang'

    @api.model
    def _fleet_ajustar_terminos(self):
        """Nombres usados en Ecuador; se repite al actualizar porque Fleet trae los de España."""
        if self.sudo().with_context(active_test=False).search_count([('code', '=', IDIOMA), ('active', '=', True)]):
            campo = self.env['ir.model.fields'].sudo()._get('fleet.vehicle', 'license_plate')
            campo.with_context(lang=IDIOMA).field_description = 'Placa'

    @api.model
    def _fleet_activar_espanol(self):
        parametros = self.env['ir.config_parameter'].sudo()
        if parametros.get_param(MARCA):
            return
        self._activate_lang(IDIOMA)
        self.env['ir.module.module'].sudo().search(
            [('state', 'in', ('installed', 'to upgrade', 'to install'))])._update_translations([IDIOMA])
        self.env['res.users'].sudo().with_context(active_test=False).search([]).mapped('partner_id').write(
            {'lang': IDIOMA})
        # Las cuentas nuevas nacen también en español.
        self.env['ir.default'].sudo().set('res.partner', 'lang', IDIOMA)
        parametros.set_param(MARCA, IDIOMA)
