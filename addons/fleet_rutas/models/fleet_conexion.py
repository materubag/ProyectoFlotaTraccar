# -*- coding: utf-8 -*-
"""Diagnóstico de la recepción de posiciones para la pantalla Conexión GPS."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .fleet_paso import diagnostico_reenvio


def _resumen_vias(posiciones, ahora):
    """Última llegada y volumen de la última hora por cada vía de entrada."""
    vias, ultimas = {}, {}
    for via in ('reenvio', 'consulta'):
        ultima = posiciones.search([('via', '=', via)], order='create_date desc, id desc', limit=1)
        ultimas[via] = ultima.create_date if ultima else None
        vias[via] = {
            'last': fields.Datetime.to_string(ultima.create_date) if ultima else False,
            'hour': posiciones.search_count([('via', '=', via), ('create_date', '>=', ahora - timedelta(hours=1))])}
    return vias, ultimas


def _atencion(vehiculo, gps):
    """Fila del vehículo que requiere revisión, o None si está en orden."""
    eliminado = vehiculo.traccar_device_status == 'removed'
    if gps['state'] == 'ok' and not eliminado:
        return None
    ultima = vehiculo.traccar_last_update
    return {
        'id': vehiculo.id, 'name': vehiculo.license_plate or vehiculo.display_name,
        'device': vehiculo.traccar_unique_id or '',
        'state': 'eliminado' if eliminado else gps['state'], 'interval': gps['interval'],
        'accuracy': gps['accuracy'],
        'last': fields.Datetime.to_string(ultima) if ultima else False}


class FleetTraccarConexion(models.Model):
    _inherit = 'fleet.traccar.sync'

    @api.model
    def estado_conexion(self):
        """Cuándo llegó la última posición por cada vía y qué vehículos requieren atención."""
        if not self.env.user.has_group('fleet_rutas.group_fleet_admin'):
            raise AccessError('Solo el administrador de Flota puede ver la conexión GPS.')
        ahora = fields.Datetime.now()
        vias, ultimas = _resumen_vias(self.env['fleet.posicion.gps'].sudo(), ahora)
        clave, tono, texto = diagnostico_reenvio(ultimas['reenvio'], ultimas['consulta'], ahora)
        vehiculos = self.env['fleet.vehicle'].sudo().search(
            [('traccar_device_id', '!=', False), ('traccar_tracking_enabled', '=', True)])
        conductor = self.env['fleet.mobile.driver']
        atencion = [fila for fila in (_atencion(v, conductor._gps(v, ahora)) for v in vehiculos) if fila]
        return {'status': clave, 'tone': tono, 'text': texto, 'paths': vias,
                'devices': len(vehiculos), 'attention': atencion}
