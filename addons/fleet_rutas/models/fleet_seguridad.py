# -*- coding: utf-8 -*-
"""Ajustes de acceso que se aplican una sola vez; después los gobierna el administrador."""
from odoo import api, models

LONGITUD_MINIMA = 8
SESION_INACTIVA_S = 3 * 24 * 60 * 60
MARCA = 'fleet_rutas.seguridad_configurada'


class FleetSeguridad(models.AbstractModel):
    _name = 'fleet.seguridad'
    _description = 'Ajustes de seguridad de la instalación'

    @api.model
    def _aplicar(self):
        parametros = self.env['ir.config_parameter'].sudo()
        if parametros.get_param(MARCA):
            return False
        # Las cuentas las crea el administrador: sin registro libre ni recuperación por correo.
        parametros.set_param('auth_signup.invitation_scope', 'b2b')
        parametros.set_param('auth_signup.reset_password', 'False')
        actual = int(parametros.get_param('auth_password_policy.minlength', 0) or 0)
        parametros.set_param('auth_password_policy.minlength', str(max(actual, LONGITUD_MINIMA)))
        if not parametros.get_param('sessions.max_inactivity_seconds'):
            parametros.set_param('sessions.max_inactivity_seconds', str(SESION_INACTIVA_S))
        parametros.set_param(MARCA, '1')
        return True
