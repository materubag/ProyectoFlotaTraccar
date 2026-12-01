"""Personal reports: authorization is resolved before any ORM or Grafana query."""
import logging
import math
import os
from datetime import timedelta

import requests

from odoo import fields, models

from .fleet_mobile_app import iso
from .fleet_tiempo import ZONA, a_local

SIN_PLACA = 'Vehículo'

_logger = logging.getLogger(__name__)
MAX_TRIPS = 1000


def report_summary(trips, stops, incidents):
    """Use completed trips for historical KPIs; missing samples are not 100%."""
    completed = [t for t in trips if t['status'] in ('completado', 'con_incidencias')]
    done_ids = {t['id'] for t in completed}
    measured = [s for s in stops if s['trip_id'] in done_ids]
    visited = [s for s in measured if s['visited']]
    on_time = sum(abs(s['delay']) <= s['tolerance'] for s in visited)
    durations = [t['duration'] for t in completed if t['duration'] is not None]
    return {
        'completed': len(completed), 'live': sum(t['status'] == 'en_curso' for t in trips),
        'distance_km': round(sum(t['distance'] or 0 for t in completed), 1),
        'duration_min': round(sum(durations) / len(durations), 1) if durations else None,
        'punctuality_pct': round(100 * on_time / len(measured), 1) if measured else None,
        'stops_pct': round(100 * len(visited) / len(measured), 1) if measured else None,
        'stops_total': len(measured), 'stops_visited': len(visited),
        'on_time': on_time, 'incidents': len(incidents),
    }


def grafana_values(payload):
    result = payload['results']['A']
    if result.get('error'):
        raise ValueError('Grafana query failed')
    frame = result['frames'][0]
    values = {f['name']: column[0] for f, column in
              zip(frame['schema']['fields'], frame['data']['values'])}
    expected = ('completed', 'distance_km', 'duration_min')
    if not all(k in values for k in expected):
        raise ValueError('Incomplete Grafana response')
    if any(v is not None and (not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0)
           for v in (values[k] for k in expected)):
        raise ValueError('Invalid Grafana metric')
    return {k: values[k] for k in expected}


