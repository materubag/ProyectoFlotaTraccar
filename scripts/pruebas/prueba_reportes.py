"""Odoo shell integration fixture. Run ONLY on the disposable reports database."""
import json
import secrets
from datetime import timedelta
from pathlib import Path

from odoo import fields
from odoo.addons.fleet_rutas.controllers.reports_pdf import reports_pdf

assert env.cr.dbname == 'codex_reports_20261129', 'Solo se permite la base temporal de reportes'
now = fields.Datetime.now().replace(microsecond=0)
password = secrets.token_urlsafe(24)
def user(name, role):
    return env['res.users'].with_context(no_reset_password=True).create({
        'name': name, 'login': 'reports_' + name, 'password': password, 'tz': 'America/Guayaquil',
        'groups_id': [(6, 0, [env.ref('base.group_portal').id, env.ref('fleet_rutas.' + role).id])]})
rider = user('rider', 'group_mobile_user')
driver = user('driver', 'group_mobile_driver')
outsider = user('outsider', 'group_mobile_user')
brand = env['fleet.vehicle.model.brand'].create({'name': 'Reports test'})
model = env['fleet.vehicle.model'].create({'name': 'Reports test', 'brand_id': brand.id})
def route(code):
    route = env['fleet.ruta'].create({'name': code, 'code': code, 'origen': 'A', 'destino': 'B',
                                    'publicada_app': True, 'duracion_estimada_min': 20})
    for i in range(3):
        env['fleet.parada'].create({'name': 'Parada %d' % i, 'ruta_id': route.id, 'secuencia': i+1,
                                   'latitud': -1.25+i*.001, 'longitud': -78.62,
                                   'minutos_desde_salida': i*5, 'tolerancia_min': 5})
    return route
public = route('REPORTS-PUBLIC')
private = route('REPORTS-OTHER')
public.mobile_user_ids = [(4, rider.id)]
def trip(route, number, status, simulated=False):
    vehicle = env['fleet.vehicle'].create({'model_id': model.id, 'license_plate': 'RPT-%d' % number})
    start = now - timedelta(days=number, minutes=30)
    t = env['fleet.recorrido'].create({'ruta_id': route.id, 'vehicle_id': vehicle.id,
        'conductor_id': driver.id if route == public else False, 'fecha_inicio': start,
        'fecha_inicio_real': start, 'estado': status, 'simulado': simulated,
        'fecha_fin_real': start+timedelta(minutes=20) if status == 'completado' else False,
        'distancia_real_km': 12 if status == 'completado' else 0})
    t._inicializar_cumplimiento_paradas()
    return t
done = trip(public, 1, 'completado')
live = trip(public, 0, 'en_curso')
hidden = trip(private, 2, 'completado')
simulated = trip(public, 3, 'completado', True)
second = trip(public, 4, 'completado')
second.fecha_fin_real = second.fecha_inicio_real + timedelta(minutes=15)
third = trip(public, 5, 'completado')
third.fecha_fin_real = third.fecha_inicio_real + timedelta(minutes=30)
for t in (second, third):
    t.cumplimiento_parada_ids.write({'cumplida': True, 'retraso_min': 0, 'timestamp_llegada': t.fecha_inicio_real})
done.cumplimiento_parada_ids[:1].write({'cumplida': True, 'retraso_min': 0, 'timestamp_llegada': done.fecha_inicio_real})
done.cumplimiento_parada_ids[1:2].write({'cumplida': True, 'retraso_min': 8, 'timestamp_llegada': done.fecha_inicio_real})
env['fleet.posicion.gps'].create({'recorrido_id': live.id, 'vehicle_id': live.vehicle_id.id,
    'latitud': -1.25, 'longitud': -78.62, 'timestamp': now, 'velocidad_kmh': 20})
for i in range(3):
    env['fleet.posicion.gps'].create({'recorrido_id': done.id, 'vehicle_id': done.vehicle_id.id,
        'latitud': -1.25+i*.001, 'longitud': -78.62+i*.0005,
        'timestamp': done.fecha_inicio_real+timedelta(minutes=i*10), 'velocidad_kmh': 20})
env['fleet.incidencia'].create({'recorrido_id': done.id, 'tipo': 'desviacion',
    'descripcion': 'PRIVATE DESCRIPTION MUST NOT LEAK', 'timestamp': done.fecha_inicio_real})
reports = env['fleet.mobile.reports']
data = reports._report(rider)
expected = {done.id, live.id, second.id, third.id}
assert {t['id'] for t in data['history']} == expected, data
assert data['kpis']['completed'] == 3 and data['kpis']['distance_km'] == 36
assert data['kpis']['punctuality_pct'] == 77.8 and data['kpis']['stops_pct'] == 88.9
assert [t['duration'] for t in data['durations']] == [30, 15, 20]
assert data['positions'][0]['position']['stale'] is False
assert reports._report(outsider)['history'] == []
assert {t['id'] for t in reports._report(driver)['history']} == expected
assert reports._trip(rider, hidden.id) is False and reports._trip(outsider, done.id) is False
assert reports._trip(rider, simulated.id) is False
assert len(reports._trip(rider, done.id)['points']) == 3
assert len(reports._trip(driver, done.id)['points']) == 3
assert 'PRIVATE DESCRIPTION' not in json.dumps(data)
public.publicada_app = False
assert reports._report(rider)['history'] == []
assert reports._trip(rider, done.id) is False
public.publicada_app = True
assert len(reports._report(driver)['history']) == 4
data['track'] = reports._trip(rider, done.id)
pdf = reports_pdf(data)
assert pdf.startswith(b'%PDF') and len(pdf) > 3000
Path('/tmp/codex_reports_sample.pdf').write_bytes(pdf)
Path('/tmp/codex_reports_sample.json').write_text(json.dumps(data), encoding='utf-8')
Path('/tmp/codex_reports_auth.json').write_text(json.dumps({
    'password': password, 'rider': rider.login, 'driver': driver.login, 'outsider': outsider.login,
    'trip_ids': sorted(expected), 'track_trip_id': done.id, 'hidden_trip_id': hidden.id,
    'simulated_trip_id': simulated.id}))
# Commit only the disposable DB so the isolated HTTP server can test real sessions.
env.cr.commit()
print('RESULT: report scopes, actual GPS, simulated exclusion, KPIs, private DTO and PDF passed')
