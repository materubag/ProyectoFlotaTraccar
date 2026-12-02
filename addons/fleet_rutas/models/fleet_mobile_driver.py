# -*- coding: utf-8 -*-
"""
Turno del conductor en la aplicación. Métodos privados: solo los llama el
controlador tras comprobar el rol, y cada uno exige que el recorrido sea suyo.
"""
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .fleet_algoritmos import progresos_paradas, proyectar_en_polilinea
from .fleet_asignacion_reglas import duracion_min
from .fleet_eta import FUERA_DE_RUTA_M, MARGEN_PASADA_M, SENAL_VIGENTE_S
from .fleet_mobile_app import HISTORIAL_DIAS, iso
from .fleet_paso import estado_gps
from .fleet_tiempo import a_local, a_utc

RECORRIDO = 'fleet.recorrido'
POSICION = 'fleet.posicion.gps'
RECIENTES = 'timestamp desc, id desc'
SIN_PLACA = 'Vehículo'

# Se puede iniciar desde poco antes de la salida y hasta un tiempo después.
INICIO_ANTES_MIN = 30
INICIO_DESPUES_MIN = 120
REPETIR_NOVEDAD_MIN = 5
JUSTIFICACION_MIN, JUSTIFICACION_MAX = 10, 500
HISTORIAL_PAGINA = 15
SEMANAS_ATRAS, SEMANAS_ADELANTE = -4, 12
NOVEDADES = {
    'trafico': ('Tráfico intenso', 'media'),
    'averia': ('Avería del vehículo', 'alta'),
    'desvio': ('Desvío obligado', 'media'),
    'otro': ('Otra novedad', 'baja'),
}


class FleetRecorridoConductor(models.Model):
    _inherit = 'fleet.recorrido'

    @api.model
    def conductores_disponibles(self):
        """Usuarios asignables como conductor: personal interno y conductores de la app."""
        if not self.env.user.has_group('fleet_rutas.group_fleet_admin'):
            raise AccessError('Solo el administrador de Flota puede asignar conductores.')
        grupo = self.env.ref('fleet_rutas.group_mobile_driver')
        usuarios = self.env['res.users'].sudo().search(
            ['|', ('share', '=', False), ('groups_id', 'in', grupo.ids)], order='name')
        return [{'id': u.id, 'name': u.name + (' (app)' if grupo in u.groups_id else '')} for u in usuarios]


