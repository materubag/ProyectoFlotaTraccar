// Pruebas del panel, los tableros, el menú lateral y los campos propios.
// Uso desde la raíz:  node scripts/pruebas/prueba_panel.mjs
import assert from 'node:assert/strict';
import { acciones, falla, modulo, montar, rpc } from './apoyo/odoo.mjs';
import { crear, instalarDom, Elemento } from './apoyo/dom.mjs';
import { caso, ejecutar } from './apoyo/casos.mjs';

process.env.TZ = 'America/Guayaquil';
const { window, document, body } = instalarDom();
window.localStorage.setItem('fleet_theme_colors', JSON.stringify({ primary: '#111111' }));
globalThis.odoo = { csrf_token: 'T' };
const avisos = [];
globalThis.alert = (t) => avisos.push(t);
const intervalos = [];
globalThis.setInterval = (fn, ms) => { intervalos.push({ fn, ms }); return intervalos.length; };
globalThis.clearInterval = () => {};
globalThis.setTimeout = ((original) => (fn, ms) => (ms >= 1000 ? 0 : original(fn, ms)))(globalThis.setTimeout);
URL.createObjectURL = () => 'blob:x';
URL.revokeObjectURL = () => {};

await modulo('fleet_rutas/js/fleet_dashboard');
await modulo('fleet_rutas/js/fleet_ui_fields');
await modulo('fleet_rutas/js/theme_service');
await modulo('fleet_rutas/js/color_picker_field');
await modulo('fleet_rutas/js/plate_field');
await modulo('fleet_rutas/js/fleet_sidebar');
await modulo('fleet_reports/js/fleet_reports_widget');
const { FleetAnalytics } = await modulo('fleet_rutas/js/fleet_analytics');
const { QualityChart } = await modulo('fleet_rutas/js/quality_charts');
const { FleetSidebar } = await modulo('fleet_rutas/js/fleet_sidebar');
const registro = (grupo, clave) => globalThis.__registro.get(grupo).get(clave);
const Panel = registro('actions', 'fleet_rutas.dashboard');
const pausa = () => new Promise((r) => setImmediate(r));
const odooFecha = (d) => d.toISOString().slice(0, 19).replace('T', ' ');
const hace = (min) => odooFecha(new Date(Date.now() - min * 60000));

// ── Datos de ejemplo ──────────────────────────────────────────────
const viaje = (id, estado, extra) => ({ id, name: 'V' + id, ruta_id: [1, 'Centro'], vehicle_id: [7, 'Bus'], conductor_id: [3, 'Ana'],
  fecha_inicio: hace(id * 60), fecha_fin_estimada: hace(id * 60 - 30), fecha_inicio_real: hace(id * 60), fecha_fin_real: hace(id * 60 - 35),
  estado, simulado: false, distancia_real_km: 3, porcentaje_paradas_cumplidas: 90, tiene_desviacion: false, serie: false, ...extra });
const datos = {
  'fleet.recorrido': [viaje(1, 'en_curso'), viaje(2, 'completado'), viaje(3, 'con_incidencias'), viaje(4, 'programado')],
  'fleet.ruta': [{ id: 1, name: 'Centro', code: 'C1', estado: 'activa', origen: 'Ambato', destino: 'Huachi', distancia_estimada_km: 3 },
    { id: 2, name: 'Sur', code: 'S2', estado: 'suspendida', origen: 'Izamba', destino: 'Huachi', distancia_estimada_km: 4 }],
  'fleet.parada': [{ id: 1, name: 'P1', ruta_id: [1, 'Centro'], secuencia: 1, active: true, minutos_desde_salida: 0, tolerancia_min: 5 }],
  'fleet.vehicle': [{ id: 7, display_name: 'Bus 7', license_plate: 'ABC-1234', traccar_tracking_enabled: true, traccar_last_update: hace(1) }],
  'fleet.metricas.recorrido': [2, 3].map((id) => ({ recorrido_id: [id, 'V' + id], ruta_id: [1, 'Centro'], fecha_recorrido: hace(id * 60),
    pct_cumplimiento_ruta: 80, pct_puntualidad: 70, retraso_promedio_min: 2, pct_paradas_cumplidas: 90, pct_desviacion_ruta: 1,
    diferencia_distancia_km: 0.2, duracion_real_min: 35, frecuencia_incidencias: 1, integridad_gps_pct: 99,
    calidad_sync_disponible: true, deteccion_validada: true, exactitud_sincronizacion_pct: 100, tiempo_respuesta_ms: 20, distancia_real_km: 3 })),
  'fleet.incidencia': [{ id: 1, recorrido_id: [2, 'V2'], tipo: 'retraso', timestamp: hace(100), resuelta: false, severidad: 'media', validacion: 'pendiente' }],
  'fleet.traccar.sync': [{ id: 1, estado: 'exitoso', fecha_inicio: hace(2) }],
  'fleet.posicion.gps': [], 'fleet.cumplimiento.parada': [{ id: 1, recorrido_id: [1, 'V1'], parada_id: [1, 'P1'], cumplida: true, retraso_min: 1, puntual: true }],
};
function servidor(extra = {}) {
  const respuestas = Object.fromEntries(Object.entries(datos).map(([m, filas]) => [m + '.search_read', filas]));
  respuestas['fleet.posicion.gps.read_group'] = [];
  return rpc({ ...respuestas, ...extra });
}
function panel(extra = {}, props = {}) {
  const llamadas = servidor(extra), accion = acciones();
  const m = montar(Panel, props, { rpc: llamadas, action: accion, user: { isSystem: true } });
  return { ...m, llamadas, accion };
}

