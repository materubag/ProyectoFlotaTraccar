// Pruebas del monitoreo en vivo y del trazado de rutas sobre sus propias páginas.
// Uso desde la raíz:  node scripts/pruebas/prueba_mapas.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInThisContext } from 'node:vm';
import { cargarHtml, crear, Elemento, instalarDom, leaflet } from './apoyo/dom.mjs';
import { caso, ejecutar } from './apoyo/casos.mjs';

process.env.TZ = 'America/Guayaquil';
const ESTATICOS = new URL('../../addons/fleet_rutas/static/', import.meta.url);
const leer = (ruta) => readFileSync(new URL(ruta, ESTATICOS), 'utf8');
const correr = (ruta) => runInThisContext(leer(ruta), { filename: new URL(ruta, ESTATICOS).href });
const propiedad = (nombre, valor) => Object.defineProperty(globalThis, nombre, { value: valor, configurable: true, writable: true });
const pausa = async () => { for (let i = 0; i < 8; i++) await new Promise((r) => setImmediate(r)); };
const odooHace = (s) => new Date(Date.now() - s * 1000).toISOString().slice(0, 19).replace('T', ' ');

// ── Monitoreo ─────────────────────────────────────────────────────
const recorrido = { id: 3, ruta_name: 'Centro', simulated: true, samples: [], pending_incidents: 1,
  incidents: [{ lat: -1.25, lng: -78.62, type: 'Retraso', text: '<b>' }], trail: [[-1.25, -78.62], [-1.26, -78.62]],
  path: [[-1.25, -78.62], [-1.27, -78.62]], stops: [{ name: 'P1', lat: -1.25, lng: -78.62, visited: true }, { name: 'P2', lat: -1.26, lng: -78.62, visited: false }] };
const vehiculo = (id, extra) => ({ id, name: 'Bus ' + id, plate: 'ABC-000' + id, unique_id: 'u' + id, marker_color: id === 1 ? '#ff0000' : 'x',
  latitude: -1.25, longitude: -78.62, speed: 12.5, last_update: odooHace(10), active_trip: null, ...extra });
const datos = { csrf: 'T', rutas: [
  { id: 1, name: 'Centro', distance: 3.2, approximate: true, path: [[-1.25, -78.62], [-1.26, -78.62]], stops: [{ name: 'P1', lat: -1.2501, lng: -78.62 }] },
  { id: 2, name: 'Vacía', distance: 0, approximate: false, path: [], stops: [] }] };

async function monitor({ vehiculos = [vehiculo(1, { active_trip: recorrido }), vehiculo(2), vehiculo(3, { latitude: 0, last_update: false, plate: '' })], panel = false, respuestas = {} } = {}) {
  const dom = instalarDom();
  cargarHtml(dom.body, leer('monitor/index.html'));
  dom.window.location.search = panel ? '?panel=1' : '';
  const mapa = leaflet();
  const marcadores = [];
  const L = new Proxy(mapa.L, { get: (t, k) => {
    if (k === 'marcadores') return marcadores;
    if (k === 'map') return () => ({ setView() { return this; }, getContainer: () => ({ clientWidth: 800 }), fitBounds() {}, invalidateSize() {}, distance: () => 1200 });
    if (k === 'latLngBounds') return () => { const b = { pad: () => b, getCenter: () => [0, 0], extend: () => b }; return b; };
    if (k === 'marker') return () => { const m = { addTo: () => m, on: (e, f) => { m['al_' + e] = f; return m; }, bindPopup: () => m,
      setLatLng: () => m, setIcon: () => m, remove() { m.quitado = true; } }; L.marcadores.push(m); return m; };
    return t[k];
  }, has: () => true });
  const estado = { vehiculos, intervalos: [], envios: [], observar: null };
  propiedad('window', globalThis);
  propiedad('L', L);
  propiedad('DATOS', datos);
  propiedad('URLSearchParams', URLSearchParams);
  propiedad('ResizeObserver', class { constructor(f) { estado.observar = f; } observe() {} });
  propiedad('setInterval', (f, ms) => estado.intervalos.push({ f, ms }));
  propiedad('fetch', async (url, o) => {
    if (url.includes('vehiculos_vivos')) {
      if (estado.sinRed) throw new Error();
      return { ok: true, json: async () => ({ vehicles: structuredClone(estado.vehiculos) }) };
    }
    estado.envios.push(JSON.parse(o.body));
    const r = respuestas.asignar || { ok: true, cuerpo: {} };
    if (r.error) throw new Error();
    return { ok: r.ok, json: async () => r.cuerpo };
  });
  correr('monitor/monitor_logic.js');
  correr('monitor/monitor.js');
  await pausa();
  const $ = (id) => dom.document.getElementById(id);
  const elegir = async (n) => { await $('vehicles').querySelectorAll('button')[n].click(); await pausa(); };
  return { ...dom, $, estado, mapa, L, elegir };
}

