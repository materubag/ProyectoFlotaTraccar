// Pruebas de las reglas del historial.  Uso desde la raíz:  node scripts/pruebas/prueba_historial.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

process.env.TZ = 'America/Guayaquil';
const fuente = readFileSync(new URL('../../addons/fleet_rutas/static/src/js/history_logic.js', import.meta.url), 'utf8');
const h = await import('data:text/javascript;base64,' + Buffer.from(fuente).toString('base64'));

const viaje = (id, extra) => ({ id, ruta_id: [1, 'Centro'], vehicle_id: [7, 'Bus'], estado: 'completado', simulado: false,
  fecha_inicio: '2026-11-20 13:00:00', ...extra });
const trips = [
  viaje(1),
  viaje(2, { estado: 'programado', fecha_inicio: '2026-11-21 13:00:00' }),
  viaje(3, { ruta_id: [2, 'Huachi'], vehicle_id: [8, 'Bus 2'], simulado: true, estado: 'con_incidencias' }),
  // 02:00 UTC del día 21 todavía es el día 20 en Ecuador.
  viaje(4, { fecha_inicio: '2026-11-21 02:00:00' }),
];
const ids = (f) => h.filterTrips(trips, f).map((t) => t.id);
const casos = [];
const caso = (nombre, fn) => casos.push([nombre, fn]);

caso('por defecto no muestra los programados', () => assert.deepEqual(ids({}), [1, 3, 4]));
caso('se pueden incluir los programados', () => assert.deepEqual(ids({ state: '' }), [1, 2, 3, 4]));
caso('filtra por estado', () => assert.deepEqual(ids({ state: 'con_incidencias' }), [3]));
caso('filtra por ruta y vehículo (valores de un select)', () => {
  assert.deepEqual(ids({ routeId: '2' }), [3]);
  assert.deepEqual(ids({ vehicleId: '7' }), [1, 4]);
  assert.deepEqual(ids({ routeId: '2', vehicleId: '7' }), []);
});
caso('separa reales y simulados', () => {
  assert.deepEqual(ids({ origin: 'real' }), [1, 4]);
  assert.deepEqual(ids({ origin: 'simulado' }), [3]);
});
caso('las fechas se comparan en hora local e incluyen los extremos', () => {
  assert.deepEqual(ids({ from: '2026-11-20', to: '2026-11-20' }), [1, 3, 4]);
  assert.deepEqual(ids({ from: '2026-11-21' }), []);
});

const ruta = { duracion_estimada_min: 30, distancia_estimada_km: 5 };
const hecho = viaje(1, { fecha_inicio_real: '2026-11-20 13:04:00', fecha_fin_real: '2026-11-20 13:41:00', distancia_real_km: 5.5 });
caso('compara programado y real', () => {
  const c = h.compareTrip(hecho, ruta);
  assert.equal(c.start.diff, 4);
  assert.equal(c.end.diff, 11);
  assert.deepEqual(c.duration, { planned: 30, real: 37 });
  assert.equal(c.distance.diff, 0.5);
});
caso('la distancia programada es la usada al medir, no la de la ruta editada', () => {
  const c = h.compareTrip(hecho, { ...ruta, distancia_estimada_km: 9 }, { distancia_real_km: 5.5, diferencia_distancia_km: 0.3 });
  assert.ok(Math.abs(c.distance.planned - 5.2) < 1e-9);
});
caso('sin ejecución no inventa datos reales', () => {
  const c = h.compareTrip(viaje(2, { estado: 'programado', distancia_real_km: 0 }), ruta);
  assert.equal(c.distance.real, null);
  assert.equal(c.distance.diff, null);
  assert.equal(c.start.diff, null);
});
caso('en curso no compara una distancia parcial', () => {
  const c = h.compareTrip({ ...hecho, fecha_fin_real: false }, ruta);
  assert.equal(c.distance.real, 5.5);
  assert.equal(c.distance.diff, null);
});

caso('solo se resaltan las diferencias que son un problema', () => {
  assert.deepEqual(h.differenceTones(h.compareTrip(hecho, ruta)), { start: '', end: 'am', duration: 'am', distance: '' });
  // Llegar mucho antes habiendo recorrido casi nada no es una mejora.
  const medias = h.compareTrip({ ...hecho, fecha_inicio_real: '2026-11-20 12:57:00', fecha_fin_real: '2026-11-20 13:00:00', distancia_real_km: 0.01 }, ruta);
  assert.deepEqual(h.differenceTones(medias), { start: '', end: 'am', duration: 'am', distance: 'rd' });
  assert.equal(h.differenceTones(h.compareTrip({ ...hecho, distancia_real_km: 6 }, ruta)).distance, 'am');
  const sin = h.compareTrip(viaje(2, { estado: 'programado' }), ruta);
  assert.deepEqual(h.differenceTones(sin), { start: '', end: '', duration: '', distance: '' });
});

