// Pruebas de las reglas del monitoreo en vivo.  Uso desde la raíz:  node scripts/pruebas/prueba_monitor.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInThisContext } from 'node:vm';

// Con el nombre del archivo, la medición de cobertura reconoce el módulo.
const modulo = new URL('../../addons/fleet_rutas/static/monitor/monitor_logic.js', import.meta.url);
runInThisContext(readFileSync(modulo, 'utf8'), { filename: modulo.href });
const m = globalThis.MonitorLogic;

const ahora = Date.parse('2026-11-28T12:00:00Z');
const bus = (id, update, ruta) => ({ id, name: 'Bus ' + id, plate: 'P-' + id, last_update: update,
  active_trip: ruta ? { ruta_name: ruta } : null });
const flota = [bus(1, '2026-11-28 11:59:30'), bus(2, '2026-11-28 11:59:00', 'Centro'),
  bus(3, '2026-11-28 10:00:00', 'Huachi'), bus(4, '')];
const casos = [];
const caso = (nombre, fn) => casos.push([nombre, fn]);

caso('antigüedad legible', () => {
  assert.equal(m.ago('2026-11-28 11:59:30', ahora), 'hace 30 s');
  assert.equal(m.ago('2026-11-28 11:00:00', ahora), 'hace 1 h');
  assert.equal(m.ago('2026-11-27 12:00:00', ahora), 'hace 1 día');
  assert.equal(m.ago('', ahora), 'sin posiciones');
});
caso('la señal vence a los dos minutos', () => {
  assert.equal(m.vehicleState(bus(1, '2026-11-28 11:58:00'), ahora).signal, true);
  assert.equal(m.vehicleState(bus(1, '2026-11-28 11:57:59'), ahora).signal, false);
});
caso('un recorrido sin señal se marca como el caso más grave', () => {
  const s = m.vehicleState(flota[2], ahora);
  assert.deepEqual([s.key, s.tone, s.trip], ['sin_senal', 'bad', true]);
  assert.equal(m.vehicleState(flota[3], ahora).tone, 'warn');
});
caso('contadores de los filtros', () =>
  assert.deepEqual(m.counts(flota, ahora), { todos: 4, ruta: 2, senal: 2, sin_senal: 2 }));
const ids = (texto, filtro) => m.visibleVehicles(flota, texto, filtro, ahora).map((x) => x.vehicle.id);
caso('ordena por urgencia', () => assert.deepEqual(ids('', 'todos'), [3, 2, 1, 4]));
caso('filtra y busca por vehículo o ruta', () => {
  assert.deepEqual(ids('', 'sin_senal'), [3, 4]);
  assert.deepEqual(ids('centro', 'todos'), [2]);
  assert.deepEqual(ids('p-4', 'todos'), [4]);
  assert.deepEqual(ids('centro', 'sin_senal'), []);
});
caso('puntos de control: visitados, omitido, siguiente y pendiente', () => {
  const c = m.checkpoints({ stops: [{ visited: true }, { visited: false }, { visited: true }, {}, {}] });
  assert.deepEqual(c.items.map((i) => i.state), ['visited', 'missed', 'visited', 'next', 'pending']);
  assert.deepEqual([c.visited, c.total], [2, 5]);
});
caso('antes de salir el primer punto es el siguiente', () =>
  assert.deepEqual(m.checkpoints({ stops: [{}, {}] }).items.map((i) => i.state), ['next', 'pending']));
const lecturas = (cada, kmh, n = 6) => Array.from({ length: n }, (_, i) =>
  [new Date(ahora - i * cada * 1000).toISOString().slice(0, 19).replace('T', ' '), kmh]);
caso('mide la frecuencia de envío en marcha', () => {
  assert.deepEqual(m.sendingRate(lecturas(1, 28)), { seconds: 1, slow: false });
  assert.deepEqual(m.sendingRate(lecturas(50, 28)), { seconds: 50, slow: true });
});
caso('un bus detenido o con pocas lecturas no genera aviso', () => {
  assert.equal(m.sendingRate(lecturas(60, 0)), null);
  assert.equal(m.sendingRate(lecturas(50, 28, 3)), null);
});
caso('sin recorrido no hay puntos', () => assert.equal(m.checkpoints(null).total, 0));

let fallos = 0;
for (const [nombre, fn] of casos) {
  try { fn(); console.log('ok  ', nombre); } catch (e) { fallos++; console.log('FALLA', nombre, e.message); }
}
console.log(`${casos.length - fallos} de ${casos.length} correctas`);
process.exit(fallos ? 1 : 0);
