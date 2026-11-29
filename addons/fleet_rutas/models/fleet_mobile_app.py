# -*- coding: utf-8 -*-
"""
Datos y acciones de la aplicación móvil. Todos los métodos empiezan por guion bajo
para que no puedan invocarse por RPC: solo los llama el controlador, que ya ha
comprobado el rol, y cada método vuelve a limitar lo que ese usuario puede ver.
"""
from datetime import datetime, time, timedelta

import pytz

from odoo import fields, models
from odoo.exceptions import UserError

HISTORIAL_DIAS = 30
AVISOS_HORAS = 24


def iso(value):
    return value.isoformat() + 'Z' if value else None


class FleetMobileApp(models.AbstractModel):
    _name = 'fleet.mobile.app'
    _description = 'Aplicación móvil de transporte'

    # ── Alcance ──────────────────────────────────────────────────────────

    def _publicadas(self):
        return self.env['fleet.ruta'].sudo().search([('publicada_app', '=', True)], order='name')

    def _ruta_publicada(self, route_id):
        return self.env['fleet.ruta'].sudo().search(
            [('id', '=', int(route_id)), ('publicada_app', '=', True)], limit=1)

    def _seguidas(self, user):
        return self.env['fleet.ruta'].sudo().search(
            [('publicada_app', '=', True), ('mobile_user_ids', 'in', [user.id])], order='name')

    def _seguir(self, user, route_id, seguir):
        ruta = self._ruta_publicada(route_id)
        if not ruta:
            raise UserError('La ruta no está disponible.')
        ruta.write({'mobile_user_ids': [(4 if seguir else 3, user.id)]})
        if not seguir:
            self._elecciones(user).filtered(lambda e: e.ruta_id == ruta).unlink()
        return {'ok': True, 'followed': bool(seguir)}

    # ── Mi parada ────────────────────────────────────────────────────────

    def _elecciones(self, user):
        return self.env['fleet.mobile.parada'].sudo().search([('user_id', '=', user.id)])

    def _elegir_parada(self, user, route_id, stop_id, avisar, minutos):
        """Guarda (o quita, sin parada) la parada del usuario. Elegirla sigue la ruta."""
        from .fleet_mobile_parada import MINUTOS_AVISO
        ruta = self._ruta_publicada(route_id)
        if not ruta:
            raise UserError('La ruta no está disponible.')
        actual = self._elecciones(user).filtered(lambda e: e.ruta_id == ruta)
        if not stop_id:
            actual.unlink()
            return {'ok': True}
        parada = ruta.parada_ids.filtered(lambda p: p.id == int(stop_id) and p.active)
        if not parada:
            raise UserError('La parada no pertenece a la ruta.')
        if int(minutos) not in MINUTOS_AVISO:
            raise UserError('Anticipación no válida.')
        valores = {'parada_id': parada.id, 'avisar': bool(avisar), 'minutos': int(minutos)}
        if actual:
            actual.write(valores)
        else:
            self.env['fleet.mobile.parada'].sudo().create(dict(valores, user_id=user.id, ruta_id=ruta.id))
        ruta.write({'mobile_user_ids': [(4, user.id)]})
        return {'ok': True}

    # ── Vehículos en recorrido ───────────────────────────────────────────

    def _llegadas(self, recorrido, ahora):
        """Estimación para el pasajero: solo nombres, horas y estado de cada parada."""
        resultado = recorrido.estimar_llegadas(ahora=ahora)
        return {'reason': resultado['motivo'], 'signal_age': resultado.get('senal_s'), 'stops': [{
            'id': s['id'], 'name': s['nombre'], 'state': s['estado'],
            'scheduled': iso(s['programada']), 'arrived': iso(s['llegada']),
            'estimated': iso(s['estimada']), 'minutes': s['minutos'], 'delay': s['retraso_min'],
            'late': s['retraso_min'] is not None and s['retraso_min'] > s['tolerancia_min'],
            'unconfirmed': s['por_confirmar'],
        } for s in resultado['paradas']]}

    def _en_vivo(self, rutas, ahora):
        """Posición y estimación solo de recorridos en curso; nunca datos del conductor."""
        recorridos = self.env['fleet.recorrido'].sudo().search(
            [('ruta_id', 'in', rutas.ids), ('estado', '=', 'en_curso')],
            order='fecha_inicio desc', limit=100)
        Posicion = self.env['fleet.posicion.gps'].sudo()
        vehiculos = []
        for recorrido in recorridos:
            p = Posicion.search([('recorrido_id', '=', recorrido.id)], order='timestamp desc, id desc', limit=1)
            vehiculos.append({
                'id': recorrido.id, 'route_id': recorrido.ruta_id.id,
                'name': recorrido.vehicle_id.license_plate or 'Vehículo',
                'simulated': recorrido.simulado,
                'position': {'lat': p.latitud, 'lng': p.longitud, 'speed': p.velocidad_kmh,
                             'at': iso(p.timestamp),
                             'stale': (ahora - p.timestamp).total_seconds() > 120} if p else None,
                'eta': self._llegadas(recorrido, ahora)})
        return vehiculos

    # ── Pantallas ────────────────────────────────────────────────────────

    def _proximas_salidas(self, rutas, ahora):
        recorridos = self.env['fleet.recorrido'].sudo().search(
            [('ruta_id', 'in', rutas.ids), ('estado', '=', 'programado'),
             ('fecha_inicio', '>=', ahora - timedelta(minutes=5))], order='fecha_inicio')
        proximas = {}
        for recorrido in recorridos:
            proximas.setdefault(recorrido.ruta_id.id, iso(recorrido.fecha_inicio))
        return proximas

    def _estado(self, user):
        ahora = fields.Datetime.now()
        rutas = self._publicadas()
        seguidas = self._seguidas(user)
        proximas = self._proximas_salidas(rutas, ahora)
        elegidas = {e.ruta_id.id: e for e in self._elecciones(user)}
        en_curso = {}
        for r in self.env['fleet.recorrido'].sudo().search(
                [('ruta_id', 'in', rutas.ids), ('estado', '=', 'en_curso')]):
            en_curso[r.ruta_id.id] = en_curso.get(r.ruta_id.id, 0) + 1
        return {
            'user': user.name, 'user_id': user.id, 'server_time': iso(ahora), 'poll_seconds': 5,
            'routes': [{
                'id': r.id, 'name': r.name, 'code': r.code, 'origin': r.origen, 'destination': r.destino,
                'status': r.estado, 'duration': r.duracion_estimada_min,
                'followed': r in seguidas, 'live': en_curso.get(r.id, 0), 'next': proximas.get(r.id),
                'my_stop': elegidas[r.id].parada_id.id if r.id in elegidas else None,
                'notify': elegidas[r.id].avisar if r.id in elegidas else True,
                'notify_minutes': elegidas[r.id].minutos if r.id in elegidas else 5,
                'stops': [{'id': p.id, 'name': p.name, 'lat': p.latitud, 'lng': p.longitud,
                           'time': p.hora_prevista_str} for p in r.parada_ids.sorted('secuencia')],
            } for r in rutas],
            'vehicles': self._en_vivo(seguidas, ahora),
            'incidents': self._avisos(seguidas, ahora),
        }

    def _avisos(self, rutas, ahora):
        """Solo lo vigente: recorridos en curso o sucesos de las últimas 24 horas."""
        incidencias = self.env['fleet.incidencia'].sudo().search([
            ('ruta_id', 'in', rutas.ids), ('resuelta', '=', False), ('validacion', '!=', 'falso'),
            '|', ('recorrido_id.estado', '=', 'en_curso'),
            ('timestamp', '>=', ahora - timedelta(hours=AVISOS_HORAS))],
            order='timestamp desc, id desc', limit=50)
        tipos = dict(self.env['fleet.incidencia']._fields['tipo'].selection)
        return [{
            'id': i.id, 'route_id': i.ruta_id.id, 'route': i.ruta_id.name,
            'type': tipos.get(i.tipo, i.tipo), 'severity': i.severidad, 'at': iso(i.timestamp),
            'stop': i.parada_id.name or None, 'departure': iso(i.recorrido_id.fecha_inicio),
        } for i in incidencias]

    def _horarios_hoy(self, ruta, ahora):
        """Salidas del día local de la ruta, más las que sigan en curso."""
        zona = pytz.timezone(ruta.zona_horaria or 'America/Guayaquil')
        hoy = pytz.utc.localize(ahora).astimezone(zona).date()
        desde = zona.localize(datetime.combine(hoy, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        recorridos = self.env['fleet.recorrido'].sudo().search([
            ('ruta_id', '=', ruta.id), ('estado', '!=', 'cancelado'),
            '|', ('estado', '=', 'en_curso'),
            '&', ('fecha_inicio', '>=', desde), ('fecha_inicio', '<', desde + timedelta(days=1))],
            order='fecha_inicio', limit=60)
        return [{
            'id': r.id, 'start': iso(r.fecha_inicio), 'status': r.estado,
            'vehicle': r.vehicle_id.license_plate or 'Vehículo', 'simulated': r.simulado,
        } for r in recorridos]

    def _detalle_ruta(self, user, route_id):
        ruta = self._ruta_publicada(route_id)
        if not ruta:
            return False
        ahora = fields.Datetime.now()
        return {
            'id': ruta.id, 'path': ruta.puntos_referencia(), 'approximate': not ruta.trazado_vigente,
            'distance': ruta.distancia_estimada_km,
            'schedule': self._horarios_hoy(ruta, ahora), 'vehicles': self._en_vivo(ruta, ahora),
        }

    # ── Viajes anteriores ────────────────────────────────────────────────

    def _dominio_historial(self, user):
        return [('ruta_id', 'in', self._seguidas(user).ids),
                ('estado', 'in', ['en_curso', 'completado', 'con_incidencias']),
                ('fecha_inicio', '>=', fields.Datetime.now() - timedelta(days=HISTORIAL_DIAS))]

    def _historial(self, user, offset):
        recorridos = self.env['fleet.recorrido'].sudo().search(
            self._dominio_historial(user), order='fecha_inicio desc, id desc', limit=21, offset=offset)
        return {'more': len(recorridos) > 20, 'items': [{
            'id': r.id, 'route_id': r.ruta_id.id, 'route': r.ruta_id.name,
            'vehicle': r.vehicle_id.license_plate or 'Vehículo', 'status': r.estado,
            'date': iso(r.fecha_inicio),
            # La distancia se calcula al cerrar: en curso no hay un valor que mostrar.
            'distance': None if r.estado == 'en_curso' else r.distancia_real_km,
            'incidents': r.total_incidencias} for r in recorridos[:20]]}

    def _traza(self, user, trip_id):
        recorrido = self.env['fleet.recorrido'].sudo().search(
            self._dominio_historial(user) + [('id', '=', int(trip_id))], limit=1)
        if not recorrido:
            return False
        return {'route': recorrido.ruta_id.name, 'sampled': True, 'points': self._puntos(recorrido)}

    def _puntos(self, recorrido):
        # SQL sampling bounds the response while retaining the first and last fix.
        self.env.cr.execute('''SELECT latitud, longitud, timestamp FROM (
            SELECT latitud, longitud, timestamp, id,
                row_number() OVER (ORDER BY timestamp, id) AS n,
                count(*) OVER () AS total FROM fleet_posicion_gps WHERE recorrido_id = %s
            ) p WHERE n = 1 OR n = total OR mod(n, greatest(1, ceil(total / 1500.0)::int)) = 0
            ORDER BY timestamp, id''', (recorrido.id,))
        return [{'lat': lat, 'lng': lng, 'at': iso(at)} for lat, lng, at in self.env.cr.fetchall()]
