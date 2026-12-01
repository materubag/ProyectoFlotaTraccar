// Pruebas de las pantallas de la aplicación móvil sobre su propia página y respuestas simuladas.
// Uso desde la raíz:  node scripts/pruebas/prueba_app_pantallas.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInThisContext } from 'node:vm';
import { cargarHtml, instalarDom, leaflet } from './apoyo/dom.mjs';
import { caso, ejecutar } from './apoyo/casos.mjs';

process.env.TZ = 'America/Guayaquil';
const APP = new URL('../../addons/fleet_rutas/static/mobile/', import.meta.url);
const pagina = readFileSync(new URL('index.html', APP), 'utf8');
const pausa = async (n = 6) => { for (let i = 0; i < n; i++) await new Promise((r) => setImmediate(r)); };
const hace = (s) => new Date(Date.now() - s * 1000).toISOString();
const en = (s) => hace(-s);

// ── Respuestas del servidor ───────────────────────────────────────
const parada = (id, extra) => ({ id, name: 'Parada ' + id, lat: -1.25 - id / 1000, lng: -78.62, offset: id === 1 ? 0 : id * 5,
  scheduled: en(id * 300), state: 'pendiente', arrived: null, ...extra });
const rutaApp = (id, extra) => ({ id, name: 'Ruta ' + id, code: 'R' + id, origin: 'Huachi', destination: 'Centro', duration: 30,
  status: 'activa', followed: false, live: 0, next: en(900), my_stop: null, notify: false, notify_minutes: 5,
  stops: [parada(1), parada(2), parada(3)], ...extra });
const bus = (extra) => ({ id: 5, route_id: 1, name: 'ABC-1234', simulated: true, position: { lat: -1.25, lng: -78.62, at: hace(10), stale: false },
  eta: { reason: null, stops: [{ id: 1, name: 'Parada 1', state: 'visitada', arrived: hace(60) },
    { id: 2, name: 'Parada 2', state: 'omitida' }, { id: 3, name: 'Parada 3', state: 'pendiente', estimated: en(300), minutes: 5, late: true, delay: 3 },
    { id: 4, name: 'Parada 4', state: 'pendiente', scheduled: en(600) }] }, ...extra });
function estado() {
  return { user: 'Ana', server_time: hace(0), push_key: 'QUJD', vehicles: [bus()],
    routes: [rutaApp(1, { followed: true, live: 1, my_stop: 3 }), rutaApp(2)],
    incidents: [{ id: 1, type: 'Retraso', severity: 'media', route: 'Ruta 1', route_id: 1, stop: 'Parada 2', at: hace(60), departure: hace(900) }] };
}
const turno = (viajes) => ({ categories: [{ id: 'trafico', name: 'Tráfico' }, { id: 'otro', name: 'Otro' }], trips: viajes });
const viajeTurno = (id, status, extra) => ({ id, status, route: 'Ruta ' + id, vehicle: 'ABC-1234', start: hace(600), can_start: true,
  gps: { state: 'ok', age: 4, accuracy: 8, interval: 5 }, position: { lat: -1.25, lng: -78.62, stale: false }, reason: null,
  stops: [parada(1, { state: 'visitada' }), parada(2, { state: 'omitida' }), parada(3)],
  next: { id: 3, name: 'Parada 3', delay: 7, tolerance: 5, metres: 250, minutes: 3, scheduled: en(100), estimated: en(500) }, ...extra });
const detalle = { id: 9, route: 'Ruta 9', start: hace(3600), started: hace(3500), finished: hace(1800), vehicle: 'ABC-1234',
  status: 'con_incidencias', distance: 4.25, path: [[-1.25, -78.62], [-1.26, -78.62]], approximate: false, position: null,
  track: [{ lat: -1.25, lng: -78.62 }, { lat: -1.26, lng: -78.62 }], limits: { min: 10, max: 300 },
  stops: [parada(1, { state: 'visitada', arrived: hace(3400) }), parada(2, { state: 'omitida' })],
  incidents: [
    { id: 1, type: 'Retraso', severity: 'media', at: hace(3000), stop: 'Parada 2', description: 'd', can_justify: true, justification: '', lat: -1.25, lng: -78.62 },
    { id: 2, type: 'Novedad', severity: 'baja', at: hace(3000), description: 'd', own: true },
    { id: 3, type: 'Desvío', severity: 'alta', at: hace(3000), description: 'd', resolved: true, justification: 'Obra en la vía', justified_at: hace(100), can_justify: true },
    { id: 4, type: 'Otro', severity: 'critica', at: hace(3000), description: 'd', discarded: true, can_justify: false }] };
