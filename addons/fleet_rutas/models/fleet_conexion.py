# -*- coding: utf-8 -*-
"""Diagnóstico de la recepción de posiciones para la pantalla Conexión GPS."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .fleet_paso import diagnostico_reenvio


class FleetTraccarConexion(models.Model):
    _inherit = 'fleet.traccar.sync'

    @api.model
    def estado_conexion(self):
        """Cuándo llegó la última posición por cada vía y qué vehículos requieren atención."""
        if not self.env.user.has_group('fleet_rutas.group_fleet_admin'):
            raise AccessError('Solo el administrador de Flota puede ver la conexión GPS.')
        ahora = fields.Datetime.now()
        Posicion = self.env['fleet.posicion.gps'].sudo()
        vias, ultimas = {}, {}
        for via in ('reenvio', 'consulta'):
            ultima = Posicion.search([('via', '=', via)], order='create_date desc, id desc', limit=1)
            ultimas[via] = ultima.create_date if ultima else None
            vias[via] = {
                'last': fields.Datetime.to_string(ultima.create_date) if ultima else False,
                'hour': Posicion.search_count([('via', '=', via), ('create_date', '>=', ahora - timedelta(hours=1))])}
        clave, tono, texto = diagnostico_reenvio(ultimas['reenvio'], ultimas['consulta'], ahora)
        atencion = []
        vehiculos = self.env['fleet.vehicle'].sudo().search(
            [('traccar_device_id', '!=', False), ('traccar_tracking_enabled', '=', True)])
        for vehiculo in vehiculos:
            gps = self.env['fleet.mobile.driver']._gps(vehiculo, ahora)
            eliminado = vehiculo.traccar_device_status == 'removed'
            if gps['state'] == 'ok' and not eliminado:
                continue
            atencion.append({
                'id': vehiculo.id, 'name': vehiculo.license_plate or vehiculo.display_name,
                'device': vehiculo.traccar_unique_id or '',
                'state': 'eliminado' if eliminado else gps['state'], 'interval': gps['interval'],
                'accuracy': gps['accuracy'],
                'last': fields.Datetime.to_string(vehiculo.traccar_last_update)
                if vehiculo.traccar_last_update else False})
        return {'status': clave, 'tone': tono, 'text': texto, 'paths': vias,
                'devices': len(vehiculos), 'attention': atencion}
