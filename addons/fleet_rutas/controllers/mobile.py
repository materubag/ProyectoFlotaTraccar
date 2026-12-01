"""Authenticated PWA. Portal clients receive explicit DTOs, never raw ORM data."""
import importlib.util
import json
from pathlib import Path

from odoo import http
from odoo.exceptions import AccessDenied, UserError, ValidationError
from odoo.http import request, Response
from odoo.addons.web.controllers.home import Home
from werkzeug.exceptions import Forbidden, BadRequest

from ..models.fleet_mobile import valid_push_endpoint
from .horario_pdf import horario_pdf
from .reports_pdf import reports_pdf

STATIC = Path(__file__).resolve().parents[1] / 'static' / 'mobile'


def _role(*groups, pending=False):
    """El usuario autenticado si tiene alguno de los roles de la app y no es interno."""
    user = request.env.user
    if user.has_group('base.group_user') or not any(user.has_group(g) for g in groups):
        raise Forbidden('Esta aplicación es exclusiva para usuarios de Flota.')
    # Con una contraseña temporal solo se puede cambiarla.
    if not pending and getattr(user, 'app_cambiar_clave', False):
        raise Forbidden('Cambia tu contraseña temporal para continuar.')
    return user


def mobile_user():
    return _role('fleet_rutas.group_mobile_user')


def driver_user():
    return _role('fleet_rutas.group_mobile_driver')


def app_user():
    return _role('fleet_rutas.group_mobile_user', 'fleet_rutas.group_mobile_driver')


def account_user():
    return _role('fleet_rutas.group_mobile_user', 'fleet_rutas.group_mobile_driver', pending=True)


def uses_app(user):
    return (user.has_group('fleet_rutas.group_mobile_user')
            or user.has_group('fleet_rutas.group_mobile_driver'))