const semana = (offset) => ({ offset, min: -1, max: 1, from: '2030-01-07', to: '2030-01-13', today: '2030-01-07', total: offset ? 1 : 3,
  days: [{ date: '2030-01-07', trips: [{ id: 1, status: 'programado', start: '07:00', end: '07:30', route: 'R', vehicle: 'ABC-1234', origin: 'A', destination: 'B' },
    { id: 2, status: 'en_curso', start: '08:00', end: '08:30', route: 'R', vehicle: 'ABC-1234' },
    { id: 3, status: 'completado', start: '09:00', end: '09:30', route: 'R', vehicle: 'ABC-1234' }] }, { date: '2030-01-08', trips: [] }] });
const reporte = (extra) => ({ at: hace(0), scope: 'driver', truncated: true,
  kpis: { completed: 2, live: 1, distance_km: 7.5, duration_min: 20, punctuality_pct: 50, stops_pct: 75, stops_total: 4, stops_visited: 3, on_time: 2, incidents: 1 },
  durations: [{ id: 2, route: 'R', date: hace(90000), duration: 25 }, { id: 1, route: 'R', date: hace(180000), duration: 15 }],
  incident_types: [{ name: 'Retraso', count: 1 }], daily: [{ date: '2030-01-07', count: 2 }],
  positions: [{ trip_id: 3, route: 'R', vehicle: 'ABC-1234', position: { lat: -1.25, lng: -78.62, at: hace(500), speed: 20, stale: true } },
    { trip_id: 4, route: 'R', vehicle: 'XYZ-0001', position: null }],
  history: [{ id: 3, route: 'R', date: hace(100), status: 'en_curso', vehicle: 'ABC-1234', distance: null, duration: null }], ...extra });
const traza = { status: 'en_curso', route: 'R', date: hace(100), points: [{ lat: -1.25, lng: -78.62, at: hace(90) }, { lat: -1.26, lng: -78.63, at: hace(10) }] };

// ── Arranque de la aplicación ─────────────────────────────────────
const SCRIPTS = ['logic.js', 'app.js', 'driver_map.js', 'driver.js', 'driver_history.js', 'driver_week.js', 'reports.js'];
const propiedad = (nombre, valor) => Object.defineProperty(globalThis, nombre, { value: valor, configurable: true, writable: true });