caso('monitoreo: lista, contadores y marcadores', async () => {
  const m = await monitor();
  assert.equal(m.$('vehicles').children.length, 3);
  assert.deepEqual(m.document.querySelectorAll('#filters button').map((b) => b.querySelector('b').textContent), ['3', '1', '2', '1']);
  assert.equal(m.$('empty').hidden, true);
  assert.equal(m.L.marcadores.length >= 2, true);
  assert.equal(m.estado.intervalos[0].ms, 5000);
  m.estado.observar();
});
caso('monitoreo: filtro, búsqueda y lista vacía', async () => {
  const m = await monitor();
  await m.document.querySelectorAll('#filters button')[1].click();
  assert.equal(m.$('vehicles').children.length, 1);
  m.$('search').value = 'nada';
  await m.$('search').emitir('input');
  assert.match(m.$('empty').textContent, /coincide/);
  const vacio = await monitor({ vehiculos: [] });
  assert.match(vacio.$('empty').textContent, /No hay vehículos/);
});
caso('monitoreo: detalle de un recorrido en curso y cierre', async () => {
  const lento = Array.from({ length: 6 }, (_, i) => odooHace(600 - i * 90));
  const m = await monitor({ vehiculos: [vehiculo(1, { active_trip: { ...recorrido, samples: lento } })] });
  await m.elegir(0);
  assert.equal(m.$('detail').hidden, false);
  assert.match(m.$('info').textContent, /Puntos de control: \d de 2/);
  assert.match(m.$('info').textContent, /simulado/);
  assert.equal(m.$('assign').hidden, true);
  await m.document.emitir('keydown', { key: 'Escape' });
  assert.equal(m.$('detail').hidden, true);
  await m.elegir(0);
  await m.$('close').click();
  assert.equal(m.$('detail').hidden, true);
});
caso('monitoreo: vista previa y asignación de una ruta', async () => {
  const m = await monitor();
  await m.elegir(1);
  const botones = m.document.querySelectorAll('#assign button');
  await botones[0].click(); await pausa();
  assert.equal(m.$('message').textContent, 'Elija una ruta.');
  m.$('route').value = '1';
  await m.$('route').emitir('change');
  assert.match(m.$('preview').textContent, /3\.20 km · 1 paradas.*1\.2 km.*aproximado/);
  m.$('route').value = '2';
  await m.$('route').emitir('change');
  assert.match(m.$('preview').textContent, /no tiene paradas/);
  m.$('route').value = '1';
  await botones[1].click(); await pausa();
  assert.deepEqual(m.estado.envios[0], { vehicle_id: 2, route_id: 1, start: true });
  assert.equal(m.$('message').textContent, 'Ruta asignada e iniciada.');
  m.$('route').value = '1';
  await botones[0].click(); await pausa();
  assert.match(m.$('message').textContent, /programada/);
  await m.$('assign').emitir('submit');
});
caso('monitoreo: rechazos, falta de conexión y vehículos retirados', async () => {
  for (const [asignar, texto] of [[{ ok: false, cuerpo: { message: 'Ocupado' } }, 'Ocupado'], [{ ok: false, cuerpo: {} }, 'No se pudo asignar la ruta.'], [{ error: true }, 'No se pudo asignar la ruta.']]) {
    const m = await monitor({ respuestas: { asignar } });
    await m.elegir(1);
    m.$('route').value = '1';
    await m.document.querySelectorAll('#assign button')[0].click(); await pausa();
    assert.equal(m.$('message').textContent, texto);
  }
  const m = await monitor();
  await m.elegir(1);
  m.estado.sinRed = true;
  await m.estado.intervalos[0].f(); await pausa();
  assert.equal(m.$('offline').hidden, false);
  m.estado.sinRed = false;
  m.estado.vehiculos = [vehiculo(1)];
  await m.estado.intervalos[0].f(); await pausa();
  assert.equal(m.$('offline').hidden, true);
  assert.equal(m.$('detail').hidden, true);
  assert.ok(m.L.marcadores.some((x) => x.quitado));
});
caso('monitoreo: modo panel y selección desde el mapa', async () => {
  const m = await monitor({ panel: true });
  assert.equal(m.document.body.classList.contains('panel'), true);
  m.L.marcadores.find((x) => x.al_click).al_click();
  assert.equal(m.$('detail').hidden, true);
});

// ── Trazado ───────────────────────────────────────────────────────
const ruta = { id: 4, nombre: 'Centro', csrf: 'T', trazado: [[-1.25, -78.62], [-1.26, -78.62]], vigente: true, origen: 'OSRM',
  distancia_km: 2.5, referencia: 'V1', recorridos: [{ id: 8, nombre: 'V8' }], paradas: [{ nombre: 'P1', punto: [-1.25, -78.62] }] };
const propuesta = { puntos: [[-1.25, -78.62]], origen: 'osrm', distancia_km: 5, distancia_recta_km: 2, simulado: true,
  paradas_lejanas: [{ nombre: 'P1', distancia_m: 90 }], recorrido_id: null };