def private_response(body, content_type='application/json; charset=utf-8'):
    return Response(body, headers={'Content-Type': content_type,
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY', 'Vary': 'Cookie'})


def json_response(data):
    return private_response(json.dumps(data, ensure_ascii=False))


class FleetHome(Home):
    def _login_redirect(self, uid, redirect=None):
        user = request.env['res.users'].sudo().browse(uid)
        if uses_app(user):
            return '/flota/app'
        if user.has_group('fleet_rutas.group_fleet_admin'):
            return '/web'
        return super()._login_redirect(uid, redirect=redirect)

    @http.route()
    def web_client(self, s_action=None, **kw):
        if request.session.uid:
            user = request.env['res.users'].sudo().browse(request.session.uid)
            if uses_app(user):
                return request.redirect('/flota/app', 303)
            if not user.has_group('fleet_rutas.group_fleet_admin'):
                raise Forbidden('El panel web está reservado al administrador de Flota.')
        return super().web_client(s_action=s_action, **kw)

    @http.route()
    def index(self, **kw):
        if request.db and request.session.uid:
            user = request.env['res.users'].sudo().browse(request.session.uid)
            if uses_app(user):
                return request.redirect('/flota/app')
        return super().index(**kw)


class FleetMobile(http.Controller):
    @http.route('/flota/app', auth='user', type='http', methods=['GET'])
    def app(self, **kw):
        user = account_user()
        roles = [name for name, group in (('rider', 'group_mobile_user'), ('driver', 'group_mobile_driver'))
                 if user.has_group('fleet_rutas.' + group)]
        # A token is generated per session; no authenticated document is cached by the SW.
        body = (STATIC / 'index.html').read_text(encoding='utf-8')
        # El navegador guarda los estáticos 7 días: la versión evita mezclar archivos antiguos.
        version = max(int(f.stat().st_mtime) for f in STATIC.iterdir())
        body = body.replace('__CSRF__', request.csrf_token()).replace('__VERSION__', str(version))
        body = body.replace('__ROLES__', ' '.join(roles))
        body = body.replace('__PENDING__', '1' if user.app_cambiar_clave else '0')
        return private_response(body, 'text/html; charset=utf-8')

    @http.route('/flota/manifest.webmanifest', auth='public', type='http', methods=['GET'])
    def manifest(self, **kw):
        return private_response((STATIC / 'manifest.webmanifest').read_text(encoding='utf-8'),
                                'application/manifest+json')

    @http.route('/flota/sw.js', auth='public', type='http', methods=['GET'])
    def worker(self, **kw):
        response = private_response((STATIC / 'sw.js').read_text(encoding='utf-8'),
                                    'application/javascript')
        response.headers['Service-Worker-Allowed'] = '/flota/'
        return response

    def _app(self):
        return request.env['fleet.mobile.app'].sudo()

    @http.route('/flota/api/reports', auth='user', type='http', methods=['GET'])
    def reports(self, **kw):
        user = driver_user()
        return json_response(request.env['fleet.mobile.reports'].sudo()._report(user))

    @http.route('/flota/api/reports/grafana', auth='user', type='http', methods=['GET'])
    def reports_grafana(self, **kw):
        user = driver_user()
        return json_response(request.env['fleet.mobile.reports'].sudo()._grafana(user))

    @http.route('/flota/api/reports/trip/<int:trip_id>', auth='user', type='http', methods=['GET'])
    def reports_trip(self, trip_id, **kw):
        user = driver_user()
        data = request.env['fleet.mobile.reports'].sudo()._trip(user, trip_id)
        return json_response(data) if data else request.not_found()

    @http.route('/flota/reportes.pdf', auth='user', type='http', methods=['GET'])
    def reports_download(self, trip_id=None, **kw):
        user = driver_user()
        reports = request.env['fleet.mobile.reports'].sudo()
        data = reports._report(user)
        selected = data['history'][0]['id'] if data['history'] else None
        if trip_id is not None:
            try:
                selected = int(trip_id)
            except (TypeError, ValueError):
                raise BadRequest('Recorrido inválido')
        data['track'] = reports._trip(user, selected) if selected is not None else None
        if trip_id is not None and not data['track']:
            return request.not_found()
        response = private_response(reports_pdf(data), 'application/pdf')
        response.headers['Content-Disposition'] = 'attachment; filename="reportes_usuario.pdf"'
        return response

    @http.route('/flota/api/state', auth='user', type='http', methods=['GET'])
    def state(self, **kw):
        user = mobile_user()
        data = self._app()._estado(user)
        params = request.env['ir.config_parameter'].sudo()
        subject = params.get_param('fleet_rutas.vapid_subject', '')
        push_ready = bool(importlib.util.find_spec('pywebpush') and
                          params.get_param('fleet_rutas.vapid_private') and subject.startswith('mailto:'))
        data['push_key'] = params.get_param('fleet_rutas.vapid_public') if push_ready else None
        return json_response(data)

    @http.route('/flota/api/route/<int:route_id>', auth='user', type='http', methods=['GET'])
    def route_detail(self, route_id, **kw):
        user = mobile_user()
        data = self._app()._detalle_ruta(user, route_id)
        return json_response(data) if data else request.not_found()

    @http.route('/flota/api/follow', auth='user', type='http', methods=['POST'])
    def follow(self, route_id=None, follow=None, **kw):
        user = mobile_user()
        try:
            return json_response(self._app()._seguir(user, int(route_id), follow == '1'))
        except (TypeError, ValueError, UserError):
            raise BadRequest('La ruta no está disponible.')

    @http.route('/flota/api/stop', auth='user', type='http', methods=['POST'])
    def stop(self, route_id=None, stop_id=None, notify=None, minutes=None, **kw):
        user = mobile_user()
        try:
            return json_response(self._app()._elegir_parada(
                user, int(route_id), int(stop_id or 0), notify == '1', int(minutes or 5)))
        except (TypeError, ValueError, UserError):
            raise BadRequest('No se pudo guardar la parada.')

    @http.route('/flota/api/password', auth='user', type='http', methods=['POST'])
    def password(self, current=None, new=None, **kw):
        user = account_user()
        try:
            with request.env.cr.savepoint():
                request.env['res.users']._clave_propia(current, new)
        except AccessDenied:
            return json_response({'ok': False, 'message': 'La contraseña actual no es correcta.'})
        except (UserError, ValidationError) as exc:
            return json_response({'ok': False, 'message': exc.args[0]})
        # La sesión depende de la contraseña: se renueva para no cerrar la actual.
        request.env.registry.clear_caches()
        request.session.session_token = user.sudo()._compute_session_token(request.session.sid)
        return json_response({'ok': True, 'message': 'Contraseña actualizada.'})

    def _driver(self, action):
        """Ejecuta una acción del conductor; un rechazo vuelve como mensaje, sin cambios."""
        try:
            with request.env.cr.savepoint():
                return json_response(action(request.env['fleet.mobile.driver'].sudo()))
        except (UserError, ValidationError) as exc:
            return json_response({'ok': False, 'message': exc.args[0]})
        except (TypeError, ValueError):
            raise BadRequest('Datos inválidos')

    @http.route('/flota/api/driver', auth='user', type='http', methods=['GET'])
    def driver_shift(self, **kw):
        user = driver_user()
        return json_response(request.env['fleet.mobile.driver'].sudo()._turno(user))

    @http.route('/flota/api/driver/start', auth='user', type='http', methods=['POST'])
    def driver_start(self, trip_id=None, force=None, **kw):
        user = driver_user()
        return self._driver(lambda s: s._iniciar(user, int(trip_id), force == '1'))

    @http.route('/flota/api/driver/finish', auth='user', type='http', methods=['POST'])
    def driver_finish(self, trip_id=None, **kw):
        user = driver_user()
        return self._driver(lambda s: s._finalizar(user, int(trip_id)))

    @http.route('/flota/api/driver/report', auth='user', type='http', methods=['POST'])
    def driver_report(self, trip_id=None, category=None, note=None, **kw):
        user = driver_user()
        return self._driver(lambda s: s._reportar(user, int(trip_id), category, note))

    @http.route('/flota/api/driver/history', auth='user', type='http', methods=['GET'])
    def driver_history(self, **kw):
        user = driver_user()
        try:
            offset = max(0, min(int(kw.get('offset', 0)), 100000))
        except (ValueError, TypeError):
            raise BadRequest('Página inválida')
        return json_response(request.env['fleet.mobile.driver'].sudo()._historial(user, offset))

    @http.route('/flota/api/driver/trip/<int:trip_id>', auth='user', type='http', methods=['GET'])
    def driver_trip(self, trip_id, **kw):
        user = driver_user()
        try:
            return json_response(request.env['fleet.mobile.driver'].sudo()._detalle(user, trip_id))
        except UserError:
            return request.not_found()

    def _semana(self, user, offset):
        try:
            offset = int(offset or 0)
        except (ValueError, TypeError):
            raise BadRequest('Semana inválida')
        return request.env['fleet.mobile.driver'].sudo()._semana(user, offset)

    @http.route('/flota/api/driver/week', auth='user', type='http', methods=['GET'])
    def driver_week(self, offset=0, **kw):
        return json_response(self._semana(driver_user(), offset))

    @http.route('/flota/driver/horario.pdf', auth='user', type='http', methods=['GET'])
    def driver_week_pdf(self, offset=0, **kw):
        semana = self._semana(driver_user(), offset)
        response = private_response(horario_pdf(semana), 'application/pdf')
        response.headers['Content-Disposition'] = 'attachment; filename="horario_%s.pdf"' % semana['from']
        return response

    @http.route('/flota/api/driver/justify', auth='user', type='http', methods=['POST'])
    def driver_justify(self, incident_id=None, text=None, **kw):
        user = driver_user()
        return self._driver(lambda s: s._justificar(user, int(incident_id), text))

    @http.route('/flota/api/history', auth='user', type='http', methods=['GET'])
    def history(self, **kw):
        user = mobile_user()
        try:
            offset = max(0, min(int(kw.get('offset', 0)), 100000))
        except (ValueError, TypeError):
            raise BadRequest('Página inválida')
        return json_response(self._app()._historial(user, offset))

    @http.route('/flota/api/history/<int:trip_id>', auth='user', type='http', methods=['GET'])
    def track(self, trip_id, **kw):
        user = mobile_user()
        data = self._app()._traza(user, trip_id)
        return json_response(data) if data else request.not_found()

    @http.route('/flota/api/push', auth='user', type='http', methods=['POST'])
    def push(self, subscription=None, remove=None, **kw):
        user = app_user()
        try:
            data = json.loads(subscription or '')
            endpoint = data['endpoint']
            keys = data['keys']
            if (not valid_push_endpoint(endpoint) or len(endpoint) > 2048 or
                not isinstance(keys, dict) or
                not all(isinstance(keys.get(k), str) and 8 <= len(keys[k]) <= 256 for k in ('auth', 'p256dh'))):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise BadRequest('Suscripción inválida')
        Push = request.env['fleet.mobile.push'].sudo().with_context(active_test=False)
        existing = Push.search([('endpoint', '=', endpoint)], limit=1)
        if remove:
            if existing and existing.user_id.id == user.id:
                existing.unlink()
            return json_response({'ok': True})
        values = {'user_id': user.id, 'endpoint': endpoint,
                  'subscription': json.dumps({'endpoint': endpoint, 'keys': keys}), 'active': True}
        if existing:
            if existing.user_id.id != user.id:
                # Remove queued data from a previous account on a shared device.
                existing.unlink()
                Push.create(values)
            else:
                existing.write(values)
        else:
            if Push.search_count([('user_id', '=', user.id)]) >= 10:
                raise BadRequest('Máximo de diez dispositivos por usuario.')
            Push.create(values)
        return json_response({'ok': True})