// ── Panel ─────────────────────────────────────────────────────────
caso('panel: carga los registros y programa la relectura', async () => {
  window.sessionStorage.clear();
  const p = panel();
  await p.ejecutar('mounted');
  await pausa(); await pausa();
  assert.equal(p.c.state.loading, false);
  assert.equal(p.c.state.trips.length, 4);
  assert.equal(intervalos.at(-1).ms, 5000);
  await intervalos.at(-1).fn();
  await p.ejecutar('willUnmount');
  assert.equal(p.c.disposed, true);
  await p.c.loadData();
});
caso('panel: lee en tandas de 200', async () => {
  const p = panel();
  const filas = Array.from({ length: 250 }, (_, id) => ({ id }));
  p.c.rpc = rpc({ '*': (_a, k) => filas.slice(k.offset, k.offset + k.limit) });
  assert.equal((await p.c.rows('x', ['id'])).length, 250);
});
caso('panel: conserva la última lectura si falla', async () => {
  const p = panel({ 'fleet.recorrido.search_read': falla() });
  await p.c.loadData();
  assert.match(p.c.state.error, /Se conserva la última lectura/);
  assert.equal(p.c.inFlight, false);
});
caso('panel: navegación entre pestañas y regreso', async () => {
  window.sessionStorage.clear();
  const accion = { context: { fleet_tab: 'rutas' } };
  const p = panel({ 'fleet.traccar.sync.get_traccar_web_url': 'http://t', 'fleet.traccar.sync.estado_conexion': { ok: true } }, { action: accion });
  assert.equal(p.c.state.tab, 'rutas');
  p.c.setTab('sync');
  await pausa(); await pausa();
  assert.equal(p.c.backLabel, 'Rutas y paradas');
  assert.equal(p.c.state.traccarUrl, 'http://t');
  assert.equal(p.c.traccarBlocked, true);
  assert.deepEqual(p.c.grafanaProps.backTitle, 'Volver a Rutas y paradas');
  p.c.grafanaProps.onBack();
  assert.equal(p.c.state.tab, 'rutas');
  assert.deepEqual(p.c.grafanaProps, {});
  p.c.goBack();
  assert.equal(accion.fleetNav.tab, 'rutas');
  p.c.assignRoute(1);
  assert.equal(p.c.state.assignRouteId, 1);
  p.c.selectTrip(2);
  assert.equal(p.c.state.tab, 'recorridos');
  assert.equal(window.eventos.at(-1)[1], 'recorridos');
  const vuelta = panel({}, { action: accion });
  assert.ok(vuelta.c.state.tab);
});
caso('panel: avisa si no obtiene la dirección o el estado de Traccar', async () => {
  const p = panel({ 'fleet.traccar.sync.get_traccar_web_url': falla('Sin URL'), 'fleet.traccar.sync.estado_conexion': falla() });
  await p.c.loadTraccarUrl();
  await p.c.loadConnection();
  assert.equal(p.c.state.traccarError, 'Sin URL');
  assert.equal(p.c.state.connectionError, 'No se pudo consultar la conexión GPS.');
});
caso('panel: resumen con tarjetas, rutas e incidencias', async () => {
  const p = panel();
  await p.c.loadData();
  const b = p.c.board;
  assert.equal(b.cards.length, 8);
  assert.equal(b.quality.length, 4);
  assert.equal(b.pendingTotal, 1);
  assert.equal(b.rows.length, 12);
  assert.ok(b.routes.length >= 1);
  p.c.state.period = '7';
  p.c.state.routeFilter = '1';
  assert.ok(p.c.board.cards[0].change !== undefined);
  p.c.state.routeFilter = '99';
  assert.equal(p.c.board.cards.at(-1).detail, 'Frecuencia sin muestra');
});
caso('panel: textos de estado, origen y fechas', async () => {
  const p = panel();
  await p.c.loadData();
  assert.equal(p.c.badge('completado'), 'pill gn');
  assert.equal(p.c.badge('error'), 'pill rd');
  assert.equal(p.c.badge('x'), 'pill am');
  assert.equal(p.c.origin({ simulado: true }), 'Simulado');
  assert.equal(p.c.stamp(false), '—');
  assert.equal(p.c.status('x'), 'x');
  assert.equal(p.c.type('x'), 'x');
  assert.equal(p.c.stale({}), true);
  assert.equal(p.c.stale(datos['fleet.vehicle'][0]), false);
  assert.equal(p.c.vehicleLabel([7, 'x']), 'Bus 7');
  assert.equal(p.c.show(null), 'Sin muestra');
  assert.equal(p.c.routeState('activa'), 'Activa');
  assert.equal(p.c.routeState('otra'), 'otra');
  for (const clave of ['sin_senal', 'lenta', 'eliminado', 'otro']) p.c.gpsProblem({ problem: clave, interval: 60 });
});
caso('panel: búsqueda, selección y cambios de ruta', async () => {
  const p = panel();
  await p.c.loadData();
  p.c.state.routeSearch = 'izamba';
  assert.deepEqual(p.c.listedRoutes.map((r) => r.id), [2]);
  p.c.state.routeSearch = '';
  p.c.selectRoute(1);
  assert.equal(p.c.routeStops.length, 1);
  assert.equal(p.c.programmingForRoute(1).length, 2);
  assert.equal(p.c.activeTrip.id, 1);
  await p.c.loadData();
  assert.equal(p.c.activeControls.length, 1);
  assert.equal(p.c.latestSync.id, 1);
  await p.c.updateRoute({ publicada_app: true }, 'Publicada.');
  assert.equal(p.c.state.routeMessage, 'Publicada.');
  p.c.rpc = servidor({ 'fleet.ruta.write': falla('Sin permiso') });
  await p.c.updateRoute({}, 'x');
  assert.equal(p.c.state.routeMessage, 'Sin permiso');
  p.c.openRouteForm();
  p.c.openNewRoute(); p.c.openEditRoute(); p.c.openRoutePath();
  assert.deepEqual(window.location.destinos.slice(-3), ['/fleet_rutas/rutas/nueva', '/fleet_rutas/rutas/nueva?route_id=1', '/fleet_rutas/trazado/1']);
});
caso('panel: sin rutas no intenta abrir ni exportar', async () => {
  const p = panel();
  const antes = window.location.destinos.length;
  p.c.openEditRoute(); p.c.openRoutePath();
  await p.c.exportRoute();
  await p.c.updateRoute({}, 'x');
  assert.equal(window.location.destinos.length, antes);
  assert.deepEqual(p.c.routeStops, []);
  assert.deepEqual(p.c.activeControls, []);
});
caso('panel: sincronizar informa el resultado', async () => {
  for (const [extra, texto] of [
    [{ '*': { errores: 0 } }, 'Sincronización terminada.'],
    [{ 'fleet.traccar.sync.sincronizar_dispositivos': { errores: 1 }, '*': { errores: 0 } }, 'Sincronización con errores. Consulta el registro.'],
    [{ 'fleet.traccar.sync.sincronizar_dispositivos': falla() }, 'No se pudo sincronizar. Revisa la conexión y los permisos.']]) {
    const p = panel(extra);
    await p.c.triggerSync();
    assert.equal(p.c.state.syncMessage, texto);
    p.c.state.syncBusy = true;
    await p.c.triggerSync();
  }
});
caso('panel: accesos a tablas y reportes', () => {
  const p = panel();
  for (const tab of ['monitoreo', 'asignaciones', 'rutas', 'sync']) {
    p.c.state.tab = tab;
    assert.ok(p.c.recordsLabel);
    p.c.openRecords();
  }
  assert.equal(p.accion.hechas.length, 4);
  p.c.state.tab = 'panel';
  assert.equal(p.c.analysisOpen, false);
  assert.ok(p.c.GrafanaDashboard);
});
caso('panel: descarga el resumen en PDF y explica el fallo', async () => {
  const p = panel();
  await p.c.loadData();
  let enviado;
  globalThis.fetch = async (url, o) => { enviado = o.body; return { ok: true, headers: new Map([['content-type', 'application/pdf']]), blob: async () => ({}) }; };
  await p.c.exportSummary();
  assert.equal(p.c.state.exportError, '');
  assert.ok(JSON.parse(enviado.get('payload')));
  globalThis.fetch = async () => ({ ok: false, headers: new Map() });
  await p.c.exportSummary();
  assert.match(p.c.state.exportError, /No se pudo descargar/);
  p.c.state.exporting = true;
  await p.c.exportSummary();
});
caso('panel: exportar una ruta', async () => {
  const p = panel();
  await p.c.loadData();
  globalThis.fetch = async () => ({ ok: false });
  await p.c.exportRoute();
  assert.equal(avisos.at(-1), 'No se pudo exportar la ruta.');
  globalThis.fetch = async () => ({ ok: true, blob: async () => ({}), headers: new Map([['Content-Disposition', 'attachment; filename="r.json"']]) });
  await p.c.exportRoute();
});
caso('panel: importar una ruta con cada respuesta posible', async () => {
  const p = panel();
  const archivo = (texto = '{}') => ({ target: { files: [{ text: async () => texto }], value: 'x' } });
  await p.c.importRouteFile({ target: { files: [] } });
  const respuestas = [
    [{ ok: true, json: async () => ({ route_code: 'R9', schedules_created: 2, schedules_skipped: ['Z'] }) }, /Ruta importada como R9/],
    [{ ok: false, json: async () => ({ message: 'Ruta repetida' }) }, /Ruta repetida/],
    [{ ok: true, json: async () => { throw new Error(); } }, /no pudo procesar/]];
  for (const [respuesta, texto] of respuestas) {
    globalThis.fetch = async () => respuesta;
    const ev = archivo();
    await p.c.importRouteFile(ev);
    assert.match(avisos.at(-1), texto);
    assert.equal(ev.target.value, '');
  }
  globalThis.fetch = async () => { throw new Error(); };
  await p.c.importRouteFile(archivo());
  assert.match(avisos.at(-1), /No se pudo leer/);
  p.c.openRouteImport();
});