caso('estado de parada según la tolerancia', () => {
  const s = (min, estado = 'completado') => h.stopStatus({ cumplida: true, retraso_min: min }, 5, estado).key;
  assert.equal(s(5), 'puntual');
  assert.equal(s(5.1), 'tarde');
  assert.equal(s(-5.1), 'antes');
});
caso('una parada sin visita es pendiente mientras el recorrido no termina', () => {
  assert.equal(h.stopStatus(undefined, 5, 'en_curso').key, 'pendiente');
  assert.equal(h.stopStatus({ cumplida: false }, 5, 'con_incidencias').key, 'omitida');
  assert.equal(h.stopStatus(undefined, 5, 'cancelado').key, 'sin');
});

const parada = (id, secuencia, minutos, extra) => ({ id, secuencia, minutos_desde_salida: minutos, tolerancia_min: 5, name: 'P' + id,
  ruta_id: [1, 'Centro'], active: true, ...extra });
const paradas = [parada(11, 2, 15), parada(10, 1, 0), parada(12, 3, 30, { active: false }), parada(13, 1, 0, { ruta_id: [2, 'H'] })];
caso('usa las paradas registradas aunque estén archivadas, en orden', () => {
  const checks = [{ parada_id: [12, ''], cumplida: false }, { parada_id: [10, ''], cumplida: true, retraso_min: 0,
    timestamp_llegada: '2026-11-20 13:00:30' }];
  const filas = h.stopRows(hecho, paradas, checks);
  assert.deepEqual(filas.map((f) => f.id), [10, 12]);
  assert.equal(filas[1].planned.toISOString(), '2026-11-20T13:30:00.000Z');
  assert.equal(filas[1].real, null);
});
caso('distingue la hora estimada de la medida', () => {
  const check = (id, extra) => ({ parada_id: [id, ''], cumplida: true, retraso_min: 0,
    timestamp_llegada: '2026-11-20 13:00:30', ...extra });
  const filas = h.stopRows(hecho, paradas, [check(10, {}), check(11, { llegada_estimada: true })]);
  assert.deepEqual(filas.map((f) => f.estimated), [false, true]);
});
caso('sin registros usa las paradas activas de la ruta', () =>
  assert.deepEqual(h.stopRows(hecho, paradas, []).map((f) => f.id), [10, 11]));
caso('indicadores del recorrido: sin muestra no es cero', () => {
  assert.deepEqual(h.tripIndicators(undefined), []);
  const filas = h.tripIndicators({ pct_puntualidad: 80, deteccion_validada: false, calidad_sync_disponible: true,
    exactitud_sincronizacion_pct: 0, tasa_verdaderos_positivos_pct: 0 });
  const valor = (campo) => filas.find((f) => f.field === campo).value;
  assert.equal(valor('pct_puntualidad'), '80.0 %');
  assert.equal(valor('exactitud_sincronizacion_pct'), '0.0 %');
  assert.equal(valor('tasa_verdaderos_positivos_pct'), 'Sin muestra');
  const retraso = (paradas) => h.tripIndicators({ retraso_promedio_min: 0, pct_paradas_cumplidas: paradas })
    .find((f) => f.field === 'retraso_promedio_min').value;
  assert.equal(retraso(0), 'Sin muestra');
  assert.equal(retraso(50), '0.0 min');
});
caso('cuenta incidencias por recorrido', () =>
  assert.equal(h.countByTrip([{ recorrido_id: [1, ''] }, { recorrido_id: [1, ''] }]).get(1), 2));
caso('diferencias con signo y sin dato', () => {
  assert.equal(h.signed(4, 'min'), '+4 min');
  assert.equal(h.signed(-0.5, 'km', 2), '−0.50 km');
  assert.equal(h.signed(0.001, 'km', 2), 'Sin diferencia');
  assert.equal(h.signed(null, 'min'), '—');
});

let fallos = 0;
for (const [nombre, fn] of casos) {
  try { fn(); console.log('ok    ', nombre); } catch (e) { fallos++; console.log('FALLO ', nombre, '\n', e.message); }
}
console.log(`${casos.length - fallos}/${casos.length} pruebas aprobadas`);
process.exit(fallos ? 1 : 0);