class FleetMobileReports(models.AbstractModel):
    _name = 'fleet.mobile.reports'
    _description = 'Reportes personales de la aplicación'

    def _trips(self, user):
        now = fields.Datetime.now()
        domain = [('simulado', '=', False), ('fecha_inicio', '>=', now - timedelta(days=30)),
                  '|', ('estado', '=', 'en_curso'), ('fecha_inicio', '<=', now),
                  ('estado', 'in', ['en_curso', 'completado', 'con_incidencias'])]
        # Dual-role accounts use their assignments, never a union with all passenger routes.
        if user.has_group('fleet_rutas.group_mobile_driver'):
            domain += [('conductor_id', '=', user.id)]
        else:
            routes = self.env['fleet.mobile.app']._seguidas(user)
            domain += [('ruta_id', 'in', routes.ids)]
        return self.env['fleet.recorrido'].sudo().search(
            domain, order='fecha_inicio desc, id desc', limit=MAX_TRIPS + 1)

    def _report(self, user):
        now = fields.Datetime.now()
        found = self._trips(user)
        trips = found[:MAX_TRIPS]
        rows = [{
            'id': t.id, 'route_id': t.ruta_id.id, 'route': t.ruta_id.name,
            'vehicle': t.vehicle_id.license_plate or SIN_PLACA, 'status': t.estado,
            'date': iso(t.fecha_inicio),
            'distance': t.distancia_real_km if t.estado != 'en_curso' else None,
            'duration': round((t.fecha_fin_real - t.fecha_inicio_real).total_seconds() / 60, 1)
            if t.fecha_fin_real and t.fecha_inicio_real and t.fecha_fin_real >= t.fecha_inicio_real else None,
        } for t in trips]
        stops = self.env['fleet.cumplimiento.parada'].sudo().search([('recorrido_id', 'in', trips.ids)])
        stop_rows = [{'trip_id': s.recorrido_id.id, 'visited': s.cumplida,
                      'delay': s.retraso_min, 'tolerance': s.parada_id.tolerancia_min} for s in stops]
        incidents = self.env['fleet.incidencia'].sudo().search(
            [('recorrido_id', 'in', trips.ids), ('validacion', '!=', 'falso')],
            order='timestamp desc, id desc')
        # The passenger DTO intentionally excludes descriptions, drivers and justifications.
        labels = dict(self.env['fleet.incidencia']._fields['tipo'].selection)
        categories = {}
        for incident in incidents:
            label = labels.get(incident.tipo, incident.tipo)
            categories[label] = categories.get(label, 0) + 1
        positions = []
        for trip in trips.filtered(lambda t: t.estado == 'en_curso'):
            p = self.env['fleet.posicion.gps'].sudo().search(
                [('recorrido_id', '=', trip.id), ('timestamp', '<=', now + timedelta(minutes=1))],
                order='timestamp desc, id desc', limit=1)
            positions.append({'trip_id': trip.id, 'route': trip.ruta_id.name,
                              'vehicle': trip.vehicle_id.license_plate or SIN_PLACA,
                              'position': {'lat': p.latitud, 'lng': p.longitud, 'at': iso(p.timestamp),
                                           'speed': round(p.velocidad_kmh, 1),
                                           'stale': (now - p.timestamp).total_seconds() > 120} if p else None})
        zone = user.tz or ZONA
        today = a_local(now, zone).date()
        daily = {str(today - timedelta(days=i)): 0 for i in range(6, -1, -1)}
        for trip in trips:
            day = str(a_local(trip.fecha_inicio, zone).date())
            if day in daily:
                daily[day] += 1
        return {
            'at': iso(now), 'poll_seconds': 5, 'truncated': len(found) > MAX_TRIPS,
            'from': iso(now - timedelta(days=30)), 'user': user.name, 'timezone': zone,
            'scope': 'driver' if user.has_group('fleet_rutas.group_mobile_driver') else 'rider',
            'kpis': report_summary(rows, stop_rows, incidents), 'positions': positions,
            'history': rows[:20], 'history_more': len(rows) > 20,
            'durations': sorted([dict(row, date=iso(trip.fecha_inicio_real))
                                 for row, trip in zip(rows, trips)
                                 if row['duration'] is not None and row['status'] != 'en_curso'][:60],
                                key=lambda row: (row['date'], row['id'])),
            'incident_types': [{'name': k, 'count': v} for k, v in sorted(categories.items())],
            'daily': [{'date': k, 'count': v} for k, v in daily.items()],
        }

    def _trip(self, user, trip_id):
        """The same real trips, period and role scope as the report, rechecked per request."""
        trip = self._trips(user)[:MAX_TRIPS].filtered(lambda t: t.id == trip_id)
        if not trip:
            return False
        return {'id': trip.id, 'route': trip.ruta_id.name,
                'vehicle': trip.vehicle_id.license_plate or SIN_PLACA, 'status': trip.estado,
                'date': iso(trip.fecha_inicio), 'sampled': True,
                'points': self.env['fleet.mobile.app'].sudo()._puntos(trip)}

    def _grafana(self, user):
        trips = self._trips(user)[:MAX_TRIPS]
        if not trips:
            return {'available': False, 'reason': 'empty'}
        token = os.getenv('GRAFANA_REPORTS_TOKEN', '')
        password = os.getenv('GRAFANA_REPORTS_PASSWORD', '')
        # La dirección la fija el despliegue (docker-compose); sin ella no se consulta.
        grafana = os.getenv('GRAFANA_INTERNAL_URL', '').rstrip('/')
        if not grafana or not (token or password):
            return {'available': False, 'reason': 'unconfigured'}
        # No SQL, datasource, URL, user or trip IDs are accepted from the browser.
        ids = ','.join(str(int(i)) for i in trips.ids)
        sql = """SELECT count(*)::int AS completed,
            coalesce(sum(distancia_real_km), 0)::float8 AS distance_km,
            avg(CASE WHEN fecha_fin_real >= fecha_inicio_real THEN
                extract(epoch FROM (fecha_fin_real - fecha_inicio_real))/60 END)::float8 AS duration_min
            FROM fleet_recorrido WHERE id IN (%s)
            AND estado IN ('completado','con_incidencias')""" % ids
        try:
            response = requests.post(
                grafana + '/api/ds/query',
                headers={'Authorization': 'Bearer ' + token} if token else {},
                auth=None if token else (os.getenv('GRAFANA_REPORTS_USER', 'admin'), password),
                json={'from': 'now-30d', 'to': 'now', 'queries': [{
                    'refId': 'A', 'datasource': {'uid': 'odoo-pg', 'type': 'grafana-postgresql-datasource'},
                    'rawSql': sql, 'format': 'table'}]}, timeout=(1, 3), allow_redirects=False)
            response.raise_for_status()
            return {'available': True, 'at': iso(fields.Datetime.now()), 'kpis': grafana_values(response.json())}
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
            _logger.warning('Reportes PWA: Grafana no disponible; se mantienen las métricas de Odoo.')
            return {'available': False, 'reason': 'unavailable'}