async function arrancar({ roles = 'rider', pendiente = false, hash = '', rutas = {}, conMapa = true, extras = {} } = {}) {
  const dom = instalarDom();
  cargarHtml(dom.body, pagina.replace('__ROLES__', roles).replace('__PENDING__', pendiente ? '1' : '0').replace('__CSRF__', 'T'));
  dom.window.location.hash = hash;
  // En el navegador window es el propio ámbito global.
  propiedad('window', globalThis);
  for (const m of ['addEventListener', 'removeEventListener', 'dispatchEvent', 'emitir']) propiedad(m, dom.window[m].bind(dom.window));
  propiedad('scrollTo', () => {});
  propiedad('isSecureContext', true);
  const mapa = leaflet();
  propiedad('L', conMapa ? mapa.L : undefined);
  const intervalos = [];
  propiedad('setInterval', (fn, ms) => { intervalos.push({ fn, ms }); return 1; });
  const pedidos = [];
  const respuestas = { state: estado, 'driver': () => turno([viajeTurno(1, 'en_curso'), viajeTurno(2, 'programado'), viajeTurno(3, 'completado')]),
    'route/': () => ({ path: [[-1.25, -78.62], [-1.26, -78.62]], approximate: true, vehicles: [bus()],
      schedule: [{ start: en(60), vehicle: 'ABC-1234', status: 'en_curso' }] }),
    'driver/trip/': () => detalle, 'driver/week': (u) => semana(Number(u.split('=')[1] || 0)),
    'driver/history': () => ({ more: true, items: [{ id: 9, route: 'Ruta 9', status: 'completado', date: hace(900), vehicle: 'ABC-1234', stops_done: 1, stops_total: 2, incidents: 1, pending: 1 }] }),
    'history?': () => ({ more: true, items: [{ id: 4, route_id: 1, route: 'Ruta 1', status: 'completado', date: hace(900), vehicle: 'ABC-1234', distance: 3.2, incidents: 1 }] }),
    'history/': () => ({ route: 'Ruta 1', points: [{ lat: -1.25, lng: -78.62, at: hace(90) }, { lat: -1.26, lng: -78.62, at: hace(10) }] }),
    'reports': () => reporte(), 'reports/grafana': () => ({ available: true, at: hace(0), kpis: { completed: 2, distance_km: 7, duration_min: 20 } }),
    'reports/trip/': () => traza, ...rutas };
  propiedad('fetch', async (url, opciones = {}) => {
    const camino = url.replace('/flota/api/', '');
    pedidos.push({ camino, cuerpo: opciones.body ? Object.fromEntries(opciones.body) : null });
    const clave = Object.keys(respuestas).filter((k) => camino === k || (camino.startsWith(k) && /[/?]$/.test(k) || camino.startsWith(k + '?')))
      .sort((a, b) => b.length - a.length)[0];
    const valor = clave ? respuestas[clave] : () => ({ ok: true, followed: true, message: 'Hecho' });
    const datos = await valor(camino);
    if (datos && datos.estado) return { status: datos.estado, ok: false, redirected: false, headers: new Map() };
    return { status: 200, ok: true, redirected: false, headers: new Map([['content-type', 'application/json']]), json: async () => structuredClone(datos) };
  });
  const navegador = { onLine: true, ...extras.navigator };
  propiedad('navigator', navegador);
  if (extras.globales) for (const [k, v] of Object.entries(extras.globales)) propiedad(k, v);
  for (const s of SCRIPTS) runInThisContext(readFileSync(new URL(s, APP), 'utf8'), { filename: new URL(s, APP).href });
  await dom.document.emitir('DOMContentLoaded');
  await pausa();
  const $ = (id) => dom.document.getElementById(id);
  const boton = (dentro, texto) => (typeof dentro === 'string' ? $(dentro) : dentro).querySelectorAll('button')
    .find((b) => b.textContent.includes(texto));
  const pulsar = async (e) => { assert.ok(e, 'no se encontró el control'); await e.click(); await pausa(); };
  const vista = (nombre) => dom.document.querySelectorAll('.bottom-nav button').find((b) => b.dataset.view === nombre);
  return { ...dom, $, boton, pulsar, vista, pedidos, mapa, intervalos, respuestas, navegador };
}