class FleetMobileDriver(models.AbstractModel):
    _name = 'fleet.mobile.driver'
    _description = 'Turno del conductor en la aplicación'

    def _propio(self, user, trip_id):
        recorrido = self.env[RECORRIDO].sudo().search(
            [('id', '=', int(trip_id)), ('conductor_id', '=', user.id)], limit=1)
        if not recorrido:
            raise UserError('El recorrido no está asignado a tu usuario.')
        return recorrido

    def _gps(self, vehiculo, ahora):
        posiciones = self.env[POSICION].sudo().search(
            [('vehicle_id', '=', vehiculo.id), ('timestamp', '>=', ahora - timedelta(minutes=10)),
             ('timestamp', '<=', ahora + timedelta(minutes=1))], order=RECIENTES, limit=20)
        ultima = posiciones[:1] or self.env[POSICION].sudo().search(
            [('vehicle_id', '=', vehiculo.id)], order=RECIENTES, limit=1)
        resultado = estado_gps([(p.timestamp, p.velocidad_kmh) for p in posiciones],
                               ultima.timestamp if ultima else None, ahora)
        resultado['accuracy'] = round(ultima.precision_m) if ultima and ultima.precision_m else None
        return resultado

    def _paradas_en_curso(self, recorrido, registradas, ahora):
        """Paradas con su estimación, la siguiente pendiente y el motivo si no se puede estimar."""
        paradas, siguiente = [], None
        estimacion = recorrido.estimar_llegadas(ahora=ahora)
        lugares = {p.id: p for p in registradas}
        for f in estimacion['paradas']:
            parada = lugares[f['id']]
            paradas.append(self._parada(parada, f['estado'], f['programada'], f['llegada']))
            if siguiente is None and f['estado'] == 'pendiente':
                siguiente = self._siguiente(recorrido, parada, f, ahora)
        return paradas, siguiente, estimacion['motivo']

    def _siguiente(self, recorrido, parada, fila, ahora):
        atraso = fila['retraso_min']
        if atraso is None:
            atraso = round((ahora - fila['programada']).total_seconds() / 60, 1)
        return {'id': parada.id, 'name': fila['nombre'], 'scheduled': iso(fila['programada']),
                'estimated': iso(fila['estimada']), 'minutes': fila['minutos'], 'delay': atraso,
                'tolerance': fila['tolerancia_min'], 'metres': self._distancia(recorrido, parada, ahora)}

    def _paradas_registradas(self, recorrido, registradas):
        hechas = {c.parada_id.id: c for c in recorrido.cumplimiento_parada_ids if c.cumplida}
        terminado = recorrido.estado != 'programado'
        paradas = []
        for p in registradas:
            hecha = hechas.get(p.id)
            estado = 'visitada'
            if not hecha:
                estado = 'omitida' if terminado else 'pendiente'
            paradas.append(self._parada(p, estado, recorrido.hora_programada(p),
                                        hecha.timestamp_llegada if hecha else None))
        return paradas

    def _datos(self, recorrido, ahora):
        siguiente, motivo = None, None
        registradas = recorrido.paradas_del_recorrido()
        if recorrido.estado == 'en_curso':
            paradas, siguiente, motivo = self._paradas_en_curso(recorrido, registradas, ahora)
        else:
            paradas = self._paradas_registradas(recorrido, registradas)
        return {
            'id': recorrido.id, 'route': recorrido.ruta_id.name, 'status': recorrido.estado,
            'start': iso(recorrido.fecha_inicio),
            'vehicle': recorrido.vehicle_id.license_plate or SIN_PLACA,
            'can_start': recorrido.estado == 'programado' and self._en_hora(recorrido, ahora),
            'gps': self._gps(recorrido.vehicle_id, ahora), 'stops': paradas, 'next': siguiente,
            'reason': motivo, 'position': self._posicion(recorrido, ahora),
        }

    def _en_hora(self, recorrido, ahora):
        return (recorrido.fecha_inicio - timedelta(minutes=INICIO_ANTES_MIN) <= ahora
                <= recorrido.fecha_inicio + timedelta(minutes=INICIO_DESPUES_MIN))

    def _parada(self, parada, estado, programada, llegada):
        return {'id': parada.id, 'name': parada.name, 'lat': parada.latitud, 'lng': parada.longitud,
                'state': estado, 'scheduled': iso(programada), 'arrived': iso(llegada)}

    def _posicion(self, recorrido, ahora):
        """Última posición útil para el mapa; un recorrido terminado no muestra el bus."""
        if recorrido.estado == 'en_curso':
            dominio = [('recorrido_id', '=', recorrido.id)]
        elif recorrido.estado == 'programado':
            dominio = [('vehicle_id', '=', recorrido.vehicle_id.id),
                       ('timestamp', '>=', ahora - timedelta(minutes=10))]
        else:
            return None
        p = self.env[POSICION].sudo().search(
            dominio + [('timestamp', '<=', ahora + timedelta(minutes=1))],
            order=RECIENTES, limit=1)
        if not p:
            return None
        return {'lat': p.latitud, 'lng': p.longitud, 'at': iso(p.timestamp),
                'speed': round(p.velocidad_kmh),
                'stale': (ahora - p.timestamp).total_seconds() > SENAL_VIGENTE_S}

    def _distancia(self, recorrido, parada, ahora):
        """Metros por la ruta hasta la parada; sin señal vigente o fuera de ruta, ninguno."""
        p = self.env[POSICION].sudo().search(
            [('recorrido_id', '=', recorrido.id), ('timestamp', '<=', ahora),
             ('timestamp', '>=', ahora - timedelta(seconds=SENAL_VIGENTE_S))],
            order=RECIENTES, limit=1)
        linea = recorrido.ruta_id.puntos_referencia()
        if not p or len(linea) < 2:
            return None
        paradas = recorrido.paradas_del_recorrido()
        avance = progresos_paradas([(s.latitud, s.longitud) for s in paradas], linea)
        indice = paradas.ids.index(parada.id)
        desde = max(0.0, avance[indice - 1] - MARGEN_PASADA_M) if indice else 0.0
        lugar, separacion = proyectar_en_polilinea(p.latitud, p.longitud, linea, desde)
        if lugar is None or separacion > FUERA_DE_RUTA_M:
            return None
        return round(max(avance[indice] - lugar, 0))

    def _fin_previsto(self, recorrido):
        paradas = recorrido.paradas_del_recorrido()
        return recorrido.fecha_fin_estimada or recorrido.fecha_inicio + timedelta(minutes=duracion_min(
            recorrido.ruta_id.duracion_estimada_min, paradas.mapped('minutos_desde_salida')))

    # ── Horario semanal ──────────────────────────────────────────────────

    def _semana(self, user, desplazamiento=0, ahora=None):
        """Recorridos asignados de lunes a domingo, en la hora local del conductor."""
        ahora = ahora or fields.Datetime.now()
        local = lambda m: a_local(m, user.tz)
        hoy = local(ahora).date()
        desplazamiento = max(SEMANAS_ATRAS, min(int(desplazamiento), SEMANAS_ADELANTE))
        lunes = hoy - timedelta(days=hoy.weekday()) + timedelta(weeks=desplazamiento)
        desde, hasta = (a_utc(datetime.combine(d, time.min), user.tz)
                        for d in (lunes, lunes + timedelta(days=7)))
        recorridos = self.env[RECORRIDO].sudo().search([
            ('conductor_id', '=', user.id), ('estado', '!=', 'cancelado'),
            ('fecha_inicio', '>=', desde), ('fecha_inicio', '<', hasta)], order='fecha_inicio, id')
        dias = [{'date': str(lunes + timedelta(days=i)), 'trips': []} for i in range(7)]
        for r in recorridos:
            inicio = local(r.fecha_inicio)
            paradas = r.paradas_del_recorrido()
            dias[(inicio.date() - lunes).days]['trips'].append({
                'id': r.id, 'start': inicio.strftime('%H:%M'), 'end': local(self._fin_previsto(r)).strftime('%H:%M'),
                'route': r.ruta_id.name, 'status': r.estado,
                'vehicle': r.vehicle_id.license_plate or SIN_PLACA,
                'origin': paradas[:1].name or '', 'destination': paradas[-1:].name or ''})
        return {'offset': desplazamiento, 'from': str(lunes), 'to': str(lunes + timedelta(days=6)),
                'today': str(hoy), 'driver': user.name, 'days': dias, 'total': len(recorridos),
                'min': SEMANAS_ATRAS, 'max': SEMANAS_ADELANTE}

    # ── Historial y justificaciones ──────────────────────────────────────

    def _justificable(self, incidencia):
        """La novedad ya es un relato del conductor; lo resuelto o descartado está cerrado."""
        limite = fields.Datetime.now() - timedelta(days=HISTORIAL_DIAS)
        return bool(incidencia.tipo != 'novedad' and not incidencia.resuelta
                    and incidencia.validacion != 'falso'
                    and incidencia.recorrido_id.fecha_inicio >= limite)

    def _incidencia(self, i):
        tipos = dict(i._fields['tipo'].selection)
        return {
            'id': i.id, 'type': tipos.get(i.tipo, i.tipo), 'severity': i.severidad,
            'at': iso(i.timestamp), 'stop': i.parada_id.name or None,
            'description': i.descripcion or '', 'own': i.tipo == 'novedad',
            'lat': i.latitud or None, 'lng': i.longitud or None,
            'resolved': i.resuelta, 'discarded': i.validacion == 'falso',
            'justification': i.justificacion or '', 'justified_at': iso(i.justificacion_fecha),
            'can_justify': self._justificable(i),
        }

    def _historial(self, user, offset=0):
        """Recorridos propios iniciados en el último mes."""
        recorridos = self.env[RECORRIDO].sudo().search([
            ('conductor_id', '=', user.id),
            ('estado', 'in', ['en_curso', 'completado', 'con_incidencias']),
            ('fecha_inicio', '>=', fields.Datetime.now() - timedelta(days=HISTORIAL_DIAS))],
            order='fecha_inicio desc, id desc', limit=HISTORIAL_PAGINA + 1, offset=offset)
        filas = []
        for r in recorridos[:HISTORIAL_PAGINA]:
            paradas = r.cumplimiento_parada_ids
            pendientes = r.incidencia_ids.filtered(
                lambda i: not i.justificacion and self._justificable(i))
            filas.append({
                'id': r.id, 'route': r.ruta_id.name, 'status': r.estado, 'date': iso(r.fecha_inicio),
                'vehicle': r.vehicle_id.license_plate or SIN_PLACA,
                'stops_done': len(paradas.filtered('cumplida')), 'stops_total': len(paradas),
                'incidents': len(r.incidencia_ids), 'pending': len(pendientes)})
        return {'items': filas, 'more': len(recorridos) > HISTORIAL_PAGINA}

    def _detalle(self, user, trip_id, ahora=None):
        """Un recorrido propio con su mapa, el trazado GPS y sus incidencias."""
        ahora = ahora or fields.Datetime.now()
        r = self._propio(user, trip_id)
        datos = self._datos(r, ahora)
        datos.update({
            'path': r.ruta_id.puntos_referencia(), 'approximate': not r.ruta_id.trazado_vigente,
            'track': self.env['fleet.mobile.app'].sudo()._puntos(r),
            'started': iso(r.fecha_inicio_real), 'finished': iso(r.fecha_fin_real),
            # La distancia se calcula al cerrar: antes no hay un valor que mostrar.
            'distance': r.distancia_real_km if r.fecha_fin_real else None,
            'incidents': [self._incidencia(i) for i in r.incidencia_ids.sorted('timestamp')],
            'limits': {'min': JUSTIFICACION_MIN, 'max': JUSTIFICACION_MAX},
        })
        return datos

    def _justificar(self, user, incidencia_id, texto):
        incidencia = self.env['fleet.incidencia'].sudo().browse(int(incidencia_id)).exists()
        if not incidencia or incidencia.recorrido_id.conductor_id.id != user.id:
            raise UserError('La incidencia no pertenece a tus recorridos.')
        if not self._justificable(incidencia):
            raise UserError('Esta incidencia ya no admite justificación.')
        texto = ' '.join((texto or '').split())
        if not JUSTIFICACION_MIN <= len(texto) <= JUSTIFICACION_MAX:
            raise UserError('Escribe entre %d y %d caracteres.' % (JUSTIFICACION_MIN, JUSTIFICACION_MAX))
        incidencia.write({'justificacion': texto, 'justificacion_fecha': fields.Datetime.now(),
                          'justificacion_user_id': user.id})
        return {'ok': True, 'message': 'Justificación enviada.'}

    def _turno(self, user, ahora=None):
        """Recorridos propios: los en curso y los del día local."""
        ahora = ahora or fields.Datetime.now()
        hoy = a_local(ahora, user.tz).date()
        desde = a_utc(datetime.combine(hoy, time.min), user.tz)
        recorridos = self.env[RECORRIDO].sudo().search([
            ('conductor_id', '=', user.id), ('estado', '!=', 'cancelado'),
            '|', ('estado', '=', 'en_curso'),
            '&', ('fecha_inicio', '>=', desde), ('fecha_inicio', '<', desde + timedelta(days=1))],
            order='fecha_inicio', limit=20)
        return {'server_time': iso(ahora), 'trips': [self._datos(r, ahora) for r in recorridos],
                'categories': [{'id': k, 'name': v[0]} for k, v in NOVEDADES.items()]}

    def _iniciar(self, user, trip_id, forzar=False, ahora=None):
        ahora = ahora or fields.Datetime.now()
        recorrido = self._propio(user, trip_id)
        if recorrido.estado != 'programado':
            raise UserError('Este recorrido ya fue iniciado o terminado.')
        if not self._en_hora(recorrido, ahora):
            raise UserError('Puedes iniciar desde %d minutos antes de la salida y hasta %d minutos después.'
                            % (INICIO_ANTES_MIN, INICIO_DESPUES_MIN))
        gps = self._gps(recorrido.vehicle_id, ahora)
        if gps['state'] != 'ok' and not forzar:
            return {'ok': False, 'needs_confirm': True,
                    'message': 'El GPS no está enviando bien. Revisa Traccar Client antes de salir.'}
        recorrido.action_iniciar(momento=ahora)
        return {'ok': True, 'message': 'Recorrido iniciado.'}

    def _finalizar(self, user, trip_id):
        recorrido = self._propio(user, trip_id)
        if recorrido.estado != 'en_curso':
            raise UserError('El recorrido no está en curso.')
        recorrido.action_completar()
        return {'ok': True, 'message': 'Recorrido finalizado.'}

    def _reportar(self, user, trip_id, categoria, nota, ahora=None):
        ahora = ahora or fields.Datetime.now()
        recorrido = self._propio(user, trip_id)
        if recorrido.estado != 'en_curso':
            raise UserError('Solo se reportan novedades de un recorrido en curso.')
        if categoria not in NOVEDADES:
            raise UserError('Elige el tipo de novedad.')
        nombre, severidad = NOVEDADES[categoria]
        incidencias = self.env['fleet.incidencia'].sudo()
        if incidencias.search_count([
                ('recorrido_id', '=', recorrido.id), ('tipo', '=', 'novedad'),
                ('descripcion', '=like', nombre + '%'),
                ('timestamp', '>', ahora - timedelta(minutes=REPETIR_NOVEDAD_MIN))]):
            raise UserError('Ya reportaste esta novedad hace poco.')
        nota = ' '.join((nota or '').split())[:200]
        ultima = self.env[POSICION].sudo().search(
            [('recorrido_id', '=', recorrido.id)], order=RECIENTES, limit=1)
        incidencias.create({
            'recorrido_id': recorrido.id, 'tipo': 'novedad', 'severidad': severidad, 'timestamp': ahora,
            'descripcion': nombre + (': ' + nota if nota else ''),
            'latitud': ultima.latitud if ultima else 0, 'longitud': ultima.longitud if ultima else 0})
        return {'ok': True, 'message': 'Novedad enviada.'}