// ── Tableros de análisis ──────────────────────────────────────────
async function tableros(seccion = 'rutas') {
  const p = panel();
  p.c.state.tab = 'panel';
  await p.c.setSection(seccion);
  await pausa();
  const m = montar(FleetAnalytics, { section: seccion, data: p.c.state.analysis }, {});
  return { ...m, datos: p.c.state.analysis, panel: p };
}
caso('tableros: cada sección calcula sus gráficos', async () => {
  window.sessionStorage.clear();
  for (const seccion of ['rutas', 'incidencias', 'paradas', 'calidad']) {
    const t = await tableros(seccion);
    const a = t.c.analysis;
    assert.ok(a.charts.length > 0, seccion);
    assert.equal(t.c.analysis, a, 'se reutiliza mientras nada cambie');
    assert.ok(t.c.pageLabel);
    assert.ok(typeof t.c.hasGoals === 'boolean');
    assert.ok(t.c.defs.length >= 0);
    assert.ok(t.c.context.length > 0);
    await t.ejecutar('willUpdateProps', { section: 'incidencias' });
  }
});
caso('tableros: filtros dependientes', async () => {
  window.sessionStorage.clear();
  const { c } = await tableros();
  c.change('period', '7');
  c.change('year', '2030');
  assert.equal(c.state.period, '');
  c.change('month', '01');
  c.change('day', '2030-01-07');
  c.change('year', '');
  assert.equal(c.state.day, '');
  assert.match(c.calendarLabel, /Todos los años/);
  c.change('period', '30');
  assert.equal(c.calendarLabel, 'Últimos 30 días');
  c.change('route', '1');
  assert.equal(c.routeName, 'Centro');
  c.change('vehicle', '7');
  assert.equal(c.vehicleName, 'ABC-1234');
  c.state.trip = '2';
  assert.match(c.tripName, /Recorrido: Centro/);
  c.change('tab', 'paradas');
  c.state.stop = '1';
  assert.equal(c.stopName, 'Parada: P1');
  c.state.incident = 'retraso'; c.state.tripState = 'con_incidencias'; c.state.goalFilter = 'met';
  assert.ok(c.filterCount >= 5);
  assert.match(c.context, /con incidencias/);
  assert.ok(c.years.length >= 1);
  assert.ok(c.days.length >= 1);
  c.reset();
  assert.equal(c.filterCount, 0);
});
caso('tableros: seleccionar en un gráfico filtra y volver a pulsar limpia', async () => {
  window.sessionStorage.clear();
  const { c } = await tableros();
  c.select('route', '1'); assert.equal(c.state.route, '1');
  c.select('route', '1'); assert.equal(c.state.route, '');
  c.select('month', '2030-03'); assert.deepEqual([c.state.year, c.state.month], ['2030', '03']);
  c.select('month', '2030-03'); assert.equal(c.state.month, '');
  c.select('vehicleRoute', { vehicle: '7', route: '1' }); assert.equal(c.state.vehicle, '7');
  c.select('vehicleRoute', { vehicle: '7', route: '1' }); assert.equal(c.state.vehicle, '');
});
caso('tableros: metas válidas e inválidas', async () => {
  const { c } = await tableros();
  const def = c.defs[0], anterior = c.state.goals[def.field];
  for (const valor of ['', 'abc', '-1', '999999']) {
    const ev = { target: { value: valor } };
    c.setGoal(def, ev);
    assert.equal(ev.target.value, anterior);
  }
  c.setGoal(def, { target: { value: '55' } });
  assert.equal(c.state.goals[def.field], 55);
  c.resetGoals();
  assert.equal(c.state.goals[def.field], anterior);
  assert.equal(c.incidentLabel('x'), 'x');
  assert.equal(c.format(null), 'Sin muestra');
  assert.equal(c.spark({ spark: [null] }), '');
  assert.match(c.spark({ spark: [1, null, 3, 4] }), /^M/);
});
caso('tableros: exporta a PDF y avisa si falla', async () => {
  const { c } = await tableros('calidad');
  globalThis.fetch = async () => ({ ok: true, headers: new Map([['content-type', 'application/pdf']]), blob: async () => ({}) });
  await c.exportPdf();
  assert.equal(c.state.error, '');
  globalThis.fetch = async () => ({ ok: false, headers: new Map() });
  await c.exportPdf();
  assert.match(c.state.error, /No se pudo descargar/);
  c.state.busy = true;
  await c.exportPdf();
});
caso('tableros: gráfico individual, ampliación y recorte de series largas', () => {
  const Grafico = FleetAnalytics.components.AnalysisChart;
  const abiertos = [], elegidos = [];
  let cerrar;
  const dialogo = { add: (Modal, props, opciones) => { abiertos.push({ Modal, props, opciones }); cerrar = () => opciones.onClose(); return cerrar; } };
  const filas = (n) => Array.from({ length: n }, (_, i) => ({ key: 'k' + i, label: 'L' + i, value: i % 7 ? i : null, cells: Array(10).fill({}) }));
  const g = montar(Grafico, { chart: { id: 'a', kind: 'bar', title: 'T', rows: filas(50), target: 30, dimension: 'route', unit: '%' },
    select: (...a) => elegidos.push(a) }, { dialog: dialogo });
  assert.equal(g.c.chart.rows.length, 12);
  assert.ok(g.c.plot.points.length === 12 && g.c.plot.target !== null);
  g.c.choose({ key: 'k1' });
  g.c.key({ key: 'Enter', preventDefault() {} }, { key: 'k2', filterKey: 'f2' });
  g.c.key({ key: 'a' }, {});
  assert.deepEqual(elegidos, [['route', 'k1'], ['route', 'f2']]);
  g.refs.zoomTrigger.el = new Elemento('button');
  crear(body, 'div').append(g.refs.zoomTrigger.el);
  g.c.zoom(); g.c.zoom();
  assert.equal(abiertos.length, 1);
  abiertos[0].props.select('route', 'k3');
  assert.equal(g.refs.zoomTrigger.el.enfocado, 1);
  g.ejecutar('willUpdateProps', { chart: g.c.props.chart });
  g.ejecutar('willUnmount');
  for (const kind of ['scatter', 'line', 'columns', 'stacked']) {
    g.c.props = { chart: { id: kind, kind, rows: filas(700) } };
    assert.ok(g.c.chart.rows.length < 700);
  }
  g.c.props = { chart: { id: 'h', kind: 'heatmap', columns: Array(10).fill('c'), rows: filas(3) } };
  assert.equal(g.c.chart.columns.length, 8);
  g.c.props = { chart: { id: 'd', kind: 'donut', rows: [{ key: 'a', value: 3 }, { key: 'b', value: 1 }] } };
  assert.equal(g.c.donut.total, 4);
  g.c.props = { chart: { id: 'v', kind: 'donut', rows: [{ key: 'a', value: 0 }] } };
  assert.equal(g.c.donut.rows[0].share, 0);
  for (const better of [1, -1]) {
    g.c.props = { chart: { id: 'g', kind: 'gauge', max: 100, target: better === 1 ? 90 : 0, better, rows: [{ value: 50 }] } };
    assert.ok(g.c.gauge.bands.length >= 1);
  }
  const Modal = abiertos[0].Modal;
  let cerrado = 0;
  const m = montar(Modal, { source: { chart: { title: 'T' } }, close: () => { cerrado += 1; } }, {});
  const shell = new Elemento('div');
  const ventana = crear(shell, 'div', { role: 'dialog' });
  crear(ventana, 'button', { class: 'analytics_modal_close' });
  m.refs.shell.el = shell;
  m.ejecutar('mounted');
  assert.equal(ventana.getAttribute('aria-modal'), 'true');
  const fondo = new Elemento('div', { class: 'modal' });
  m.c.onBackdrop({ target: fondo });
  m.c.onBackdrop({ target: shell });
  assert.equal(cerrado, 1);
});
caso('gráficos de calidad: barras apiladas y ejes', () => {
  const elegidos = [];
  const q = (chart) => montar(QualityChart, { chart, select: (...a) => elegidos.push(a) }).c;
  const apilado = q({ id: 'x', kind: 'stacked', series: [{ key: 'a' }, { key: 'b' }], rows: [{ values: [2, 2] }, { values: [0, 0] }] });
  assert.equal(apilado.stack.max, 4);
  assert.equal(apilado.stack.rows[0].parts[0].width, 50);
  assert.equal(apilado.format(undefined), 'Sin muestra');
  for (const kind of ['columns', 'combo', 'multiline', 'scatter']) {
    const p = q({ id: kind === 'scatter' ? 'route_scatter' : kind, kind, unit: '%', yLabel: 'Puntualidad %', series: [{ key: 'a' }, { key: 'b' }],
      rows: Array.from({ length: 12 }, (_, i) => ({ label: 'r' + i, x: i, y: 50 + i, values: [i, i % 3 ? i * 2 : null], size: i })) }).plot;
    assert.equal(p.rows.length, 12);
    assert.equal(p.yTicks.length, 3);
  }
  assert.equal(q({ id: 'u', kind: 'multiline', series: [], rows: [{ values: [], label: 'a' }] }).plot.rows.length, 1);
  assert.equal(q({ id: 's', kind: 'scatter', rows: [] }).plot.rows.length, 0);
  const c = q({ id: 'vehicle_route', dimension: 'route' });
  c.chooseCell({ key: 'v' }, { key: 'r' });
  c.key({ key: ' ', preventDefault() {} }, { key: 'k' });
  c.key({ key: 'x' }, {});
  const d = q({ id: 'otro' });
  d.chooseCell({ key: 'k', dimension: 'day' }, {});
  d.choose({ key: 'sin' });
  assert.deepEqual(elegidos, [['vehicleRoute', { vehicle: 'v', route: 'r' }], ['route', 'k'], ['day', 'k']]);
});

