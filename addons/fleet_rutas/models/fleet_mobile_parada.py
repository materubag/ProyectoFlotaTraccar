# -*- coding: utf-8 -*-
"""Parada elegida por cada usuario y aviso cuando su bus está por llegar."""
from datetime import timedelta

from odoo import api, fields, models

from .fleet_tiempo import a_local

MINUTOS_AVISO = (3, 5, 10, 15)


def _toca_avisar(fila, minutos):
    """La parada sigue pendiente, la estimación es fiable y falta el tiempo elegido o menos."""
    if not fila or fila['estado'] != 'pendiente' or not fila['estimada']:
        return False
    return not fila['por_confirmar'] and fila['minutos'] <= minutos


class FleetMobileParada(models.Model):
    _name = 'fleet.mobile.parada'
    _description = 'Parada elegida en la aplicación'

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade', index=True)
    ruta_id = fields.Many2one('fleet.ruta', required=True, ondelete='cascade', index=True)
    parada_id = fields.Many2one('fleet.parada', required=True, ondelete='cascade')
    avisar = fields.Boolean(string='Avisar cuando esté por llegar', default=True)
    minutos = fields.Integer(string='Minutos de anticipación', default=5)
    _sql_constraints = [('usuario_ruta_unica', 'unique(user_id, ruta_id)', 'Ya hay una parada elegida en la ruta.')]

    def _elecciones_con_aviso(self, ruta):
        elegidas = self.sudo().search([('ruta_id', '=', ruta.id), ('avisar', '=', True)])
        usuarios = ruta.mobile_user_ids
        return elegidas.filtered(lambda e: e.user_id.active and e.user_id in usuarios)

    def _crear_entregas(self, recorrido, eleccion, fila):
        """Un aviso pendiente por cada dispositivo que todavía no lo tenga; devuelve cuántos."""
        ruta = recorrido.ruta_id
        entregas = self.env['fleet.mobile.delivery'].sudo()
        hora = a_local(fila['estimada'], ruta.zona_horaria).strftime('%H:%M')
        cuando = 'está llegando' if not fila['minutos'] else 'llega en unos %d min' % fila['minutos']
        texto = '%s: tu bus %s a %s (%s).' % (ruta.name, cuando, eleccion.parada_id.name, hora)
        creadas = 0
        for push in self.env['fleet.mobile.push'].sudo().search([('user_id', '=', eleccion.user_id.id)]):
            clave = [('push_id', '=', push.id), ('recorrido_id', '=', recorrido.id),
                     ('parada_id', '=', eleccion.parada_id.id)]
            if not entregas.search_count(clave):
                entregas.create({'push_id': push.id, 'recorrido_id': recorrido.id,
                                 'parada_id': eleccion.parada_id.id, 'texto': texto})
                creadas += 1
        return creadas

    @api.model
    def _encolar_llegadas(self, ahora=None):
        """Un aviso por dispositivo, recorrido y parada cuando faltan los minutos elegidos."""
        ahora = ahora or fields.Datetime.now()
        recorridos = self.env['fleet.recorrido'].sudo().search(
            [('estado', '=', 'en_curso'), ('simulado', '=', False), ('ruta_id.publicada_app', '=', True)])
        creadas = 0
        for recorrido in recorridos:
            elegidas = self._elecciones_con_aviso(recorrido.ruta_id)
            if not elegidas:
                continue
            resultado = recorrido.estimar_llegadas(ahora=ahora)
            filas = {f['id']: f for f in resultado['paradas']}
            for eleccion in elegidas:
                fila = filas.get(eleccion.parada_id.id)
                if _toca_avisar(fila, eleccion.minutos):
                    creadas += self._crear_entregas(recorrido, eleccion, fila)
        return creadas

    def _vigente(self, entrega, ahora):
        """El aviso se descarta si ya no sirve: viejo, parada visitada o preferencia cambiada."""
        recorrido, parada, usuario = entrega.recorrido_id, entrega.parada_id, entrega.push_id.user_id
        if recorrido.estado != 'en_curso' or ahora - entrega.create_date > timedelta(minutes=10):
            return False
        if recorrido.cumplimiento_parada_ids.filtered(lambda c: c.parada_id == parada and c.cumplida):
            return False
        return bool(recorrido.ruta_id.publicada_app and usuario in recorrido.ruta_id.mobile_user_ids
                    and self.sudo().search_count([('user_id', '=', usuario.id), ('parada_id', '=', parada.id),
                                                  ('avisar', '=', True)]))
