"""HTTP checks against the disposable Odoo server, never the production database."""
import json
from pathlib import Path

import requests

BASE = 'http://127.0.0.1:8079'
auth = json.loads(Path('/tmp/codex_reports_auth.json').read_text())
def session(role):
    s = requests.Session()
    response = s.post(BASE + '/web/session/authenticate', json={'jsonrpc': '2.0', 'params': {
        'db': 'codex_reports_20261129', 'login': auth[role], 'password': auth['password']}}, timeout=20)
    assert response.json().get('result', {}).get('uid'), response.status_code
    return s
for path in ('/flota/api/reports', '/flota/api/reports/grafana', '/flota/reportes.pdf'):
    response = requests.get(BASE + path + '?db=codex_reports_20261129', allow_redirects=False, timeout=20)
    assert response.status_code in (302, 303, 401, 403), (path, response.status_code)
for role in ('rider', 'driver', 'outsider'):
    s = session(role)
    if role != 'driver':
        # Reportes es solo del conductor.
        for path in ('/flota/api/reports', '/flota/api/reports/grafana', '/flota/reportes.pdf',
                     '/flota/api/reports/trip/%d' % auth['track_trip_id']):
            assert s.get(BASE + path, timeout=20).status_code == 403, (role, path)
        continue
    response = s.get(BASE + '/flota/api/reports?user_id=1&trip_ids=1,2', timeout=20)
    assert response.status_code == 200, response.status_code
    assert 'no-store' in response.headers['Cache-Control']
    result = response.json()
    assert {t['id'] for t in result['history']} == set(auth['trip_ids'])
    assert result['scope'] == 'driver'
    pdf = s.get(BASE + '/flota/reportes.pdf?user_id=1', timeout=20)
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF'), pdf.status_code
    assert 'no-store' in pdf.headers['Cache-Control']
    assert 'attachment' in pdf.headers['Content-Disposition']
    for trip_id in (auth['hidden_trip_id'], auth['simulated_trip_id']):
        assert s.get(BASE + '/flota/api/reports/trip/%d' % trip_id, timeout=20).status_code == 404
        assert s.get(BASE + '/flota/reportes.pdf?trip_id=%d' % trip_id, timeout=20).status_code == 404
    trace = s.get(BASE + '/flota/api/reports/trip/%d' % auth['track_trip_id'], timeout=20)
    assert trace.status_code == 200
    assert len(trace.json()['points']) == 3 and 'no-store' in trace.headers['Cache-Control']
    selected_pdf = s.get(BASE + '/flota/reportes.pdf?trip_id=%d' % auth['track_trip_id'], timeout=20)
    assert selected_pdf.status_code == 200 and selected_pdf.content.startswith(b'%PDF')
    grafana = s.get(BASE + '/flota/api/reports/grafana', timeout=20)
    assert grafana.status_code == 200 and isinstance(grafana.json()['available'], bool)
print('PASS: real HTTP sessions, anonymous rejection, per-user scope, ignored forged IDs, private PDF and fallback')