// ── Menú lateral ──────────────────────────────────────────────────
const hoja = (id, xmlid, actionID) => ({ id, xmlid, actionID, childrenTree: [] });
const arbol = [hoja(1, 'fleet_rutas.menu_fleet_rutas_dashboard', 11), hoja(2, 'fleet_rutas.menu_tb_rutas', 12),
  { id: 3, xmlid: 'fleet.fleet_configuration', childrenTree: [{ id: 4, childrenTree: [hoja(5, 'fleet_rutas.menu_tb_cuentas', 15)] }] }];
function menu() {
  const elegidos = [];
  const menus = { getCurrentApp: () => ({ id: 9, xmlid: 'fleet.menu_root' }), getMenuAsTree: () => ({ childrenTree: arbol }),
    selectMenu: async (m) => elegidos.push(m.id) };
  const controlador = { currentController: { action: { id: 12 } } };
  globalThis.__odoo.servicios = { menu: menus };
  const c = new FleetSidebar();
  c.env = { bus: {}, services: { action: controlador } };
  globalThis.__odoo.ganchos = [];
  c.setup();
  const ganchos = globalThis.__odoo.ganchos;
  const correr = (tipo) => ganchos.filter((g) => g.tipo === tipo).forEach((g) => g.fn());
  return { c, ganchos, correr, controlador, elegidos, menus };
}
caso('menú: marca la sección de la pantalla actual', () => {
  const navbar = crear(body, 'nav', { class: 'o_main_navbar' });
  window.ResizeObserver = class { observe() {} disconnect() {} };
  globalThis.ResizeObserver = window.ResizeObserver;
  const m = menu();
  m.correr('mounted');
  assert.equal(m.c.state.active, 2);
  assert.equal(body.classList.contains('o_trazabus'), true);
  assert.equal(body.style.getPropertyValue('--tb-top'), '46px');
  window.dispatchEvent(new CustomEvent('fleet-tab-changed', { detail: 'cuentas' }));
  assert.equal(m.c.state.active, 5);
  assert.equal(m.c.groupActive(arbol[2]), true);
  m.controlador.currentController.action = { id: 99, context: { fleet_tab: 'panel' } };
  m.ganchos.filter((g) => g.tipo === 'bus').forEach((g) => g.fn());
  assert.equal(m.c.state.active, 1);
  assert.equal(m.c.icon(arbol[0]), 'fa fa-bar-chart');
  assert.equal(m.c.icon({ xmlid: 'x' }), 'fa fa-circle-o');
  m.correr('patched');
  m.correr('willUnmount');
  assert.equal(body.classList.contains('o_trazabus'), false);
  navbar.remove();
});
caso('menú: se contrae en escritorio y recuerda la preferencia', async () => {
  window.localStorage.clear();
  const m = menu();
  assert.equal(m.c.isOpen, true);
  m.c.toggle();
  assert.equal(window.localStorage.getItem('traza_menu'), '0');
  assert.equal(m.c.groupVisible(arbol[2]), false);
  m.c.toggleGroup(arbol[2]);
  assert.equal(m.c.groupVisible(arbol[2]), true);
  await m.c.select(arbol[1]);
  assert.deepEqual(m.elegidos, [2]);
});
caso('menú: en el móvil se abre, atrapa el foco y se cierra con Escape', () => {
  const m = menu();
  m.correr('mounted');
  const lateral = crear(body, 'div', { class: 'tb_sidebar' });
  const abrir = crear(body, 'button', { class: 'tb_toggle' });
  const otro = crear(lateral, 'button');
  m.c.handleKey({ key: 'Escape' });
  m.c.state.mobile = true;
  m.c.toggle();
  assert.equal(m.c.isOpen, true);
  abrir.focus();
  m.c.handleKey({ key: 'Tab', shiftKey: false, preventDefault() {} });
  assert.ok(otro.enfocado + abrir.enfocado >= 2);
  m.c.handleKey({ key: 'Tab', shiftKey: true, preventDefault() {} });
  m.c.handleKey({ key: 'Escape', preventDefault() {} });
  assert.equal(m.c.isOpen, false);
  lateral.remove(); abrir.remove();
});

