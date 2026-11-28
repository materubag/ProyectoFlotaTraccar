// Capturas de la interfaz con Chrome/Edge en modo headless (protocolo DevTools). Sin dependencias.
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [salida] = process.argv.slice(2);
const BASE = 'http://localhost:8099';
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
const entrar = async (login) => {
  await cdp('Network.clearBrowserCookies');
  await ir('/web/login', 3000);
  const uid = await js(`fetch('/web/session/authenticate', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({jsonrpc: '2.0', params: {db: 'ui_capturas', login: ${JSON.stringify(login)},
    password: ${JSON.stringify(clave)}}})}).then((r) => r.json()).then((r) => r.result && r.result.uid)`);
  if (!uid) throw new Error('No se pudo iniciar sesión con ' + login);
};

try {
  await cdp('Page.enable'); await cdp('Runtime.enable'); await cdp('Network.enable');
  await tamano(1440, 900);
  await entrar('ui_admin');
  await ir('/web#action=fleet_rutas.action_fleet_rutas_dashboard', 12000);
  await clic('.tb_nav_item', 'Indicadores'); await dormir(5000); await foto('01_panel');
  // Panel completo en una ventana alta, y con el detalle de fórmulas abierto.
  await tamano(1440, 2500); await dormir(5000); await foto('01b_panel_completo');
  if (await js(`!!document.querySelector('.fleet_formulas summary')`)) {
    await clic('.fleet_formulas summary', '', 1500); await foto('01c_panel_formulas');
    await js(`(() => { const s = [...document.querySelectorAll('.fleet_filters select')][2]; s.value = 'real'; s.dispatchEvent(new Event('change')); })()`);
    await dormir(2000); await foto('01d_panel_reales');
    await js(`(() => { const s = [...document.querySelectorAll('.fleet_filters select')][2]; s.value = 'simulado'; s.dispatchEvent(new Event('change')); })()`);
  }
  await tamano(1440, 900);
  for (const [nombre, pestana] of [['02_monitoreo', 'Monitoreo GPS'], ['03_recorridos', 'Historial']]) {
    await clic('.tb_nav_item', pestana, 7000); await foto(nombre);
  }
  // Se abre el primer recorrido con incidencias, que es el que tiene contenido.
await clic('.th_item', 'Con incidencias', 8000); await foto('04_historial_detalle');
await tamano(1440, 2300); await dormir(5000); await foto('04b_historial_completo');
await tamano(1440, 900);
await clic('.th_switch button', 'Repetición', 7000); await foto('05_historial_repeticion');
await js(`(() => { const s = [...document.querySelectorAll('.th_filters select')][2]; s.value = 'cancelado'; s.dispatchEvent(new Event('change')); })()`);
await dormir(1500); await foto('05b_historial_filtrado');
await clic('.th_filters button', 'Limpiar filtros', 2000);
if (await js(`document.querySelectorAll('.th_item').length === 0`)) errores.push({ pantalla: actual, error: 'Limpiar filtros no devolvió la lista' });
  await clic('.tb_nav_item', 'Rutas y paradas'); await foto('06_rutas');
  await clic('.fleet_subtabs button', 'Programación'); await foto('07_programacion');
  if (await js(`[...document.querySelectorAll('.tb_nav_item')].some((x) => x.textContent.trim() === 'Métricas')`)) {
    await clic('.tb_nav_item', 'Métricas'); await foto('08_metricas');
  }
  await expandir(); await clic('.tb_nav_item', 'Sincronización'); await foto('09_sincronizacion');
  await expandir(); await clic('.tb_nav_item', 'Grafana', 8000); await foto('10_grafana');
  // La pestaña Traccar no existe en la versión "antes".
  if (await js(`[...document.querySelectorAll('.tb_nav_item')].some((x) => x.textContent.trim() === 'Traccar')`)) {
    await expandir(); await clic('.tb_nav_item', 'Traccar', 9000); await foto('10b_traccar');
  }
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
  if (!await js(`!assignRoute.toString().includes('__CSRF__') && assignRoute.toString().includes('csrf_token=')`)) {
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
    await js(`points.push({lat:-1.2634,lng:-78.6013,name:'Uno',time:'08:00'}); redraw()`);
    await comprobar(true, 'Con 1 punto los botones deben estar bloqueados');
    await js(`points.length = 0; redraw()`);
    await js(`points.push({lat:-1.2634,lng:-78.6013,name:'Inicio',time:'08:00'},
      {lat:-1.2560,lng:-78.6000,name:'Final',time:'08:15'}); redraw(true)`);
    await comprobar(false, 'Con 2 puntos los botones deben estar activos');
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
  await clic('.tb_nav_item', 'Historial', 5000); await foto('14b_historial_movil');
  await clic('.th_item', '', 6000); await foto('14c_historial_movil_detalle');
  await entrar('ui_pasajero');
  await ir('/flota/app', 9000); await foto('15_pasajero_en_vivo');
  if (process.env.UI_EN_VIVO === '1') {
    await clic('.route-card', 'Centro', 6000);
    await js(`document.querySelector('.eta')?.scrollIntoView({block: 'start'})`);
    await dormir(1500); await foto('15b_pasajero_estimacion');
  }
  await clic('[data-tab="history"]', '', 4000); await foto('16_pasajero_recorridos');
  await clic('[data-tab="alerts"]', '', 3000); await foto('17_pasajero_avisos');
} finally {
  console.log(JSON.stringify({ capturas: hechas, errores }, null, 1));
  ws.close();
  proceso.kill();
}