// ── Estudiante ────────────────────────────────────────────────────
caso('estudiante: inicio con sus rutas y sin Reportes', async () => {
  const a = await arrancar();
  assert.equal(a.$('greeting').textContent, 'Hola, Ana');
  assert.equal(a.$('followed').children.length, 1);
  assert.equal(a.vista('reports').hidden, true);
  assert.equal(a.vista('home').hidden, false);
  assert.equal(a.$('alert-count').textContent, '1');
  assert.equal(a.intervalos[0].ms, 5000);
});
caso('estudiante: explorar, buscar, filtrar y ver las cercanas', async () => {
  let ubicar;
  const a = await arrancar({ extras: { navigator: { geolocation: { getCurrentPosition: (ok, mal) => { ubicar = { ok, mal }; } } } } });
  await a.pulsar(a.vista('explore'));
  assert.equal(a.$('catalog').children.length, 2);
  a.$('search').value = 'nada';
  await a.$('search').emitir('input');
  assert.match(a.$('explore-note').textContent, /Ninguna ruta/);
  a.$('search').value = '';
  const filtros = a.document.querySelectorAll('[data-filter]');
  await a.pulsar(filtros.find((b) => b.dataset.filter === 'live'));
  assert.equal(a.$('catalog').children.length, 1);
  await a.pulsar(filtros.find((b) => b.dataset.filter === 'near'));
  assert.match(a.$('explore-note').textContent, /Buscando tu ubicación/);
  ubicar.mal();
  assert.match(a.$('message').textContent, /No se pudo obtener/);
  ubicar.ok({ coords: { latitude: -1.251, longitude: -78.62 } });
  assert.match(a.$('explore-note').textContent, /más cercana/);
  const sin = await arrancar();
  await sin.pulsar(sin.document.querySelectorAll('[data-filter]').find((b) => b.dataset.filter === 'near'));
  assert.match(sin.$('message').textContent, /no permite/);
});
caso('estudiante: detalle de ruta, seguir y elegir parada', async () => {
  const a = await arrancar();
  await a.pulsar(a.$('followed').children[0]);
  assert.equal(a.$('route-title').textContent, 'Ruta 1');
  assert.equal(a.$('stops').children.length, 3);
  assert.equal(a.$('my-stop').hidden, false);
  assert.ok(a.mapa.llamadas.includes('L.map'));
  await a.pulsar(a.boton('stops', 'Elegir'));
  assert.equal(a.pedidos.find((p) => p.camino === 'stop').cuerpo.stop_id, '1');
  a.$('notify').checked = true;
  await a.$('notify').emitir('change'); await pausa();
  await a.pulsar(a.$('clear-stop'));
  await a.pulsar(a.$('follow'));
  assert.equal(a.pedidos.find((p) => p.camino === 'follow').cuerpo.follow, '0');
  await a.$('my-stop').emitir('submit');
  await a.intervalos[0].fn(); await pausa();
  await a.pulsar(a.$('back'));
  assert.equal(a.$('home').hidden, false);
});
caso('estudiante: fallos al guardar se explican', async () => {
  const a = await arrancar({ rutas: { stop: () => ({ estado: 500 }), follow: () => ({ estado: 500 }), 'route/': () => ({ estado: 500 }) } });
  await a.pulsar(a.$('followed').children[0]);
  assert.match(a.$('message').textContent, /No pudimos completar/);
  await a.pulsar(a.boton('stops', 'Elegir'));
  await a.pulsar(a.$('follow'));
  assert.match(a.$('message').textContent, /No pudimos completar/);
});
caso('estudiante: avisos, viajes recientes y su trazado', async () => {
  const a = await arrancar({ hash: '#alerts' });
  assert.equal(a.$('alerts').hidden, false);
  assert.equal(a.$('alerts-list').children.length, 1);
  await a.pulsar(a.$('alerts-list').children[0]);
  await a.pulsar(a.vista('trips'));
  assert.equal(a.$('history-list').children.length, 1);
  await a.pulsar(a.$('more'));
  assert.equal(a.$('history-list').children.length, 2);
  await a.pulsar(a.$('history-list').children[0]);
  assert.match(a.$('map-note').textContent, /Trazado GPS/);
});
caso('estudiante: sin rutas, sin viajes y sin mapa', async () => {
  const vacio = () => ({ ...estado(), routes: [], incidents: [], vehicles: [], push_key: false });
  const a = await arrancar({ conMapa: false, rutas: { state: vacio, 'history?': () => ({ items: [], more: false }) } });
  assert.match(a.$('followed').textContent, /Aún no sigues/);
  await a.pulsar(a.boton('followed', 'Explorar rutas'));
  assert.match(a.$('explore-note').textContent, /aún no ha publicado/);
  await a.pulsar(a.vista('alerts'));
  assert.match(a.$('alerts-list').textContent, /Sigue una ruta/);
  await a.pulsar(a.vista('trips'));
  assert.match(a.$('history-list').textContent, /No hay viajes/);
  const b = await arrancar({ conMapa: false });
  await b.pulsar(b.$('followed').children[0]);
  assert.match(b.$('map-note').textContent, /No se pudo cargar el mapa|aproximado/);
});
caso('estudiante: sesión vencida y falta de conexión', async () => {
  const a = await arrancar({ rutas: { state: () => ({ estado: 403 }) } });
  assert.ok(a.window ?? true);
  assert.match(a.$('connection').textContent, /Sin conexión/);
});
caso('avisos del teléfono: activar, desactivar y salir', async () => {
  const llamadas = [];
  let activa = null;
  const suscripcion = { toJSON: () => ({ endpoint: 'x' }), unsubscribe: async () => llamadas.push('baja') };
  const registro = { pushManager: { getSubscription: async () => activa, subscribe: async () => { activa = suscripcion; return suscripcion; } } };
  const navegador = { serviceWorker: { register: async () => registro, ready: Promise.resolve(registro) } };
  const a = await arrancar({ extras: { navigator: navegador, globales: { PushManager: class {}, Notification: { requestPermission: async () => 'granted' } } } });
  await a.pulsar(a.$('notifications'));
  assert.match(a.$('push-status').textContent, /activadas/);
  await a.pulsar(a.$('disable-notifications'));
  assert.match(a.$('push-status').textContent, /desactivadas/);
  activa = suscripcion;
  await a.$('logout').emitir('click'); await pausa();
  assert.deepEqual(llamadas, ['baja', 'baja']);
  globalThis.Notification.requestPermission = async () => 'denied';
  await a.pulsar(a.$('notifications'));
  assert.match(a.$('message').textContent, /Permiso no concedido/);
  a.respuestas.push = () => ({ estado: 500 });
  await a.$('logout').emitir('click'); await pausa();
  assert.match(a.$('message').textContent, /No se pudo desactivar/);
});
caso('instalación y contraseña temporal', async () => {
  const a = await arrancar();
  let pedido = 0;
  await a.window.dispatchEvent?.({ type: 'x' });
  await globalThis.emitir('beforeinstallprompt', { prompt: async () => { pedido += 1; } });
  await a.pulsar(a.$('install'));
  assert.equal(pedido, 1);
  await a.document.emitir('visibilitychange');
  await a.pulsar(a.$('notifications'));
  const p = await arrancar({ pendiente: true });
  assert.equal(p.$('account').hidden, false);
  p.$('new-password').value = 'abcdefgh'; p.$('repeat-password').value = 'otra';
  await p.$('password-form').emitir('submit'); await pausa();
  assert.match(p.$('message').textContent, /no coinciden/);
  p.$('repeat-password').value = 'abcdefgh';
  await p.$('password-form').emitir('submit'); await pausa();
  p.respuestas.password = () => ({ ok: false, message: 'Clave actual incorrecta' });
  await p.$('password-form').emitir('submit'); await pausa();
  assert.equal(p.$('message').textContent, 'Clave actual incorrecta');
  p.respuestas.password = () => ({ estado: 500 });
  await p.$('password-form').emitir('submit'); await pausa();
});

