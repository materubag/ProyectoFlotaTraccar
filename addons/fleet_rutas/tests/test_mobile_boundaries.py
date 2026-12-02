"""Exercise real controller functions without requiring a running Odoo server."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]


class Denied(Exception):
    pass


def function(path, name, namespace=None):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    candidates = list(tree.body) + [n for cls in tree.body if isinstance(cls, ast.ClassDef) for n in cls.body]
    fn = next(n for n in candidates if isinstance(n, ast.FunctionDef) and n.name == name)
    fn.decorator_list = []
    scope = {'urlsplit': urlsplit, 'Forbidden': Denied, 'BadRequest': Denied, 'json': json}
    scope.update(namespace or {})
    constants = [n for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)]
    exec(compile(ast.fix_missing_locations(ast.Module(body=constants + [fn], type_ignores=[])), '<mobile>', 'exec'), scope)
    return scope[name]


@pytest.mark.parametrize('endpoint', [
    'http://127.0.0.1/secret', 'https://traccar:8082/api',
    'https://fcm.googleapis.com.attacker.example/send',
    'https://fcm.googleapis.com@127.0.0.1/',
    'https://fcm.googleapis.com:8082/send',
    'https://user:pass@fcm.googleapis.com/send',
    'https://fcm.googleapis.com/send#fragment',
    'file:///etc/passwd', 'https://[broken', '', None,
])
def test_push_rejects_internal_or_untrusted_destinations(endpoint):
    assert not function('models/fleet_mobile.py', 'valid_push_endpoint')(endpoint)


@pytest.mark.parametrize('endpoint', [
    'https://fcm.googleapis.com/fcm/send/token',
    'https://updates.push.services.mozilla.com/wpush/v2/token',
    'https://web.push.apple.com/token',
    'https://wns2-db5p.notify.windows.com/token',
])
def test_push_accepts_known_providers(endpoint):
    assert function('models/fleet_mobile.py', 'valid_push_endpoint')(endpoint)


@pytest.mark.parametrize('groups,allowed', [
    (set(), False), ({'base.group_user'}, False),
    ({'fleet_rutas.group_fleet_admin'}, False),
    ({'fleet_rutas.group_mobile_user', 'base.group_user'}, False),
    ({'fleet_rutas.group_mobile_user', 'base.group_portal'}, True),
])
def test_pwa_is_exclusive_to_passengers(groups, allowed):
    user = SimpleNamespace(has_group=lambda group: group in groups)
    scope = {'request': SimpleNamespace(env=SimpleNamespace(user=user))}
    scope['_role'] = function('controllers/mobile.py', '_role', scope)
    guard = function('controllers/mobile.py', 'mobile_user', scope)
    if allowed:
        assert guard() is user
    else:
        with pytest.raises(Denied):
            guard()


def test_app_service_methods_cannot_be_called_by_rpc():
    tree = ast.parse((ROOT / 'models/fleet_mobile_app.py').read_text(encoding='utf-8'))
    methods = [n.name for c in tree.body if isinstance(c, ast.ClassDef)
               for n in c.body if isinstance(n, ast.FunctionDef)]
    assert methods
    assert all(name.startswith('_') for name in methods)


@pytest.mark.parametrize('name', ['state', 'route_detail', 'follow', 'stop', 'history', 'track', 'push',
                                   'driver_shift', 'driver_start', 'driver_finish', 'driver_report', 'password'])
def test_every_api_endpoint_checks_the_role_first(name):
    tree = ast.parse((ROOT / 'controllers/mobile.py').read_text(encoding='utf-8'))
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body
              if isinstance(n, ast.FunctionDef) and n.name == name)
    first = ast.unparse(fn.body[0])
    guard = 'driver_user()' if name.startswith('driver_') else {
        'push': 'app_user()', 'password': 'account_user()'}.get(name, 'mobile_user()')
    assert first == 'user = ' + guard


@pytest.mark.parametrize('groups,rider,driver', [
    ({'fleet_rutas.group_mobile_user'}, True, False),
    ({'fleet_rutas.group_mobile_driver'}, False, True),
    ({'fleet_rutas.group_mobile_user', 'fleet_rutas.group_mobile_driver'}, True, True),
    ({'fleet_rutas.group_mobile_driver', 'base.group_user'}, False, False),
])
def test_each_role_only_enters_its_own_api(groups, rider, driver):
    user = SimpleNamespace(has_group=lambda g: g in groups)
    scope = {'request': SimpleNamespace(env=SimpleNamespace(user=user))}
    scope['_role'] = function('controllers/mobile.py', '_role', scope)
    for name, allowed in (('mobile_user', rider), ('driver_user', driver), ('app_user', rider or driver)):
        guard = function('controllers/mobile.py', name, scope)
        if allowed:
            assert guard() is user
        else:
            with pytest.raises(Denied):
                guard()


def test_temporary_password_only_allows_changing_it():
    user = SimpleNamespace(app_cambiar_clave=True, has_group=lambda g: g == 'fleet_rutas.group_mobile_user')
    scope = {'request': SimpleNamespace(env=SimpleNamespace(user=user))}
    scope['_role'] = function('controllers/mobile.py', '_role', scope)
    for name in ('mobile_user', 'app_user'):
        accion = function('controllers/mobile.py', name, scope)
        with pytest.raises(Denied):
            accion()
    assert function('controllers/mobile.py', 'account_user', scope)() is user


def test_old_admin_endpoints_reject_passenger():
    user = SimpleNamespace(has_group=lambda group: False)
    guard = function('controllers/mapa.py', '_require_admin', {'request': SimpleNamespace(env=SimpleNamespace(user=user))})
    with pytest.raises(Denied):
        guard(None)


def test_admin_cannot_query_passenger_api_by_forging_query_parameters():
    req = SimpleNamespace(env=SimpleNamespace(user=SimpleNamespace(has_group=lambda g: g == 'fleet_rutas.group_fleet_admin')))
    role = function('controllers/mobile.py', '_role', {'request': req})
    mobile_user = function('controllers/mobile.py', 'mobile_user', {'request': req, '_role': role})
    state = function('controllers/mobile.py', 'state', {'mobile_user': mobile_user})
    with pytest.raises(Denied):
        state(None, user_id=123, route_id=1)


def test_mobile_posts_keep_odoo_csrf_enabled():
    tree = ast.parse((ROOT / 'controllers/mobile.py').read_text(encoding='utf-8'))
    post_routes = [d for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                   for d in n.decorator_list if isinstance(d, ast.Call)
                   and any(k.arg == 'methods' and 'POST' in ast.literal_eval(k.value) for k in d.keywords)]
    assert post_routes
    assert all(not any(k.arg == 'csrf' and ast.literal_eval(k.value) is False for k in route.keywords) for route in post_routes)
