# -*- coding: utf-8 -*-
"""Programación validada de recorridos, usada por Asignaciones y por el monitoreo."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .fleet_asignacion_reglas import duracion_min, es_pasado, fin_ocupado, se_solapan


class FleetRecorridoAsignacion(models.Model):
    _inherit = 'fleet.recorrido'

    @api.model
    def guardar_asignacion(self, datos, recorrido_id=False):
        """
        Crea o modifica un recorrido programado y devuelve su id.

        datos: ruta_id, vehicle_id, fecha_inicio (UTC) y conductor_id opcional.
        Rechaza rutas o vehículos no utilizables, salidas pasadas y cruces de
        horario del vehículo o del conductor.
        """
        actual = self.browse(recorrido_id).exists() if recorrido_id else self.browse()
        if recorrido_id and not actual:
            raise UserError('La asignación ya no existe.')
        if actual and actual.estado != 'programado':
            raise UserError('Solo se puede modificar un recorrido programado.')

        ruta = self.env['fleet.ruta'].browse(int(datos.get('ruta_id') or 0)).exists()
        vehiculo = self.env['fleet.vehicle'].browse(int(datos.get('vehicle_id') or 0)).exists()
        conductor = self.env['res.users'].browse(int(datos.get('conductor_id') or 0)).exists()
        inicio = fields.Datetime.to_datetime(datos.get('fecha_inicio') or False)
        if not ruta or not vehiculo or not inicio:
            raise UserError('Indique la ruta, el vehículo y la fecha y hora de salida.')
        paradas = ruta.parada_ids.sorted('secuencia')
        if ruta.estado != 'activa' or len(paradas) < 2:
            raise UserError('La ruta debe estar activa y tener al menos dos paradas.')
        if not vehiculo.traccar_tracking_enabled:
            raise UserError('El vehículo no tiene seguimiento GPS activado.')
        ahora = fields.Datetime.now()
        if (not actual or actual.fecha_inicio != inicio) and es_pasado(inicio, ahora):
            raise UserError('La salida no puede estar en el pasado.')
        fin = inicio + timedelta(minutes=duracion_min(
            ruta.duracion_estimada_min, paradas.mapped('hora_prevista')))

        # Dos asignaciones simultáneas del mismo vehículo se revisan una tras otra.
        self.env.cr.execute('SELECT id FROM fleet_vehicle WHERE id = %s FOR UPDATE', [vehiculo.id])
        self._comprobar_cruce('vehicle_id', vehiculo, 'El vehículo', inicio, fin, actual, ahora)
        if conductor:
            self._comprobar_cruce('conductor_id', conductor, 'El conductor', inicio, fin, actual, ahora)

        valores = {'ruta_id': ruta.id, 'vehicle_id': vehiculo.id, 'conductor_id': conductor.id,
                   'fecha_inicio': inicio, 'fecha_fin_estimada': fin}
        if actual:
            actual.write(valores)
            return actual.id
        return self.create(valores).id

    @api.model
    def _comprobar_cruce(self, campo, registro, sujeto, inicio, fin, actual, ahora):
        otros = self.search([
            (campo, '=', registro.id), ('id', '!=', actual.id or 0),
            ('estado', 'in', ['programado', 'en_curso']),
            # Un recorrido ya cerrado en tiempo real no ocupa al vehículo.
            ('fecha_fin_real', '=', False),
            ('fecha_inicio', '<', fin),
        ])
        for otro in otros:
            hasta = fin_ocupado(otro.fecha_inicio, otro.fecha_fin_estimada,
                                otro.estado == 'en_curso', ahora)
            if se_solapan(inicio, fin, otro.fecha_inicio, hasta):
                salida = fields.Datetime.context_timestamp(self, otro.fecha_inicio)
                raise UserError('%s ya está asignado a "%s" con salida el %s.' % (
                    sujeto, otro.ruta_id.name, salida.strftime('%d/%m/%Y %H:%M')))