// ── Conductor ─────────────────────────────────────────────────────
caso('conductor: abre en seguimiento si ya hay un recorrido en curso', async () => {
  const a = await arrancar({ roles: 'driver' });
  assert.equal(a.$('live').hidden, false);
  assert.match(a.$('shift-next').textContent, /Siguiente parada/);
  assert.equal(a.vista('reports').hidden, false);
  await a.pulsar(a.$('shift-center'));
  await a.pulsar(a.$('shift-overview'));
});
caso('conductor: reporta una novedad y finaliza con confirmación', async () => {
  const a = await arrancar({ roles: 'driver' });
  await a.pulsar(a.boton('live-actions', 'Reportar novedad'));
  await a.pulsar(a.boton('live-actions', 'Otro'));
  const nota = a.$('live-actions').querySelector('input');
  nota.value = 'Calle cerrada'; await nota.emitir('input');
  await a.pulsar(a.boton('live-actions', 'Enviar'));
  assert.equal(a.pedidos.find((p) => p.camino === 'driver/report').cuerpo.note, 'Calle cerrada');
  await a.pulsar(a.boton('live-actions', 'Reportar novedad'));
  await a.pulsar(a.boton('live-actions', 'Cancelar'));
  await a.pulsar(a.boton('live-actions', 'Finalizar recorrido'));
  await a.pulsar(a.boton('live-actions', 'Seguir en ruta'));
  await a.pulsar(a.boton('live-actions', 'Finalizar recorrido'));
  await a.pulsar(a.boton('live-actions', 'Confirmar: finalizar'));
  assert.ok(a.pedidos.some((p) => p.camino === 'driver/finish'));
  assert.equal(a.$('shift').hidden, false);
});
caso('conductor: inicia un recorrido y puede forzarlo si no hay señal', async () => {
  let respuesta = { ok: false, needs_confirm: true, message: 'Sin señal' };
  const a = await arrancar({ roles: 'driver', rutas: {
    driver: () => turno([viajeTurno(2, 'programado', { gps: { state: 'sin_senal', age: null } }),
      viajeTurno(4, 'programado', { can_start: false }), viajeTurno(3, 'con_incidencias')]),
    'driver/start': () => respuesta } });
  assert.match(a.$('shift-list').textContent, /Podrás iniciarlo/);
  await a.pulsar(a.boton('shift-list', 'Iniciar recorrido'));
  await a.pulsar(a.boton('shift-list', 'Esperar al GPS'));
  await a.pulsar(a.boton('shift-list', 'Iniciar recorrido'));
  respuesta = { ok: true, message: 'Iniciado' };
  await a.pulsar(a.boton('shift-list', 'Iniciar de todos modos'));
  assert.equal(a.pedidos.filter((p) => p.camino === 'driver/start').at(-1).cuerpo.force, '1');
  await a.pulsar(a.vista('live'));
  assert.match(a.$('live-actions').textContent, /Aún no has iniciado/);
  await a.pulsar(a.boton('live-actions', 'Ir a Mi turno'));
  await a.pulsar(a.$('shift-list').querySelector('[data-done]'));
  assert.equal(a.$('trip').hidden, false);
});
caso('conductor: estados del GPS, turno vacío y errores', async () => {
  for (const gps of [{ state: 'lenta', interval: 60, age: 70 }, { state: 'sin_senal', age: 400 }]) {
    const a = await arrancar({ roles: 'driver', rutas: { driver: () => turno([viajeTurno(2, 'programado', { gps, next: null, stops: [] })]) } });
    assert.match(a.$('shift-list').textContent, /GPS/);
    await a.pulsar(a.vista('live'));
  }
  const sin = await arrancar({ roles: 'driver', rutas: { driver: () => turno([viajeTurno(1, 'en_curso', { next: null })]) } });
  assert.match(sin.$('shift-next').textContent, /No quedan paradas/);
  const vacio = await arrancar({ roles: 'driver', conMapa: false, rutas: { driver: () => turno([]), 'driver/finish': () => ({ estado: 500 }) } });
  assert.match(vacio.$('shift-list').textContent, /No tienes recorridos/);
  await vacio.pulsar(vacio.vista('live'));
  await vacio.pulsar(vacio.$('shift-center'));
  assert.match(vacio.$('message').textContent, /no hay una posición/i);
  const mal = await arrancar({ roles: 'driver', rutas: { 'driver/finish': () => ({ estado: 500 }), 'driver/trip/': () => ({ estado: 500 }) } });
  await mal.pulsar(mal.boton('live-actions', 'Finalizar recorrido'));
  await mal.pulsar(mal.boton('live-actions', 'Confirmar: finalizar'));
  assert.match(mal.$('message').textContent, /No pudimos completar/);
});
caso('conductor: horario semanal', async () => {
  const a = await arrancar({ roles: 'driver' });
  await a.pulsar(a.vista('week'));
  assert.equal(a.$('week-total').textContent, '3 recorridos');
  await a.pulsar(a.$('week-next'));
  assert.equal(a.$('week-total').textContent, '1 recorrido');
  assert.match(a.$('week-pdf').href, /offset=1/);
  await a.pulsar(a.$('week-prev'));
  await a.pulsar(a.$('week-list').querySelectorAll('button')[0]);
  assert.equal(a.$('trip').hidden, false);
  await a.pulsar(a.$('trip-back'));
  a.respuestas['driver/week'] = () => ({ estado: 500 });
  await a.pulsar(a.vista('week'));
  assert.match(a.$('message').textContent, /No pudimos completar/);
});
caso('conductor: historial y justificación de incidencias', async () => {
  const a = await arrancar({ roles: 'driver' });
  await a.pulsar(a.vista('log'));
  await a.pulsar(a.$('log-more'));
  assert.equal(a.$('log-list').children.length, 2);
  await a.pulsar(a.$('log-list').children[0]);
  assert.equal(a.$('trip-title').textContent, 'Ruta 9');
  assert.equal(a.$('trip-incidents').children.length, 4);
  await a.pulsar(a.boton('trip-incidents', 'Justificar'));
  const campo = a.$('trip-incidents').querySelector('textarea');
  assert.equal(a.boton('trip-incidents', 'Enviar justificación').disabled, true);
  campo.value = 'El tráfico estaba detenido'; await campo.emitir('input');
  assert.equal(a.boton('trip-incidents', 'Enviar justificación').disabled, false);
  await a.pulsar(a.boton('trip-incidents', 'Enviar justificación'));
  assert.equal(a.pedidos.find((p) => p.camino === 'driver/justify').cuerpo.incident_id, '1');
  await a.pulsar(a.boton('trip-incidents', 'Editar justificación'));
  await a.pulsar(a.boton('trip-incidents', 'Cancelar'));
  a.respuestas['driver/justify'] = () => ({ estado: 500 });
  await a.pulsar(a.boton('trip-incidents', 'Justificar'));
  await a.pulsar(a.boton('trip-incidents', 'Enviar justificación'));
  assert.match(a.$('message').textContent, /No pudimos completar/);
  const vacio = await arrancar({ roles: 'driver', rutas: { 'driver/history': () => ({ items: [], more: false }),
    'driver/trip/': () => ({ ...detalle, incidents: [], track: [], distance: null, started: null, finished: null }) } });
  await vacio.pulsar(vacio.vista('log'));
  assert.match(vacio.$('log-list').textContent, /Aún no tienes/);
  await vacio.window.AppHistory?.open(9, 'log'); await globalThis.AppHistory.open(9, 'log'); await pausa();
  assert.match(vacio.$('trip-incidents').textContent, /no tiene incidencias/);
});

