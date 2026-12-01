// Capturas de la interfaz con Chrome/Edge en modo headless (protocolo DevTools). Sin dependencias.
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [salida] = process.argv.slice(2);
const BASE = 'http://localhost:8099';
const SOLO_APP = process.env.UI_SOLO_APP === '1';
const clave = process.env.UI_PASSWORD;
mkdirSync(salida, { recursive: true });
const navegador = ['C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(existsSync);
const proceso = spawn(navegador, ['--headless=new', '--remote-debugging-port=9333', '--no-first-run',
  '--hide-scrollbars', `--user-data-dir=${mkdtempSync(join(tmpdir(), 'ui-'))}`, 'about:blank'], { stdio: 'ignore' });
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

let destino;
for (let i = 0; i < 50 && !destino; i++) {
  await dormir(300);
  try {
    destino = (await (await fetch('http://127.0.0.1:9333/json/list')).json()).find((t) => t.type === 'page');
  } catch { /* el navegador aún arranca */ }
}
const ws = new WebSocket(destino.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r, { once: true }));
let n = 0;
const pendientes = new Map();
const errores = [];
let actual = '';
ws.addEventListener('message', ({ data }) => {
  const m = JSON.parse(data);
  if (m.method === 'Runtime.exceptionThrown') {
    errores.push({ pantalla: actual, error: m.params.exceptionDetails.exception?.description?.slice(0, 200) });
  }
  if (m.id) { pendientes.get(m.id)(m); pendientes.delete(m.id); }
});
const cdp = (method, params = {}) => new Promise((resolve, reject) => {
  // Una orden sin respuesta no debe dejar el recorrido colgado.
  setTimeout(() => reject(new Error(`Sin respuesta del navegador: ${method} en ${actual}`)), 90000).unref();
  pendientes.set(++n, (m) => (m.error ? reject(new Error(m.error.message)) : resolve(m.result)));
  ws.send(JSON.stringify({ id: n, method, params }));
});
const js = async (expression) => (await cdp('Runtime.evaluate',
  { expression, awaitPromise: true, returnByValue: true })).result.value;
const tamano = (width, height, mobile = false) => cdp('Emulation.setDeviceMetricsOverride',
  { width, height, deviceScaleFactor: 1, mobile });