// ── Tema, colores, campos y Grafana ───────────────────────────────
caso('tema: aplica los colores y conserva los no indicados', async () => {
  const { applyGlobalTheme } = await modulo('fleet_rutas/js/theme_service');
  applyGlobalTheme(null);
  const contenedor = crear(body, 'div', { class: 'o_uta' });
  applyGlobalTheme({ primary: '#123456', primary_soft: '#eeeeee', background: '#ffffff', card: '#fafafa', text: '#222222', sidebar: '#333333', muted: '#444444' });
  const raiz = document.documentElement.style;
  assert.equal(raiz.getPropertyValue('--bl'), '#123456');
  assert.equal(contenedor.style.getPropertyValue('--tx'), '#222222');
  applyGlobalTheme({ fleet_color_primary_hover: '#000000' });
  assert.match(document.getElementById('uta-theme-dynamic-styles').textContent, /#333333/);
  contenedor.remove();
});
caso('tema: el servicio lee del servidor y guarda en el navegador', async () => {
  const servicio = registro('services', 'fleet_theme');
  const api = await servicio.start({}, { rpc: async () => ({ primary: '#abcdef' }) });
  assert.match(window.localStorage.getItem('fleet_theme_colors'), /abcdef/);
  api.apply({ primary: '#fedcba' });
  assert.match(window.localStorage.getItem('fleet_theme_colors'), /fedcba/);
  const aviso = console.warn;
  console.warn = () => {};
  await servicio.start({}, { rpc: async () => { throw new Error(); } });
  console.warn = aviso;
});
caso('campo de color: vista previa, guardado y validación', () => {
  const Campo = registro('fields', 'fleet_color_picker');
  const guardados = [];
  for (const sufijo of ['primary', 'primary_hover', 'primary_soft', 'background', 'card', 'text', 'sidebar', 'muted', 'otro']) {
    const m = montar(Campo, { name: 'fleet_color_' + sufijo, value: '', update: (v) => guardados.push(v) });
    m.c.onColorInput({ target: { value: '#101010' } });
    m.c.onColorChange({ target: { value: '#202020' } });
    m.c.onHexChange({ target: { value: ' 303030 ' } });
    m.c.onHexChange({ target: { value: '' } });
    m.c.onHexChange({ target: { value: '#12' } });
    m.ejecutar('willUpdateProps', { value: '' });
    assert.equal(m.c.state.color, '#714b67');
    assert.equal(m.c.isReadonly, false);
  }
  assert.equal(guardados.length, 18);
  assert.equal(montar(Campo, { readonly: true }).c.isReadonly, true);
});
caso('campos: origen del dato y vista previa de la ruta', () => {
  const Origen = registro('fields', 'fleet_data_origin');
  let valor;
  const o = montar(Origen, { update: (v) => { valor = v; } }).c;
  o.change({ target: { value: 'simulado' } });
  assert.equal(valor, true);
  const Vista = registro('view_widgets', 'fleet_route_preview');
  const v = montar(Vista, { record: { data: { parada_ids: { records: [{ data: { latitud: -1.2, longitud: -78.6, name: '<b>' } }, { data: {} }] } } } }).c;
  assert.match(v.document, /\\u003cb>/);
  document.documentElement.style.setProperty('--bl', 'rojo');
  assert.match(montar(Vista, { record: { data: {} } }).c.document, /#714b67/);
});
caso('campo de placa: corrige cada pulsación', () => {
  const Placa = registro('fields', 'fleet_placa');
  const m = montar(Placa, {});
  const efecto = m.ganchos.find((g) => g.tipo === 'effect');
  assert.deepEqual(efecto.dependencias(), [null]);
  assert.equal(efecto.fn(null), undefined);
  const campo = new Elemento('input');
  const soltar = efecto.fn(campo);
  campo.value = 'abc'; campo.selectionStart = 3;
  campo.emitir('input', { inputType: 'insertText' });
  assert.equal(campo.value, 'ABC-');
  assert.equal(campo.selectionStart, 4);
  campo.value = 'ABC'; campo.emitir('input', { inputType: 'deleteContentBackward' });
  assert.equal(campo.value, 'ABC');
  soltar();
  assert.equal(campo.oyentes.get('input').size, 0);
});
caso('Grafana: configura la vista, cambia el rango y muestra los fallos', async () => {
  const Grafana = registro('actions', 'fleet_reports.grafana_dashboard');
  const llamadas = rpc({ '*': { base_url: 'http://g/', dashboard_uid: 'u', refresh_interval: 15, time_from: 'now-1h' } });
  const m = montar(Grafana, {}, { rpc: llamadas });
  assert.equal(m.c.lastRefreshLabel, '—');
  await m.ejecutar('mounted'); await pausa();
  assert.match(m.c.state.iframeUrl, /^http:\/\/g\/d\/u\/.*from=now-1h.*refresh=15s/);
  m.c.onTimeRangeChange({ target: { value: 'now-7d' } });
  assert.match(m.c.state.iframeUrl, /now-7d/);
  m.c.onManualRefresh();
  m.refs.grafanaIframe.el = new Elemento('iframe');
  m.c.onManualRefresh();
  assert.match(m.c.state.iframeUrl, /_reload=/);
  m.c.onToggleFullscreen(); assert.equal(m.c.state.isFullscreen, true);
  m.c.onOpenGrafana(); assert.equal(window.eventos.at(-1)[0], 'open');
  m.c.onIframeLoad(); assert.notEqual(m.c.lastRefreshLabel, '—');
  m.c.onIframeError(); assert.equal(m.c.state.error, true);
  m.c.onManualRefresh(); await pausa();
  assert.equal(m.c.state.error, false);
  const error = console.error; console.error = () => {};
  const f = montar(Grafana, {}, { rpc: rpc({ '*': falla('caído') }) });
  await f.c._init();
  console.error = error;
  assert.equal(f.c.state.errorMsg, 'caído');
  await f.ejecutar('willUnmount');
  await f.c._init();
});

await ejecutar();
