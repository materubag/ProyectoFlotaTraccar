"""Real report functions exercised without booting an Odoo registry."""
import ast
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, scope=None, path='models/fleet_mobile_reports.py'):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    nodes = list(tree.body) + [n for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body]
    fn = next(n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == name)
    fn.decorator_list = []
    namespace = dict(scope or {})
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), path, 'exec'), namespace)
    return namespace[name]


def test_empty_reports_do_not_claim_perfect_punctuality():
    result = load('report_summary')([], [], [])
    assert result['completed'] == 0
    assert result['punctuality_pct'] is None
    assert result['stops_pct'] is None
    assert result['duration_min'] is None


def test_completed_only_statistics_include_omissions_and_zero_duration():
    trips = [{'id': 1, 'status': 'completado', 'distance': 5, 'duration': 0},
             {'id': 2, 'status': 'en_curso', 'distance': 100, 'duration': 99}]
    stops = [{'trip_id': 1, 'visited': True, 'delay': 0, 'tolerance': 0},
             {'trip_id': 1, 'visited': True, 'delay': -8, 'tolerance': 5},
             {'trip_id': 1, 'visited': False, 'delay': 0, 'tolerance': 5},
             {'trip_id': 2, 'visited': True, 'delay': 0, 'tolerance': 5}]
    result = load('report_summary')(trips, stops, [object()])
    assert result == {'completed': 1, 'live': 1, 'distance_km': 5, 'duration_min': 0,
                      'punctuality_pct': 33.3, 'stops_pct': 66.7, 'stops_total': 3,
                      'stops_visited': 2, 'on_time': 1, 'incidents': 1}


@pytest.mark.parametrize('driver', [False, True])
def test_trip_scope_is_built_from_authenticated_user(driver):
    search = MagicMock(return_value=[])
    app = SimpleNamespace(_seguidas=lambda user: SimpleNamespace(ids=[7, 8]))
    model = SimpleNamespace(sudo=lambda: SimpleNamespace(search=search))
    obj = SimpleNamespace(env={'fleet.mobile.app': app, 'fleet.recorrido': model})
    user = SimpleNamespace(id=42, has_group=lambda group: driver)
    now = datetime(2026, 11, 29, 12)
    load('_trips', {'fields': SimpleNamespace(Datetime=SimpleNamespace(now=lambda: now)),
                    'timedelta': timedelta, 'MAX_TRIPS': 1000})(obj, user)
    domain = search.call_args.args[0]
    assert ('simulado', '=', False) in domain
    assert ('fecha_inicio', '<=', now) in domain
    assert (('conductor_id', '=', 42) if driver else ('ruta_id', 'in', [7, 8])) in domain
    assert search.call_args.kwargs['limit'] == 1001


@pytest.mark.parametrize('name', ['reports', 'reports_grafana', 'reports_download', 'reports_trip'])
def test_report_endpoints_check_role_before_access(name):
    tree = ast.parse((ROOT / 'controllers/mobile.py').read_text(encoding='utf-8'))
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body
              if isinstance(n, ast.FunctionDef) and n.name == name)
    assert ast.unparse(fn.body[0]) == 'user = driver_user()'


def test_foreign_trip_does_not_query_any_gps_data():
    found = MagicMock()
    found.__getitem__.return_value.filtered.return_value = []
    app = MagicMock()
    obj = SimpleNamespace(_trips=lambda user: found, env={'fleet.mobile.app': app})
    assert load('_trip', {'MAX_TRIPS': 1000})(obj, object(), 999) is False
    app.sudo.assert_not_called()


def test_grafana_response_is_validated_and_does_not_return_sql_or_credentials():
    import math
    parse = load('grafana_values', {'math': math})
    payload = {'results': {'A': {'frames': [{'schema': {'fields': [
        {'name': 'completed'}, {'name': 'distance_km'}, {'name': 'duration_min'}]},
        'data': {'values': [[3], [12.5], [None]]}}]}}}
    assert parse(payload) == {'completed': 3, 'distance_km': 12.5, 'duration_min': None}
    payload['results']['A']['frames'][0]['data']['values'][0] = [float('nan')]
    with pytest.raises(ValueError):
        parse(payload)


def test_grafana_outage_falls_back_without_propagating_credentials():
    import requests
    request = MagicMock(side_effect=requests.ConnectionError('secret password'))
    obj = SimpleNamespace(_trips=lambda user: SimpleNamespace(ids=[10, 20], __getitem__=None))
    class Trips(list):
        ids = [10, 20]
        def __getitem__(self, item):
            return self
    obj._trips = lambda user: Trips([1, 2])
    fake_requests = SimpleNamespace(post=request, RequestException=requests.RequestException)
    scope = {'requests': fake_requests, 'MAX_TRIPS': 1000,
             'os': SimpleNamespace(getenv=lambda key, default='': {'GRAFANA_REPORTS_PASSWORD': 'secret', 'GRAFANA_INTERNAL_URL': 'http://grafana:3000'}.get(key, default)),
             '_logger': MagicMock()}
    result = load('_grafana', scope)(obj, object())
    assert result == {'available': False, 'reason': 'unavailable'}
    sql = request.call_args.kwargs['json']['queries'][0]['rawSql']
    assert 'id IN (10,20)' in sql
    assert 'secret' not in sql
    assert request.call_args.kwargs['allow_redirects'] is False
