"""Real PWA scripts with isolated API fixtures: responsive UI and failure states."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / 'addons/fleet_rutas/static/mobile'
OUT = ROOT / 'tmp/pdfs'
data = json.loads((OUT / 'reports-sample.json').read_text(encoding='utf-8'))
errors = []

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe', headless=True)
    for role in ('rider', 'driver'):
        for width in (390, 1280):
            context = browser.new_context(viewport={'width': width, 'height': 844}, locale='es-EC',
                                          permissions=['geolocation'], geolocation={'latitude': -1.251, 'longitude': -78.62},
                                          ignore_https_errors=True)
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            calls = []
            failure = {'reports': False, 'grafana': False, 'trip': False}
            fixture = dict(data, scope=role)
            def intercept(route):
                path = route.request.url.split('localhost:8070')[-1].split('?')[0]
                if path == '/flota/app':
                    html = (STATIC / 'index.html').read_text(encoding='utf-8').replace('__ROLES__', role).replace('__PENDING__', '0')
                    route.fulfill(body=html, content_type='text/html')
                elif path.startswith('/fleet_rutas/static/mobile/'):
                    name = path.rsplit('/', 1)[-1]
                    file = STATIC / name
                    mime = 'application/javascript' if file.suffix == '.js' else 'text/css' if file.suffix == '.css' else 'image/svg+xml'
                    route.fulfill(body=file.read_bytes(), content_type=mime) if file.exists() else route.fulfill(status=404)
                elif path.startswith('/fleet_rutas/static/lib/leaflet/'):
                    file = ROOT / 'addons/fleet_rutas/static/lib/leaflet' / path.split('/leaflet/', 1)[1]
                    mime = 'application/javascript' if file.suffix == '.js' else 'text/css' if file.suffix == '.css' else 'image/png'
                    route.fulfill(body=file.read_bytes(), content_type=mime)
                elif '.tile.openstreetmap.org/' in route.request.url:
                    route.abort()  # Verify real Leaflet overlays without requiring external tiles.
                elif path.startswith('/flota/api/'):
                    calls.append(path)
                    if path.endswith('/reports'):
                        route.fulfill(status=503) if failure['reports'] else route.fulfill(json=fixture)
                    elif path.endswith('/reports/grafana'):
                        route.fulfill(json={'available': False, 'reason': 'unavailable'} if failure['grafana'] else
                                      {'available': True, 'at': data['at'], 'kpis': data['kpis']})
                    elif '/reports/trip/' in path:
                        route.fulfill(status=404) if failure['trip'] else route.fulfill(json=data['track'])
                    elif path.endswith('/state'):
                        route.fulfill(json={'user': 'Prueba', 'user_id': 1, 'server_time': data['at'],
                                            'routes': [], 'vehicles': [], 'incidents': []})
                    elif path.endswith('/driver'):
                        route.fulfill(json={'trips': [], 'categories': [], 'server_time': data['at']})
                    else:
                        route.fulfill(json={'items': [], 'more': False, 'trips': []})
                elif path == '/flota/sw.js':
                    route.fulfill(status=404)
                else:
                    route.continue_()
            page.route('**/*', intercept)
            page.goto('http://localhost:8070/flota/app', wait_until='networkidle')
            page.locator('[data-view=reports]').click()
            expect(page.locator('#reports-kpis .report-kpi')).to_have_count(7)
            expect(page.locator('#reports-charts article')).to_have_count(5)
            expect(page.locator('[data-chart=punctuality] .report-donut')).to_have_count(1)
            expect(page.locator('[data-chart=completion] progress')).to_have_attribute('value', str(data['kpis']['stops_pct']))
            expect(page.locator('[data-chart=duration] svg polyline')).to_have_count(1)
            expect(page.locator('[data-chart=duration] svg circle')).to_have_count(len(data['durations']))
            expect(page.locator('#reports-grafana-status')).to_contain_text('Grafana · actualizado')
            expect(page.locator('#reports-history .card')).to_have_count(len(data['history']))
            assert page.locator('#reports a[download]').get_attribute('href') == '/flota/reportes.pdf'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Horizontal overflow'
            page.locator('#reports-locate').click()
            expect(page.locator('#reports-location-note')).to_contain_text('Tu teléfono')
            assert not any('lat=' in call or 'lng=' in call for call in calls)
            page.locator('#reports-stop-location').click()
            expect(page.locator('#reports-location-note')).to_contain_text('sin activar')
            trip_id = data['track']['id']
            page.locator('[data-report-trip="%d"]' % trip_id).click()
            expect(page.locator('#reports-map-note')).to_contain_text('Historial ·')
            expect(page.locator('#reports-pdf')).to_have_attribute('href', '/flota/reportes.pdf?trip_id=%d' % trip_id)
            assert page.evaluate('!!window.L'), 'Local Leaflet must load with its verified integrity hash'
            expect(page.locator('#reports-map .leaflet-overlay-pane path')).to_have_count(3)
            page.screenshot(path=str(OUT / ('reports-%s-%d.png' % (role, width))), full_page=True)
            page.locator('#reports-map-trip').select_option('')
            expect(page.locator('#reports-pdf')).to_have_attribute('href', '/flota/reportes.pdf')
            failure['trip'] = True
            page.locator('#reports-map-trip').select_option(str(trip_id))
            expect(page.locator('#reports-map-note')).to_contain_text('ya no tienes acceso')
            failure['grafana'] = True
            page.locator('#reports-refresh').click()
            expect(page.locator('#reports-grafana-status')).to_contain_text('siguen actualizándose')
            expect(page.locator('#reports-kpis .report-kpi')).to_have_count(7)
            fixture['durations'] = [dict(data['durations'][0], duration=0)]
            page.locator('#reports-refresh').click()
            expect(page.locator('[data-chart=duration] svg circle')).to_have_count(1)
            expect(page.locator('[data-chart=duration] svg polyline')).to_have_count(0)
            fixture['durations'] = []
            page.locator('#reports-refresh').click()
            expect(page.locator('[data-chart=duration]')).to_contain_text('Sin viajes completados')
            failure['reports'] = True
            page.locator('#reports-refresh').click()
            expect(page.locator('#reports-status')).to_contain_text('Sin conexión')
            context.close()
    browser.close()
assert not errors, errors
print('PASS: rider/driver, mobile/desktop, charts, KPIs, private location, PDF link, Grafana fallback and offline states')