async function trazado({ datos: d = ruta, paso = false, conMapa = true, respuestas = {}, confirmar = true } = {}) {
  const dom = instalarDom();
  const pagina = leer('trazado/index.html').replace(/<script[\s\S]*<\/script>/, '');
  cargarHtml(dom.body, pagina.replace(/<style>[\s\S]*<\/style>/, ''));
  crear(dom.body, 'script', { id: 'datos' }, JSON.stringify(d));
  dom.$ = (id) => dom.document.getElementById(id);
  dom.$('recorrido').add = (o) => dom.$('recorrido').append(o);
  dom.window.location.search = paso ? '?paso=2' : '';
  let recargas = 0;
  dom.window.location.reload = () => { recargas += 1; };
  const mapa = leaflet(), envios = [];
  propiedad('window', Object.assign(dom.window, { L: conMapa ? mapa.L : undefined, confirm: () => confirmar }));
  propiedad('L', conMapa ? mapa.L : undefined);
  propiedad('Option', class extends Elemento { constructor(texto, valor) { super('option'); this.textContent = texto; this.value = valor; } });
  propiedad('fetch', async (url, o) => {
    const accion = url.split('/').pop();
    envios.push({ accion, campos: Object.fromEntries(o.body) });
    const r = respuestas[accion] || { ok: true, cuerpo: accion === 'propuesta' ? propuesta : {} };
    return { ok: r.ok, json: async () => { if (r.cuerpo === null) throw new Error(); return r.cuerpo; } };
  });
  correr('trazado/trazado.js');
  await pausa();
  return { ...dom, mapa, envios, recargas: () => recargas };
}
const pulsar = async (t, id) => { await t.$(id).click(); await pausa(); };

caso('trazado: describe el estado actual', async () => {
  const t = await trazado();
  assert.match(t.$('estado').textContent, /Trazado vigente: OSRM, 2\.50 km\. Referencia: V1\./);
  const sin = await trazado({ datos: { ...ruta, trazado: null, recorridos: [] } });
  assert.match(sin.$('estado').textContent, /Sin trazado/);
  assert.equal(sin.$('gps').disabled, true);
  assert.equal(sin.$('quitar').disabled, true);
  const viejo = await trazado({ datos: { ...ruta, vigente: false }, conMapa: false });
  assert.match(viejo.$('estado').textContent, /Las paradas cambiaron/);
  assert.match(viejo.$('mensaje').textContent, /No se pudo cargar el mapa/);
});
caso('trazado: propone, avisa de riesgos, guarda y recarga', async () => {
  const t = await trazado();
  await pulsar(t, 'osrm');
  assert.match(t.$('mensaje').textContent, /5\.00 km.*P1 \(90 m\).*doble.*SIMULADOS/);
  assert.equal(t.$('guardar').disabled, false);
  await pulsar(t, 'guardar');
  assert.equal(t.envios.at(-1).accion, 'guardar');
  assert.equal(t.recargas(), 1);
  t.$('recorrido').value = '8';
  await pulsar(t, 'gps');
  assert.equal(t.envios.at(-1).campos.recorrido_id, '8');
  await pulsar(t, 'descartar');
  assert.equal(t.$('mensaje').textContent, '');
  await pulsar(t, 'quitar');
  assert.equal(t.envios.at(-1).accion, 'quitar');
});
caso('trazado: muestra los errores del servidor', async () => {
  const t = await trazado({ respuestas: { propuesta: { ok: false, cuerpo: { message: 'Sin camino' } }, quitar: { ok: false, cuerpo: null } } });
  await pulsar(t, 'osrm');
  assert.equal(t.$('mensaje').textContent, 'Sin camino');
  await pulsar(t, 'quitar');
  assert.match(t.$('mensaje').textContent, /No se pudo completar/);
});
caso('trazado: salir avisa si hay una propuesta sin guardar', async () => {
  const t = await trazado({ confirmar: false });
  await pulsar(t, 'salir');
  assert.equal(t.window.location.destinos.length, 1);
  await pulsar(t, 'osrm');
  await pulsar(t, 'volver');
  await pulsar(t, 'quitar');
  assert.equal(t.window.location.destinos.length, 1);
  const u = await trazado();
  await pulsar(u, 'volver');
  assert.match(u.window.location.destinos[0], /route_id=4/);
});
caso('trazado: paso final del asistente', async () => {
  const t = await trazado({ paso: true, datos: { ...ruta, vigente: false } });
  assert.equal(t.$('paso').hidden, false);
  assert.equal(t.envios[0].accion, 'propuesta');
  await pulsar(t, 'guardar');
  assert.match(t.window.location.destinos.at(-1), /action_fleet_tab_rutas/);
  const v = await trazado({ paso: true });
  assert.match(v.$('salir').textContent, /Finalizar con el trazado actual/);
});

await ejecutar();
