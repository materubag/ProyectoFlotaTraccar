// Pruebas de las reglas de la aplicación móvil.  Uso desde la raíz:  node scripts/pruebas/prueba_movil.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInThisContext } from 'node:vm';

process.env.TZ = 'America/Guayaquil';
// Con el nombre del archivo, la medición de cobertura reconoce el módulo.
const modulo = new URL('../../addons/fleet_rutas/static/mobile/logic.js', import.meta.url);
runInThisContext(readFileSync(modulo, 'utf8'), { filename: modulo.href });
const a = globalThis.AppLogic;

const ahora = Date.parse('2026-11-28T17:00:00Z');
const parada = (id, name, lat) => ({ id, name, lat, lng: -78.62, time: '12:00' });
const ruta = (id, name, extra) => ({ id, name, code: 'R' + id, origin: 'Huachi', destination: 'Ingahurco',
  status: 'activa', followed: false, live: 0, next: null, stops: [parada(id * 10, 'Coliseo', -1.25)], ...extra });
const rutas = [ruta(1, 'Zeta'), ruta(2, 'Alfa', { live: 1 }),
  ruta(3, 'Beta', { followed: true, stops: [parada(30, 'Mercado Mayorista', -1.26)] })];
const bus = (stops, extra) => ({ id: 1, route_id: 3, name: 'TEA-1',
  position: { at: '2026-11-28T16:59:50Z', stale: false }, eta: { reason: null, stops }, ...extra });
const llegada = (id, extra) => ({ id, name: 'P' + id, state: 'pendiente', estimated: '2026-11-28T17:06:00Z',
  minutes: 6, late: false, delay: 0, ...extra });
const casos = [];
const caso = (nombre, fn) => casos.push([nombre, fn]);
const ids = (q, vivo) => a.searchRoutes(rutas, q, vivo).map((r) => r.id);

caso('primero las seguidas, luego las que están en recorrido', () => assert.deepEqual(ids(''), [3, 2, 1]));
caso('busca sin tildes por parada, destino o nombre', () => {
  assert.deepEqual(ids('mayorísta'), [3]);
  assert.deepEqual(ids('ingahurco alfa'), [2]);
  assert.deepEqual(ids('nada'), []);
});
caso('filtra las rutas en recorrido', () => assert.deepEqual(ids('', true), [2]));
caso('ordena por la parada más cercana', () => {
  const cerca = a.nearbyRoutes(rutas, { lat: -1.2601, lng: -78.62 });
  assert.equal(cerca[0].route.id, 3);
  assert.ok(cerca[0].metres < 30);
  assert.equal(a.metresText(cerca[1].metres), '1.1 km');
});
caso('textos de tiempo', () => {
  assert.equal(a.minutesText(0), 'llegando');
  assert.equal(a.minutesText(65), 'en 1 h 5 min');
  assert.equal(a.age('2026-11-28T16:54:00Z', ahora), 'hace 6 min');
  assert.equal(a.departureText(null, ahora), 'Sin salidas programadas');
  assert.equal(a.departureText('2026-11-28T17:12:00Z', ahora), 'Sale en 12 min');
  assert.match(a.departureText('2026-11-28T20:00:00Z', ahora), /^Sale a las/);
});
caso('muestra la parada elegida y, sin elección, la próxima', () => {
  const v = [bus([llegada(1, { minutes: 2 }), llegada(2)])];
  assert.match(a.routeSummary(rutas[2], v, ahora).title, /P1 en 2 min/);
  assert.match(a.routeSummary(rutas[2], v, ahora, 2).title, /P2 en 6 min/);
});
caso('avisa atraso, señal perdida y paso ya realizado', () => {
  assert.equal(a.routeSummary(rutas[2], [bus([llegada(1, { late: true, delay: 7 })])], ahora).tone, 'late');
  assert.equal(a.routeSummary(rutas[2], [bus([llegada(1)], { position: { at: '2026-11-28T16:50:00Z', stale: true } })], ahora).title, 'Bus sin señal');
  assert.match(a.routeSummary(rutas[2], [bus([llegada(1, { state: 'visitada', arrived: '2026-11-28T16:55:00Z' })])], ahora, 1).title, /ya pasó/);
});
caso('no presenta como segura una llegada sin confirmar y avisa señal antigua', () => {
  const dudosa = a.routeSummary(rutas[2], [bus([llegada(1, { unconfirmed: true, minutes: 0 })])], ahora);
  assert.equal(dudosa.tone, 'warn');
  const vieja = bus([llegada(1)]);
  vieja.eta.signal_age = 70;
  assert.match(a.routeSummary(rutas[2], [vieja], ahora).detail, /señal de hace 70 s/);
});
caso('con dos buses elige el que aún no pasó por la parada', () => {
  const pasado = bus([llegada(1, { state: 'visitada', arrived: '2026-11-28T16:55:00Z' })]);
  const viene = bus([llegada(1, { minutes: 9 })], { id: 2 });
  assert.match(a.routeSummary(rutas[2], [pasado, viene], ahora, 1).title, /en 9 min/);
});
caso('sin bus muestra la próxima salida o que no está disponible', () => {
  assert.equal(a.routeSummary(ruta(4, 'D', { next: '2026-11-28T17:30:00Z' }), [], ahora).title, 'Sale en 30 min');
  assert.equal(a.routeSummary(ruta(4, 'D', { status: 'suspendida' }), [], ahora).tone, 'warn');
});

caso('ritmo y avance del conductor', () => {
  assert.deepEqual(a.pace(7.4, 5), { tone: 'late', text: 'Vas 7 min tarde' });
  assert.equal(a.pace(-8, 5).tone, 'early');
  assert.equal(a.pace(2, 5).text, 'Vas a tiempo');
  const p = a.progress([{ state: 'visitada' }, { state: 'omitida' }, { state: 'pendiente' }]);
  assert.deepEqual([p.visited, p.passed, p.total], [1, 2, 3]);
  assert.match(p.text, /1 de 3 paradas registradas · 1 sin registro/);
});

let fallos = 0;
for (const [nombre, fn] of casos) {
  try { fn(); console.log('ok  ', nombre); } catch (e) { fallos++; console.log('FALLA', nombre, e.message); }
}
console.log(`${casos.length - fallos} de ${casos.length} correctas`);
process.exit(fallos ? 1 : 0);