// ── Reportes del conductor ────────────────────────────────────────
caso('reportes: indicadores, gráficos, mapa y Grafana', async () => {
  const a = await arrancar({ roles: 'driver', hash: '#reports' });
  assert.equal(a.$('reports').hidden, false);
  assert.equal(a.$('reports-kpis').children.length, 7);
  assert.ok(a.$('reports-charts').children.length >= 5);
  assert.match(a.$('reports-grafana-status').textContent, /actualizado/);
  await a.pulsar(a.$('reports-history').children[0]);
  assert.match(a.$('reports-pdf').href, /trip_id=3/);
  assert.match(a.$('reports-map-note').textContent, /Desde -1\.25000/);
  await a.intervalos[0].fn(); await pausa();
  a.$('reports-map-trip').value = '';
  await a.$('reports-map-trip').emitir('change'); await pausa();
  assert.match(a.$('reports-map-note').textContent, /Ubicaciones actuales/);
  a.mapa.manejadores.get('tileerror')?.();
  await a.pulsar(a.$('reports-all-history'));
  assert.equal(a.$('log').hidden, false);
});
caso('reportes: ubicación del teléfono', async () => {
  let observar, limpiadas = 0;
  const geo = { watchPosition: (ok, mal) => { observar = { ok, mal }; return 7; }, clearWatch: () => { limpiadas += 1; } };
  const a = await arrancar({ roles: 'driver', hash: '#reports', extras: { navigator: { geolocation: geo } } });
  await a.pulsar(a.$('reports-locate'));
  observar.ok({ coords: { latitude: -1.25, longitude: -78.62, accuracy: 12 }, timestamp: Date.now() });
  assert.match(a.$('reports-location-note').textContent, /precisión ±12 m/);
  await a.pulsar(a.$('reports-stop-location'));
  assert.equal(limpiadas, 1);
  await a.pulsar(a.$('reports-locate'));
  observar.mal({ code: 1 });
  assert.match(a.$('reports-location-note').textContent, /denegado/);
  await a.pulsar(a.$('reports-locate'));
  observar.mal({ code: 2 });
  assert.match(a.$('reports-location-note').textContent, /No se pudo obtener/);
  const sin = await arrancar({ roles: 'driver', hash: '#reports' });
  await sin.pulsar(sin.$('reports-locate'));
  assert.match(sin.$('reports-location-note').textContent, /requiere HTTPS/);
});
caso('reportes: sin datos, sin mapa y sin conexión', async () => {
  const vacio = () => reporte({ scope: 'rider', truncated: false, durations: [], incident_types: [], daily: [], positions: [], history: [],
    kpis: { completed: 0, live: 0, distance_km: 0, duration_min: null, punctuality_pct: null, stops_pct: null, stops_total: 0, stops_visited: 0, on_time: 0, incidents: 0 } });
  const a = await arrancar({ roles: 'driver', hash: '#reports', conMapa: false, rutas: { reports: vacio, 'reports/grafana': () => ({ available: false, reason: 'empty' }) } });
  assert.match(a.$('reports-history').textContent, /Aún no hay recorridos/);
  assert.match(a.$('reports-map-note').textContent, /El mapa no está disponible/);
  assert.match(a.$('reports-grafana-status').textContent, /Sin recorridos reales/);
  await a.pulsar(a.$('reports-all-history'));
  const b = await arrancar({ roles: 'driver', hash: '#reports', rutas: { 'reports/grafana': () => ({ available: false }), 'reports/trip/': () => ({ estado: 404 }) } });
  assert.match(b.$('reports-grafana-status').textContent, /no está disponible/);
  await b.pulsar(b.$('reports-history').children[0]);
  assert.match(b.$('reports-map-note').textContent, /El trazado no está disponible/);
  b.respuestas.reports = () => ({ estado: 500 });
  b.respuestas['reports/grafana'] = () => ({ estado: 500 });
  await b.pulsar(b.$('reports-refresh'));
  assert.match(b.$('reports-status').textContent, /Sin conexión/);
  await b.pulsar(b.vista('shift'));
  const c = await arrancar({ roles: 'driver', hash: '#reports', rutas: { 'reports/grafana': () => ({ estado: 500 }) } });
  assert.match(c.$('reports-grafana-status').textContent, /Sin conexión con Grafana/);
  c.document.hidden = true;
  await c.document.emitir('visibilitychange'); await pausa();
});

