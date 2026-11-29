// Pruebas de las reglas de la pantalla de asignaciones.  Uso desde la raíz:  node scripts/pruebas/prueba_asignaciones.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

process.env.TZ = 'America/Guayaquil';
const fuente = readFileSync(new URL('../../addons/fleet_rutas/static/src/js/assignment_logic.js', import.meta.url), 'utf8');
const a = await import('data:text/javascript;base64,' + Buffer.from(fuente).toString('base64'));

const ahora = Date.parse('2026-11-28T12:00:00Z');
const parada = (id, secuencia, hora) => ({ id, secuencia, hora_prevista: hora, tolerancia_min: 5, name: 'P' + id,
  ruta_id: [1, 'C'], active: true });
const paradas = [parada(2, 2, 8.5), parada(1, 1, 8), { ...parada(3, 3, 9), active: false }];
const ruta = { id: 1, duracion_estimada_min: 20 };
const viaje = (id, extra) => ({ id, ruta_id: [1, 'C'], vehicle_id: [7, 'Bus'], conductor_id: false, estado: 'programado',
  fecha_inicio: '2026-11-28 14:00:00', fecha_fin_estimada: '2026-11-28 14:30:00', ...extra });
const casos = [];
const caso = (nombre, fn) => casos.push([nombre, fn]);
const revisar = (extra) => a.problems({ route: ruta, stops: a.routeStops(paradas, 1), vehicleId: 7, driverId: 0,
  start: new Date('2026-11-28T15:00:00Z'), trips: [viaje(1)], now: ahora, describe: (t) => 'viaje ' + t.id, ...extra });

caso('la fecha local se guarda en UTC', () => assert.equal(a.toOdoo('2026-11-28T08:15'), '2026-11-28 13:15:00'));
caso('propone el siguiente cuarto de hora', () => {
  assert.equal(a.nextSlot(ahora).toISOString(), '2026-11-28T12:15:00.000Z');
  assert.equal(a.nextSlot(ahora + 60000).toISOString(), '2026-11-28T12:15:00.000Z');
});
caso('solo paradas activas, en orden', () => assert.deepEqual(a.routeStops(paradas, 1).map((p) => p.id), [1, 2]));
caso('la duración cubre el horario de las paradas', () => assert.equal(a.duration(ruta, a.routeStops(paradas, 1)), 30));
caso('horas previstas de los puntos de control', () => {
  const s = a.schedule(a.routeStops(paradas, 1), new Date('2026-11-28T15:00:00Z'));
  assert.deepEqual(s.map((p) => p.time.toISOString().slice(11, 16)), ['15:00', '15:30']);
});
caso('asignación válida', () => assert.deepEqual(revisar({}), []));
caso('exige los datos obligatorios', () => assert.equal(revisar({ route: undefined, vehicleId: 0, start: null }).length, 3));
caso('rechaza salida pasada, salvo si no cambió', () => {
  const start = new Date('2026-11-28T09:00:00Z');
  assert.match(revisar({ start }).join(), /pasado/);
  assert.deepEqual(revisar({ start, originalStart: '2026-11-28 09:00:00' }), []);
});
caso('detecta el cruce del vehículo y permite salidas consecutivas', () => {
  assert.match(revisar({ start: new Date('2026-11-28T14:20:00Z') }).join(), /vehículo ya está asignado: viaje 1/);
  assert.deepEqual(revisar({ start: new Date('2026-11-28T14:30:00Z') }), []);
});
caso('al modificar no se cruza consigo mismo', () =>
  assert.deepEqual(revisar({ start: new Date('2026-11-28T14:10:00Z'), exclude: 1 }), []));
caso('detecta el cruce del conductor en otro vehículo', () =>
  assert.match(revisar({ vehicleId: 8, driverId: 3, start: new Date('2026-11-28T14:10:00Z'),
    trips: [viaje(1, { conductor_id: [3, 'Ana'] })] }).join(), /conductor ya está asignado/));
caso('anulados y cerrados no ocupan; en curso sí', () => {
  const start = new Date('2026-11-28T12:00:30Z');
  const viejo = { fecha_inicio: '2026-11-28 10:00:00', fecha_fin_estimada: '2026-11-28 10:30:00' };
  assert.deepEqual(revisar({ start, trips: [viaje(1, { ...viejo, estado: 'cancelado' }), viaje(2, viejo)] }), []);
  assert.equal(revisar({ start, trips: [viaje(3, { ...viejo, estado: 'en_curso' })] }).length, 1);
});
caso('agrupa en curso, próximas y vencidas', () => {
  const g = a.groupTrips([viaje(1), viaje(2, { estado: 'en_curso' }), viaje(3, { estado: 'completado' }),
    viaje(4, { fecha_inicio: '2026-11-27 14:00:00', fecha_fin_estimada: '2026-11-27 14:30:00' }),
    viaje(5, { vehicle_id: [8, 'B'] })], ahora, { vehicleId: '7' });
  assert.deepEqual(g.map((x) => x.trips.map((t) => t.id)), [[2], [1], [4]]);
});

caso('horario repetido: propone la siguiente hora y avisa lo que falta', () => {
  assert.equal(a.nextDeparture('07:30'), '08:30');
  assert.equal(a.nextDeparture('23:00'), '00:00');
  const completo = { routeId: 1, from: '2026-12-01', to: '2026-12-31', days: [0], rows: [{ time: '07:00', vehicleId: 2 }] };
  assert.deepEqual(a.timetableProblems(completo), []);
  assert.equal(a.timetableProblems({ ...completo, to: '2026-11-01' }).length, 1);
  assert.equal(a.timetableProblems({ ...completo, to: '2027-12-31' }).length, 1);
  assert.equal(a.timetableProblems({ ...completo, routeId: '', days: [], rows: [{ time: '', vehicleId: '' }] }).length, 4);
});

let fallos = 0;
for (const [nombre, fn] of casos) {
  try { fn(); console.log('ok  ', nombre); } catch (e) { fallos++; console.log('FALLA', nombre, e.message); }
}
console.log(`${casos.length - fallos} de ${casos.length} correctas`);
process.exit(fallos ? 1 : 0);