const ir = async (ruta, espera = 5000) => { await cdp('Page.navigate', { url: BASE + ruta }); await dormir(espera); };
const clic = async (selector, texto = '', espera = 4000) => {
  const ok = await js(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(selector)})]
    .find((x) => x.textContent.trim().includes(${JSON.stringify(texto)})); if (e) e.click(); return !!e; })()`);
  if (!ok) errores.push({ pantalla: actual, error: `No se encontró ${selector} ${texto}` });
  await dormir(espera);
};
// Abre el grupo Configuración del menú lateral.
const expandir = async () => {
  await js(`(() => { const g = [...document.querySelectorAll('.tb_group')].find((x) => x.textContent.includes('Configuración')); if (g && g.getAttribute('aria-expanded') !== 'true') g.click(); })()`);
  await dormir(800);
};
const hechas = [];
const foto = async (nombre) => {
  actual = nombre;
  const { data } = await cdp('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(salida, nombre + '.png'), Buffer.from(data, 'base64'));
  hechas.push(nombre);
};
// Comprueba una condición de la pantalla y anota el fallo.
const app = async (codigo, caso) => { if (!await js(codigo)) errores.push({ pantalla: actual, error: caso }); };
const entrar = async (login) => {
  await cdp('Network.clearBrowserCookies');
  await ir('/web/login', 3000);
  const uid = await js(`fetch('/web/session/authenticate', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({jsonrpc: '2.0', params: {db: 'ui_capturas', login: ${JSON.stringify(login)},
    password: ${JSON.stringify(clave)}}})}).then((r) => r.json()).then((r) => r.result && r.result.uid)`);
  if (!uid) throw new Error('No se pudo iniciar sesión con ' + login);
};

// Reportes de la app: indicadores, gráficos, Grafana y mapa con la librería local verificada.
const reportes = async (nombre) => {
  await clic('.bottom-nav [data-view="reports"]', '', 8000); await foto(nombre);
  await app(`document.querySelectorAll('#reports-kpis .report-kpi').length === 7
    && document.querySelectorAll('#reports-charts article').length === 5`, 'Reportes sin indicadores o gráficos');
  await app(`!!window.L && !!document.querySelector('#reports-map .leaflet-pane')`, 'El mapa de reportes no carga');
  await app(`/Grafana · actualizado|Sin recorridos reales/.test(document.getElementById('reports-grafana-status').textContent)`,
    'Grafana no respondió');
  await app(`document.documentElement.scrollWidth <= innerWidth`, 'Reportes desborda en el teléfono');
};

try {
  await cdp('Page.enable'); await cdp('Runtime.enable'); await cdp('Network.enable');
  await tamano(1440, 900);
  if (!SOLO_APP) {
  await entrar('ui_admin');
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 12000);
  await clic('.tb_nav_item', 'Indicadores'); await dormir(5000); await foto('01_panel');
  // Panel completo en una ventana alta, y con el detalle de fórmulas abierto.
  await tamano(1440, 2500); await dormir(5000); await foto('01b_panel_completo');
  if (await js(`!!document.querySelector('.fleet_formulas summary')`)) {
    await clic('.fleet_formulas summary', 'Fórmula', 1500); await foto('01c_panel_formulas');
    await js(`(() => { const s = [...document.querySelectorAll('.fleet_filters select')][2]; s.value = 'real'; s.dispatchEvent(new Event('change')); })()`);
    await dormir(2000); await foto('01d_panel_reales');
    await js(`(() => { const s = [...document.querySelectorAll('.fleet_filters select')][2]; s.value = 'simulado'; s.dispatchEvent(new Event('change')); })()`);
  }
  await tamano(1440, 900);
  for (const [nombre, pestana] of [['02_monitoreo', 'Monitoreo GPS'], ['03_recorridos', 'Historial']]) {
    await clic('.tb_nav_item', pestana, 7000); await foto(nombre);
  if (nombre === '02_monitoreo') {
    const marco = (codigo) => js(`(() => { const d = document.querySelector('.fleet_monitor_frame').contentDocument; ${codigo} })()`);
    if (!await marco(`const b = d.querySelector('#vehicles button'); b?.click(); return !!b;`)) {
      errores.push({ pantalla: actual, error: 'El monitoreo no lista vehículos' });
    }
    await dormir(2500); await foto('02b_monitoreo_detalle');
    await marco(`const s = d.getElementById('route'); if (s.options.length > 1) { s.selectedIndex = 1; s.dispatchEvent(new Event('change')); }`);
    await dormir(3000); await foto('02c_monitoreo_vista_previa');
  }
  }
  // Se abre el primer recorrido con incidencias, que es el que tiene contenido.
await clic('.th_item', 'Con incidencias', 8000); await foto('04_historial_detalle');
await tamano(1440, 2600); await dormir(5000); await foto('04b_historial_completo');
await clic('.th_indicators button', 'Recalcular', 6000);
if (!await js(`document.querySelector('.th_indicators')?.textContent.includes('Indicadores actualizados')`)) {
  errores.push({ pantalla: actual, error: 'No se recalcularon los indicadores' });
}
await foto('04c_historial_indicadores');
await tamano(1440, 900);
await clic('.th_switch button', 'Repetición', 7000); await foto('05_historial_repeticion');
await js(`(() => { const s = [...document.querySelectorAll('.th_filters select')][2]; s.value = 'cancelado'; s.dispatchEvent(new Event('change')); })()`);
await dormir(1500); await foto('05b_historial_filtrado');
await clic('.th_filters button', 'Limpiar filtros', 2000);
if (await js(`document.querySelectorAll('.th_item').length === 0`)) errores.push({ pantalla: actual, error: 'Limpiar filtros no devolvió la lista' });
  await clic('.tb_nav_item', 'Rutas y paradas'); await foto('06_rutas');
  const interruptor = `document.querySelector('.fleet_route_settings input[name="publicada"]')`;
  const previo = await js(`${interruptor}?.checked`);
  await js(`${interruptor}?.click()`); await dormir(5000); await foto('06_rutas_publicada');
  if (await js(`${interruptor}?.checked`) === previo) errores.push({ pantalla: actual, error: 'No cambió la visibilidad en la app' });
  await js(`${interruptor}?.click()`); await dormir(5000);
  // Una ruta que no está activa no ofrece programar; se continúa con una activa.
  const inactiva = await js(`(() => { const b = [...document.querySelectorAll('.fleet_route_item')].find((x) => x.querySelector('.pill.am'));
    b?.click(); return !!b; })()`);
  if (inactiva) {
    await dormir(1500);
    if (!await js(`document.querySelector('.fleet_route_program').disabled`)) errores.push({ pantalla: actual, error: 'Permite programar una ruta inactiva' });
    await foto('06_rutas_inactiva');
  }
  await js(`[...document.querySelectorAll('.fleet_route_item')].find((x) => !x.querySelector('.pill.am'))?.click()`);
  await dormir(1500);
  await clic('.fleet_route_summary_actions button', 'Programar recorrido', 4000); await foto('07_asignacion_desde_ruta');
  // Flujo completo en la copia: guardar, rechazar el cruce, modificar y anular.
  const elegir = (nombre, indice) => js(`(() => { const s = document.querySelector('.as select[name="${nombre}"]');
    if (s.options.length <= ${indice}) return false; s.selectedIndex = ${indice}; s.dispatchEvent(new Event('change')); return true; })()`);
  const salida = (horas) => js(`(() => { const i = document.querySelector('.as input[name="salida"]');
    const d = new Date(Date.now() + ${horas} * 3600000 - new Date().getTimezoneOffset() * 60000);
    i.value = d.toISOString().slice(0, 16); i.dispatchEvent(new Event('change')); })()`);
  const exigir = async (condicion, caso) => { if (!await js(condicion)) errores.push({ pantalla: 'asignaciones', error: caso }); };
  await elegir('vehiculo', 1); await elegir('conductor', 1); await salida(48); await dormir(800);
  await exigir(`!document.querySelector('.as button[type="submit"]').disabled`, 'La asignación válida está bloqueada');
  await clic('.as button[type="submit"]', 'Guardar', 6000); await foto('07b_asignacion_guardada');
  await exigir(`document.querySelector('.as_message')?.textContent.includes('guardado')`, 'No confirmó el guardado');
  await clic('.as_new', '', 1500); await elegir('ruta', 1); await elegir('vehiculo', 1); await elegir('conductor', 1); await salida(48); await dormir(800);
  await exigir(`document.querySelector('.as button[type="submit"]').disabled && !!document.querySelector('.as_conflict')`, 'No avisó del cruce de horario');
  await foto('07c_asignacion_cruce');
  await salida(-3); await dormir(800);
  await exigir(`document.querySelector('.as_problems')?.textContent.includes('pasado')`, 'No avisó de la salida pasada');
  // El servidor rechaza el cruce aunque la pantalla no lo impida.
  await exigir(`(async () => {
    const llamar = (model, method, args) => fetch('/web/dataset/call_kw', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({jsonrpc: '2.0', params: {model, method, args, kwargs: {}}})}).then((r) => r.json());
    const base = (await llamar('fleet.recorrido', 'search_read', [[['estado', '=', 'programado'], ['vehicle_id.traccar_tracking_enabled', '=', true], ['fecha_inicio', '>', new Date().toISOString().slice(0, 19).replace('T', ' ')]], ['ruta_id', 'vehicle_id', 'fecha_inicio']])).result[0];
    const r = await llamar('fleet.recorrido', 'guardar_asignacion', [{ruta_id: base.ruta_id[0], vehicle_id: base.vehicle_id[0], fecha_inicio: base.fecha_inicio}]);
    return !!r.error && r.error.data.message.includes('ya está asignado'); })()`, 'El servidor aceptó un cruce de horario');
  await clic('.as .fleet_route_item', 'Programado', 1500);
  await clic('.as .fleet_route_summary_actions button', 'Anular', 1000); await foto('07d_asignacion_confirmar');
  await clic('.as .fleet_route_summary_actions button', 'Conservar', 1000)
  if (await js(`[...document.querySelectorAll('.tb_nav_item')].some((x) => x.textContent.trim() === 'Métricas')`)) {
    await clic('.tb_nav_item', 'Métricas'); await foto('08_metricas');
  }
  await expandir(); await clic('.tb_nav_item', 'Conexión GPS', 9000); await foto('09_conexion_gps');
  if (!await js(`!!document.querySelector('.fleet_connection') && !!document.querySelector('.fleet_traccar_frame, .fleet_notice')`)) {
    errores.push({ pantalla: actual, error: 'Conexión GPS no muestra el diagnóstico y Traccar' });
  }
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 8000);
  await clic('.fleet_to_grafana', '', 8000); await foto('10_grafana');
  await ir('/web#action=fleet_rutas.action_fleet_rutas_config_settings', 8000); await foto('10b_ajustes');
  await app(`['uta_conexion', 'uta_app', 'uta_grafana', 'uta_apariencia', 'uta_catalogo'].every((id) => !!document.getElementById(id))`,
    'Ajustes no reúne todas las secciones');
  await js(`document.getElementById('uta_catalogo').scrollIntoView()`); await dormir(500); await foto('10c_ajustes_catalogo');
  await clic('#uta_catalogo button', 'Fabricantes', 5000);
  await app(`!!document.querySelector('.o_kanban_view, .o_list_view')`, 'Ajustes no abre el catálogo');
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 8000); await expandir();
  await app(`[...document.querySelectorAll('.tb_nav_item')].every((x) => !['Grafana', 'Modelos', 'Fabricantes', 'Registros'].includes(x.textContent.trim()))`,
    'El menú conserva entradas retiradas');
  await foto('10d_menu');
  // Tableros de análisis dentro de Indicadores.
  const tablero = async (condicion, caso) => { if (!await js(condicion)) errores.push({ pantalla: 'tableros', error: caso }); };
  const seccion = (id, espera = 3500) => clic(`.fleet_sections button[data-section="${id}"]`, '', espera);
  const filtros = (valor) => js(`sessionStorage.setItem('fleet_dashboard_analysis', JSON.stringify(${JSON.stringify(valor)}))`);
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 8000);
  await seccion('rutas', 8000); await foto('11a_tablero_operacion_inicial');
  await filtros({ origin: 'simulado', period: '' });
  await ir('/web/login', 1500); await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 9000);
  await js(`window.__pdf = []; const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a);
    if (String(a[0]).includes('/analisis/pdf')) window.__pdf.push(r.status + ' ' + r.headers.get('content-type') + ' ' + (await r.clone().arrayBuffer()).byteLength); return r; };
    HTMLAnchorElement.prototype.click = function () { if (!this.download) HTMLElement.prototype.click.call(this); };`);
  for (const [id, minimo] of [['rutas', 4], ['incidencias', 3], ['paradas', 5], ['calidad', 9]]) {
    await seccion(id, 5000); await foto('11_tablero_' + id);
    await tablero(`document.querySelectorAll('.analytics_charts .analytics_chart').length >= ${minimo}`, `Faltan gráficos en ${id}`);
    await tablero(`!document.querySelector('.fleet_analytics .is_error, .o_error_dialog')`, `Error en ${id}`);
    await tablero(`document.querySelector('.fleet_main').scrollWidth <= document.querySelector('.fleet_main').clientWidth + 1`, `Desborde horizontal en ${id}`);
    await js(`document.querySelector('.fleet_main').scrollTop = 99999`); await dormir(500); await foto('11_tablero_' + id + '_final');
    await js(`document.querySelector('.fleet_main').scrollTop = 0`);
    await clic('.analytics_commands .btn.p', '', 5000);
    const pdf = await js(`window.__pdf.at(-1) || (document.querySelector('.fleet_analytics .is_error')?.textContent || 'sin petición')`);
    if (!/^200 application.pdf.* [0-9]{4,}$/.test(pdf)) errores.push({ pantalla: 'tableros', error: `El PDF de ${id} no se generó: ${pdf}` });
    await js('window.__pdf = []');
  }
  await seccion('rutas'); await clic('.analytics_zoom', '', 1500); await foto('11b_tablero_zoom');
  await tablero(`!!document.querySelector('.analytics_chart_dialog')`, 'No amplía el gráfico');
  await clic('.analytics_modal_close', '', 1000);
  await clic('.analytics_commands .btn', 'Filtros', 1000); await foto('11c_tablero_filtros');
  await tablero(`!document.body.textContent.includes('Prueba de carga') && !document.querySelector('.fa-flask')`, 'Sigue visible el generador sintético');
  await clic('.analytics_commands [aria-label="Ver registros"]', '', 5000); await foto('11d_tablero_registros');
  await tablero(`!!document.querySelector('.o_list_view')`, 'No abre los registros');
  await clic('.breadcrumb .o_back_button', '', 6000);
  await tablero(`document.querySelector('.fleet_sections .active')?.dataset.section === 'rutas'`, 'Al volver no conserva la sección');
  await clic('.tb_toggle', '', 1000); await foto('11e_menu_contraido');
  await clic('.tb_toggle', '', 1000);
  await tamano(390, 844); await dormir(1500); await foto('11f_tablero_movil');
  await tablero(`document.querySelector('.fleet_main').scrollWidth <= document.querySelector('.fleet_main').clientWidth + 1`, 'Desborde horizontal en el teléfono');
  await tamano(1440, 900); await seccion('resumen'); await foto('11g_resumen');
  await tablero(`!!document.querySelector('.fleet_filters') && !document.querySelector('.fleet_analytics')`, 'El resumen no volvió');
  await tablero(`[...document.querySelectorAll('.tb_nav_item')].every((x) => x.textContent.trim() !== 'Dashboard')`, 'Quedó el menú Dashboard');
  // Vista de trazado (no existe en la versión "antes"). La propuesta no se guarda.
  await ir('/fleet_rutas/trazado/1', 4000);
  if (await js(`!!document.getElementById('osrm')`)) {
    await clic('#osrm', '', 9000); await foto('06b_trazado');
  }
  // Las peticiones que escriben deben exigir el token CSRF.
  const estado = (url) => js(`fetch(${url}, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: ''})
    .then(async (r) => r.status + ' ' + (await r.text()).slice(0, 300))`);
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 8000);
  for (const ruta of ['rutas/importar', 'rutas/crear', 'asignar_ruta']) {
    const sin = await estado(`'/fleet_rutas/${ruta}'`);
    const con = await estado(`'/fleet_rutas/${ruta}?csrf_token=' + encodeURIComponent(odoo.csrf_token)`);
    if (!sin.startsWith('400') || !sin.includes('CSRF') || con.includes('CSRF')) {
      errores.push({ pantalla: 'csrf', error: `${ruta}: sin token ${sin.slice(0, 60)} | con token ${con.slice(0, 60)}` });
    }
  }
  await ir('/fleet_rutas/mapa/vivo', 3000);
  if (!await js(`typeof DATOS === 'object' && DATOS.csrf.length > 20 && !!window.MonitorLogic && !!document.querySelector('#vehicles button')`)) {
    errores.push({ pantalla: 'csrf', error: 'El mapa en vivo no envía el token' });
  }
  // Asistente de rutas completo sobre la copia temporal.
  await ir('/fleet_rutas/rutas/nueva', 4000);
  if (await js(`!!document.getElementById('savePath')`)) {
    const bloqueados = () => js(`document.getElementById('save').disabled && document.getElementById('savePath').disabled`);
    const comprobar = async (esperado, caso) => {
      if (await bloqueados() !== esperado) errores.push({ pantalla: 'editor', error: caso });
    };
    await comprobar(true, 'Con 0 puntos los botones deben estar bloqueados');
    await js(`points.push({lat:-1.2634,lng:-78.6013,name:'Uno',auto:true}); redraw()`);
    await comprobar(true, 'Con 1 punto los botones deben estar bloqueados');
    await js(`points.length = 0; redraw()`);
    await js(`addPoint(-1.2634,-78.6013); addPoint(-1.2560,-78.6000)`);
    await comprobar(true, 'Sin nombre los botones deben estar bloqueados');
    await js(`(() => { const n = document.getElementById('name'); n.value = 'Ruta de captura'; n.oninput(); })()`);
    await comprobar(false, 'Con nombre y 2 puntos los botones deben estar activos');
    const editor = async (codigo, caso) => { if (!await js(codigo)) errores.push({ pantalla: 'editor', error: caso }); };
    await editor(`!document.querySelector('input[type=time]')`, 'El editor todavía pide horas');
    await editor(`points[0].minutes === 0 && points[1].minutes > 0 && document.querySelectorAll('.ptime')[0].disabled`,
      'No propone los minutos desde la salida');
    await js(`(() => { const e = document.querySelectorAll('.ptime')[1]; e.value = '15'; e.onchange({target: e}); })()`);
    await js(`addPoint(-1.2500,-78.5990)`);
    await editor(`points[1].minutes === 15 && points[2].minutes > 15`, 'No respeta el tiempo escrito');
    await js(`removePoint(2)`);
    await dormir(2000); // termina la animación de ajuste del mapa, como ocurre al usarlo a mano
    // Ubicación actual, con una posición simulada del navegador.
    await cdp('Browser.grantPermissions', { origin: BASE, permissions: ['geolocation'] });
    await cdp('Emulation.setGeolocationOverride', { latitude: -1.2686, longitude: -78.6246, accuracy: 40 });
    await clic('#locate', '', 3000);
    await editor(`Math.abs(map.getCenter().lat + 1.2686) < 0.001 && points.length === 2
      && document.getElementById('locateMessage').textContent.includes('40 m')`, 'No fue a la ubicación actual');
    await foto('06c0_mi_ubicacion');
    await cdp('Browser.resetPermissions');
    await js(`redraw(true)`);
    await dormir(3000); await foto('06c_editor');
    await clic('#savePath', '', 14000); await foto('06d_paso_trazado');
    await clic('#guardar', '', 12000); await foto('06e_ruta_creada');
  }
  await ir('/web#action=fleet_rutas.action_fleet_recorrido&view_type=list'); await foto('11_lista_recorridos');
  await ir('/web#action=fleet_rutas.action_fleet_incidencia&view_type=list'); await foto('12_lista_incidencias');
  await ir('/web#action=fleet_rutas.action_fleet_metricas&view_type=list'); await foto('13_lista_metricas');
  await tamano(390, 844, true);
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 10000);
  await clic('.tb_nav_item', 'Indicadores'); await foto('14_panel_movil');
  await clic('.tb_nav_item', 'Monitoreo GPS', 6000); await foto('14d_monitoreo_movil');
  await clic('.tb_nav_item', 'Programar recorridos', 5000); await foto('14e_asignaciones_movil');
  await clic('.tb_nav_item', 'Historial', 5000); await foto('14b_historial_movil');
  await clic('.th_item', '', 6000); await foto('14c_historial_movil_detalle');
  }
  await tamano(390, 844, true);
  await entrar('ui_pasajero');
  await ir('/flota/app', 9000); await foto('15_app_inicio');
  await app(`document.querySelectorAll('#followed .card').length === 2`, 'Inicio no muestra las dos rutas seguidas');
  await reportes('15a_app_reportes');
  await clic('.bottom-nav [data-view="explore"]', '', 2000); await foto('15b_app_explorar');
  await app(`document.querySelectorAll('#catalog .card').length >= 3`, 'Explorar no lista las rutas publicadas');
  await js(`(() => { const s = document.getElementById('search'); s.value = 'huachi'; s.dispatchEvent(new Event('input')); })()`);
  await app(`document.querySelectorAll('#catalog .card').length === 1`, 'La búsqueda no filtra');
  await js(`(() => { const s = document.getElementById('search'); s.value = ''; s.dispatchEvent(new Event('input')); })()`);
  await cdp('Browser.grantPermissions', { origin: BASE, permissions: ['geolocation'] }).catch(() => {});
  await cdp('Emulation.setGeolocationOverride', { latitude: -1.2634, longitude: -78.6013, accuracy: 10 });
  await clic('[data-filter="near"]', '', 3000); await foto('15c_app_cerca');
  await clic('[data-filter="all"]', '', 1000);
  // La tercera ruta no se sigue todavía: se abre, se sigue y aparece en Inicio.
  await js(`[...document.querySelectorAll('#catalog .card')].pop()?.click()`);
  await dormir(6000); await foto('16_app_ruta');
  await clic('#follow', '', 4000);
  await app(`document.getElementById('follow').getAttribute('aria-pressed') === 'true'`, 'No quedó siguiendo la ruta');
  await clic('.bottom-nav [data-view="home"]', '', 3000);
  await app(`document.querySelectorAll('#followed .card').length === 3`, 'La ruta seguida no aparece en Inicio');
  await foto('16b_app_inicio_tres');
  await js(`(document.querySelector('#followed .card .summary.live, #followed .card .summary.late')?.closest('.card') || document.querySelector('#followed .card'))?.click()`);
  await dormir(6000); await foto('16c_app_ruta_en_vivo');
  await js(`[...document.querySelectorAll('.stop-pick')][2]?.click()`);
  await dormir(6000);
  await app(`!document.getElementById('my-stop').hidden && !!document.querySelector('.stop-pick.mine')`, 'No guardó mi parada');
  await app(`document.getElementById('minutes').value === '5' && document.getElementById('notify').checked`, 'La parada nueva no usa el aviso de 5 minutos');
  await js(`document.getElementById('my-stop').scrollIntoView({block: 'center'})`);
  await dormir(1500); await foto('16d_app_mi_parada');
  await clic('.bottom-nav [data-view="alerts"]', '', 3000); await foto('17_app_avisos');
  await clic('.bottom-nav [data-view="trips"]', '', 4000); await foto('18_app_viajes');
  // Peticiones que escriben exigen CSRF y las rutas ajenas no se pueden consultar.
  await app(`fetch('/flota/api/follow', {method: 'POST', body: new URLSearchParams({route_id: '1', follow: '1'})}).then((r) => r.status === 400)`, 'Seguir sin CSRF fue aceptado');
  await app(`fetch('/flota/api/route/999999').then((r) => r.status === 404)`, 'Ruta inexistente no devuelve 404');
  await app(`fetch('/web', {redirect: 'follow'}).then((r) => r.url.includes('/flota/app'))`, 'El pasajero pudo abrir el panel web');
  // Conductor: turno, estado del GPS, aviso antes de iniciar sin señal, novedad y cierre.
  await entrar('ui_conductor');
  await ir('/flota/app', 9000); await reportes('19a_conductor_reportes');
  await clic('.bottom-nav [data-view="shift"]', '', 3000); await foto('19_conductor_turno');
  await app(`!document.querySelector('[data-view="home"]')?.offsetParent && !!document.querySelector('${process.env.UI_EN_VIVO === '1' ? '#shift-next .next-panel' : '#shift-list > *'}')`, 'El conductor no ve solo su turno');
  if (process.env.UI_EN_VIVO === '1') {
    // Con un recorrido en marcha la app abre el seguimiento.
    await app(`!document.getElementById('live').hidden && !!document.querySelector('#shift-next .next-panel') && document.querySelectorAll('#shift-map .stop-marker').length >= 2 && !!document.querySelector('#shift-map .bus-marker')`, 'No abre el seguimiento con la siguiente parada, el mapa y el bus');
    await app(`document.querySelector('.next-panel').textContent.includes('Siguiente parada')`, 'Falta la siguiente parada');
    await clic('#shift-center', '', 2000); await foto('19a_conductor_seguimiento');
    await clic('#shift-overview', '', 1500);
    await app(`document.documentElement.scrollWidth <= innerWidth`, 'El seguimiento desborda el ancho del teléfono');
    const boton = (vista, texto) => js(`[...document.querySelectorAll('#${vista} button')].find((b) => b.textContent.trim() === ${JSON.stringify(texto)})?.click()`);
    await clic('.bottom-nav [data-view="shift"]', '', 3000); await foto('19b_conductor_agenda');
    await app(`document.querySelectorAll('#shift-list [data-shift]').length === 2 && !!document.querySelector('#shift-list .card.current') && !document.querySelector('#shift .leaflet-container')`, 'La agenda no separa el recorrido actual de los que faltan');
    await app(`document.querySelector('#shift-list').textContent.includes('Finaliza el recorrido en curso')`, 'Permite iniciar otro con uno en curso');
    await clic('.bottom-nav [data-view="live"]', '', 2000);
    await boton('live', 'Reportar novedad'); await dormir(800);
    await js(`document.getElementById('live-actions').scrollIntoView()`); await foto('19c_conductor_novedad');
    await boton('live', 'Enviar'); await dormir(4000);
    await app(`document.getElementById('message').textContent.includes('Novedad enviada')`, 'No envió la novedad');
    await boton('live', 'Finalizar recorrido'); await dormir(800); await foto('19d_conductor_finalizar');
    await boton('live', 'Confirmar: finalizar'); await dormir(6000);
    await app(`document.getElementById('message').textContent.includes('finalizado') && !document.getElementById('shift').hidden`, 'No finalizó el recorrido y volvió a la agenda');
    await app(`document.querySelector('.finished summary')?.textContent.includes('(1)') && !document.querySelector('.finished').open && document.querySelector('#shift-list').lastElementChild.classList.contains('finished')`, 'El terminado no queda plegado al final');
    await js(`document.querySelector('.finished').open = true`); await dormir(500); await foto('19d2_conductor_terminados');
    // Sin recorrido en curso ya se puede iniciar el siguiente; sin GPS pide confirmación.
    await boton('shift', 'Iniciar recorrido'); await dormir(3000); await foto('19d3_conductor_sin_gps');
    await app(`document.body.textContent.includes('Iniciar de todos modos')`, 'No advirtió que falta señal GPS');
    await boton('shift', 'Esperar al GPS'); await dormir(1000);
  }
  if (process.env.UI_EN_VIVO === '1') {
    await clic('.bottom-nav [data-view="log"]', '', 4000); await foto('19e_conductor_historial');
    await app(`document.querySelectorAll('#log-list [data-log]').length >= 1 && document.getElementById('log-list').textContent.includes('por justificar')`, 'El historial no lista el recorrido con pendientes');
    await clic('#log-list [data-log]', '', 6000); await foto('19f_conductor_detalle');
    await app(`document.querySelectorAll('#trip-map .stop-marker').length >= 2 && document.querySelectorAll('#trip-incidents [data-incident]').length >= 1`, 'El detalle no muestra mapa e incidencias');
    await clic('#trip-incidents button', 'Justificar', 1000);
    await app(`[...document.querySelectorAll('#trip-incidents button')].find((b) => b.textContent.trim() === 'Enviar justificación')?.disabled`, 'Permite enviar una justificación vacía');
    await js(`(() => { const t = document.querySelector('#trip-incidents textarea'); t.value = 'Calle cerrada por obras; tomé la vía paralela.'; t.dispatchEvent(new Event('input')); })()`);
    // La consulta periódica no debe borrar lo escrito ni cerrar la sesión.
    await dormir(6000);
    await app(`document.querySelector('#trip-incidents textarea')?.value.startsWith('Calle cerrada') && location.pathname === '/flota/app'`, 'Se perdió el borrador de la justificación');
    await foto('19g_conductor_justificar');
    await clic('#trip-incidents button', 'Enviar justificación', 5000);
    await app(`document.getElementById('trip-incidents').textContent.includes('Tu justificación') && document.getElementById('message').textContent.includes('Justificación enviada')`, 'No guardó la justificación');
    await js(`document.querySelector('.justification').scrollIntoView({block: 'center'})`); await dormir(800); await foto('19h_conductor_justificada');
    await app(`document.documentElement.scrollWidth <= innerWidth`, 'El detalle desborda el ancho del teléfono');
    await app(`fetch('/flota/api/driver/justify', {method: 'POST', body: new URLSearchParams({incident_id: '1', text: 'sin token de seguridad'})}).then((r) => r.status === 400)`, 'Justificar sin CSRF fue aceptado');
    await app(`fetch('/flota/api/driver/trip/999999').then((r) => r.status === 404)`, 'Un recorrido ajeno no devuelve 404');
    await clic('#trip-back', '', 3000);
  }
  if (process.env.UI_EN_VIVO === '1') {
    await clic('.bottom-nav [data-view="week"]', '', 4000); await foto('19i_conductor_horario');
    await app(`document.querySelectorAll('#week-list .day').length === 7 && document.querySelectorAll('#week-list .slot').length >= 1`, 'El horario no muestra la semana');
    await app(`fetch(document.getElementById('week-pdf').href).then(async (r) => r.status === 200 && r.headers.get('content-type') === 'application/pdf' && (await r.blob()).size > 1500)`, 'No descarga el PDF del horario');
    const pdf = await js(`fetch('/flota/driver/horario.pdf?offset=0').then((r) => r.arrayBuffer()).then((b) => btoa(String.fromCharCode(...new Uint8Array(b))))`);
    writeFileSync(join(salida, 'horario.pdf'), Buffer.from(pdf, 'base64'));
    await clic('#week-next', '', 3000); await foto('19j_conductor_horario_siguiente');
    await app(`document.documentElement.scrollWidth <= innerWidth && !!document.querySelector('.bottom-nav .fa')`, 'El horario desborda o faltan los iconos');
  }
  await app(`fetch('/flota/api/state').then((r) => r.status === 403 || r.redirected)`, 'El conductor leyó la API de pasajeros');
  // Contraseña temporal: la API queda bloqueada hasta cambiarla.
  await entrar('ui_nuevo');
  await ir('/flota/app', 6000); await foto('20_app_contrasena');
  await app(`fetch('/flota/api/state').then((r) => r.status === 403 || r.redirected)`, 'Con contraseña temporal se leyó la API');
  const escribir = (id, valor) => js(`document.getElementById('${id}').value = ${JSON.stringify(valor)}`);
  await escribir('current-password', 'incorrecta1'); await escribir('new-password', clave + 'Nueva'); await escribir('repeat-password', clave + 'Nueva');
  await clic('#save-password', '', 4000);
  await app(`document.getElementById('message').textContent.includes('actual no es correcta')`, 'Aceptó una contraseña actual incorrecta');
  await escribir('current-password', clave); await clic('#save-password', '', 9000); await foto('20b_app_tras_cambio');
  await app(`!!document.querySelector('.bottom-nav') && !document.querySelector('.bottom-nav').hidden && document.getElementById('account').hidden`, 'No pudo entrar tras cambiar la contraseña');
  await app(`fetch('/flota/api/state').then((r) => r.status === 200)`, 'La sesión no se conservó tras el cambio');
  // Odoo: horario repetido en Programar recorridos.
  await tamano(1440, 900);
  await entrar('ui_admin');
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 10000);
  await clic('.tb_nav_item', 'Programar recorridos', 5000);
  await clic('.as_new', '', 1000);
  await clic('.tt_mode button', 'Horario', 1500);
  const elegir = (selector) => js(`(() => { const s = document.querySelector(${JSON.stringify(selector)}); s.selectedIndex = 1; s.dispatchEvent(new Event('change')); })()`);
  await elegir('.tt select[name="ruta"]'); await elegir('.tt_row select'); await elegir('.tt_row select[name="conductor"]');
  await clic('.tt_add', '', 800); await foto('22_horario_formulario');
  await app(`document.querySelectorAll('.tt_row').length === 2 && document.querySelectorAll('.tt_row input[type="time"]')[1].value === '08:00'`, 'No añade la siguiente salida');
  await clic('.tt button[type="submit"]', 'Revisar horario', 6000);
  await js(`document.querySelector('.tt_plan')?.scrollIntoView()`); await dormir(800); await foto('22b_horario_revision');
  await app(`/[1-9]\\d* recorridos por crear/.test(document.querySelector('.tt_plan')?.textContent || '')`, 'La revisión no propone recorridos');
  await clic('.tt button[type="submit"]', 'Crear', 8000); await foto('22c_horario_creado');
  await app(`/Se crearon \\d+ recorridos/.test(document.querySelector('.tt')?.textContent || '')`, 'No creó el horario');
  await app(`[...document.querySelectorAll('.as_groups .pill')].some((p) => p.textContent === 'Horario')`, 'La lista no marca el horario');
  // Repetir el mismo horario debe bloquearse y señalar con qué choca.
  await clic('.tt button[type="submit"]', 'Revisar horario', 6000);
  await js(`document.querySelector('.tt .as_conflict')?.scrollIntoView()`); await dormir(800); await foto('22c2_horario_conflicto');
  await app(`/chocan con horarios ocupados/.test(document.querySelector('.tt .as_conflict')?.textContent || '') && document.querySelector('.tt button[type="submit"]').disabled`, 'No bloquea ni explica el cruce de horario');
  await clic('.as_groups .fleet_route_item', 'Horario', 2000);
  await clic('.fleet_route_summary_actions button', 'Anular esta y las siguientes', 800); await foto('22d_horario_anular');
  await clic('.fleet_route_summary_actions button', 'Confirmar: anular', 8000);
  await app(`document.querySelector('.as_message')?.textContent.includes('Se anularon')`, 'No anuló el horario');
  // Odoo: QR de un vehículo e importación de cuentas.
  await tamano(1440, 900);
  await entrar('ui_admin');
  await ir('/web#action=fleet_rutas.action_fleet_tab_cuentas', 10000); await foto('21a_odoo_cuentas');
  await clic('.ac_new', '', 1000);
  await js(`(() => { for (const [n, v] of [['nombre', 'Persona Nueva'], ['correo', 'nueva@ejemplo.edu.ec']]) {
    const i = document.querySelector('.ac_form input[name="' + n + '"]'); i.value = v; i.dispatchEvent(new Event('input')); i.dispatchEvent(new Event('change')); } })()`);
  await clic('.ac_form button[type="submit"]', '', 6000); await foto('21a2_odoo_cuenta_creada');
  await app(`!!document.querySelector('.ac_secret code') && document.querySelector('.ac').textContent.includes('nueva@ejemplo.edu.ec')`, 'No creó la cuenta desde la pantalla');
  await clic('.ac_toolbar button', 'Importar CSV', 4000); await foto('21_odoo_importar');
  await app(`!!document.querySelector('.modal button[name="action_importar"]')`, 'No abre el asistente de importación');
  const csv = join(mkdtempSync(join(tmpdir(), 'csv-')), 'cuentas.csv');
  writeFileSync(csv, 'nombre,correo,rol\nPersona Uno,uno@ejemplo.edu.ec,estudiante\nMalo,x,estudiante\n');
  const raiz = (await cdp('DOM.getDocument', {depth: -1, pierce: true})).root.nodeId;
  const { nodeId } = await cdp('DOM.querySelector', {nodeId: raiz, selector: '.modal input[type="file"]'});
  await cdp('DOM.setFileInputFiles', {nodeId, files: [csv]});
  await dormir(2500); await clic('.modal button[name="action_importar"]', '', 7000); await foto('21b_odoo_importado');
  await app(`document.querySelector('.modal')?.textContent.includes('1 cuentas creadas de 2 filas')`, 'La importación no informó el resultado');
  const vehiculo = await js(`fetch('/web/dataset/call_kw', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({jsonrpc: '2.0', params: {model: 'fleet.vehicle', method: 'search', args: [[['traccar_unique_id', '!=', false], ['license_plate', '=', '1-MER-001']]], kwargs: {}}})}).then((r) => r.json()).then((r) => r.result[0])`);
  await ir(`/web#model=fleet.vehicle&view_type=form&id=${vehiculo}`, 9000);
  await clic('.o_notebook .nav-link', 'Dispositivo', 2000); await clic('button[name="action_qr_traccar"]', '', 6000); await foto('21c_odoo_qr');
  await app(`(document.querySelector('.modal .o_field_image img')?.naturalWidth || 0) > 100`, 'No muestra el código QR');
} finally {
  console.log(JSON.stringify({ capturas: hechas, errores }, null, 1));
  ws.close();
  proceso.kill();
}