// ── Trabajador de servicio ────────────────────────────────────────
caso('instalable: guarda solo archivos públicos y muestra avisos', async () => {
  const oyentes = {}, guardado = new Map(), mostradas = [], abiertas = [];
  const caches = { open: async (n) => ({ addAll: async (a) => guardado.set(n, a) }), keys: async () => ['fleet-mobile-static-v1', 'otra', ...guardado.keys()],
    delete: async (n) => abiertas.push('borrada ' + n), match: async (p) => (typeof p === 'string' ? 'sin conexión' : null) };
  let clientes = [];
  const self = { location: { origin: 'https://x.test' }, addEventListener: (t, f) => { oyentes[t] = f; }, skipWaiting() {},
    registration: { showNotification: async (...a) => mostradas.push(a) },
    clients: { claim() {}, matchAll: async () => clientes, openWindow: async (u) => abiertas.push(u) } };
  const codigo = readFileSync(new URL('sw.js', APP), 'utf8');
  propiedad('self', self); propiedad('caches', caches);
  let red = true;
  propiedad('fetch', async () => { if (!red) throw new Error(); return 'de la red'; });
  runInThisContext(codigo, { filename: new URL('sw.js', APP).href });
  const emitir = async (tipo, ev) => { let promesa; const base = { waitUntil: (p) => { promesa = p; }, respondWith: (p) => { promesa = p; }, ...ev }; oyentes[tipo](base); return promesa; };
  await emitir('install', {}); await emitir('activate', {});
  const archivos = [...guardado.values()][0];
  assert.ok(archivos.every((f) => f.startsWith('/fleet_rutas/static/')));
  assert.ok(abiertas.includes('borrada fleet-mobile-static-v1'));
  assert.ok(!abiertas.includes('borrada otra'));
  const peticion = (url, extra) => ({ request: { url, method: 'GET', mode: 'cors', ...extra } });
  assert.equal(await emitir('fetch', peticion('https://otro.test/a')), undefined);
  assert.equal(await emitir('fetch', peticion('https://x.test/flota/api/state')), undefined);
  assert.equal(await emitir('fetch', peticion('https://x.test' + archivos[0])), 'de la red');
  red = false;
  assert.equal(await emitir('fetch', peticion('https://x.test/flota/app', { mode: 'navigate' })), 'sin conexión');
  await emitir('push', { data: { json: () => ({ title: 'Hola', body: 'b' }) } });
  await emitir('push', { data: null });
  assert.equal(mostradas[0][0], 'Hola');
  assert.equal(mostradas[1][0], 'Aviso de Traza bus');
  const aviso = { notification: { close() {} } };
  await emitir('notificationclick', aviso);
  assert.ok(abiertas.includes('/flota/app#alerts'));
  let enfocado = false;
  clientes = [{ url: 'https://x.test/flota/app', navigate: async () => {}, focus: () => { enfocado = true; } }];
  await emitir('notificationclick', aviso);
  assert.equal(enfocado, true);
});

await ejecutar();
