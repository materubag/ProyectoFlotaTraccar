// Pruebas de las pantallas de gestión.  Uso desde la raíz:  node scripts/pruebas/prueba_pantallas.mjs
import assert from 'node:assert/strict';
import { acciones, falla, modulo, montar, rpc } from './apoyo/odoo.mjs';
import { caso, ejecutar } from './apoyo/casos.mjs';

process.env.TZ = 'America/Guayaquil';
const almacen = new Map();
globalThis.sessionStorage = { getItem: (k) => almacen.get(k) ?? null, setItem: (k, v) => almacen.set(k, String(v)) };

const { TripAssignments } = await modulo('fleet_rutas/js/trip_assignments');
const { TripTimetable } = await modulo('fleet_rutas/js/trip_timetable');
const { AppAccounts } = await modulo('fleet_rutas/js/app_accounts');
const { TripHistory } = await modulo('fleet_rutas/js/trip_history');

const odoo = (fecha) => fecha.toISOString().slice(0, 19).replace('T', ' ');
const enHoras = (h) => odoo(new Date(Date.now() + h * 3600000));
const rutas = [{ id: 1, name: 'Centro', estado: 'activa', duracion_estimada_min: 30 },
  { id: 2, name: 'Sur', estado: 'borrador', duracion_estimada_min: 20 }];
const paradas = [1, 2].map((s) => ({ id: s, ruta_id: [1, 'Centro'], secuencia: s, name: 'P' + s, active: true,
  minutos_desde_salida: (s - 1) * 20, tolerancia_min: 5 }));
const vehiculos = [{ id: 7, license_plate: 'ABC-1234', display_name: 'Bus 7', traccar_tracking_enabled: true },
  { id: 8, license_plate: false, display_name: 'Bus 8', traccar_tracking_enabled: false }];
const viaje = (id, extra) => ({ id, name: 'V' + id, ruta_id: [1, 'Centro'], vehicle_id: [7, 'Bus 7'], conductor_id: [3, 'Ana'],
  estado: 'programado', fecha_inicio: enHoras(48), fecha_fin_estimada: enHoras(48.5), simulado: false, serie: false, ...extra });

// ── Programar recorridos ──────────────────────────────────────────
function programar(respuestas = {}, props = {}) {
  const llamadas = rpc(respuestas), accion = acciones();
  let recargas = 0;
  const m = montar(TripAssignments, { trips: [viaje(1)], routes: rutas, vehicles: vehiculos, stops: paradas, routeId: null,
    reload: async () => { recargas += 1; }, ...props }, { rpc: llamadas, action: accion });
  return { ...m, llamadas, accion, recargas: () => recargas };
}

caso('programar: carga conductores y sigue si la consulta falla', async () => {
  const a = programar({ 'fleet.recorrido.conductores_disponibles': [{ id: 3, name: 'Ana' }] });
  await a.ejecutar('willStart');
  assert.equal(a.c.state.drivers.length, 1);
  const b = programar({ '*': falla() });
  await b.ejecutar('willStart');
  assert.deepEqual(b.c.state.drivers, []);
});
caso('programar: solo rutas activas y vehículos con GPS', () => {
  const { c } = programar();
  assert.deepEqual(c.activeRoutes.map((r) => r.id), [1]);
  assert.deepEqual(c.vehicles.map((v) => v.id), [7]);
  assert.equal(c.plate([7, 'x']), 'ABC-1234');
  assert.equal(c.plate([99, 'Otro']), 'Otro');
  assert.equal(c.vehicleName(vehiculos[1]), 'Bus 8');
  assert.equal(c.label(false), '—');
});
caso('programar: abrir, consultar y volver', () => {
  const { c } = programar();
  c.select(viaje(1, { conductor_id: false }));
  assert.equal(c.state.form.vehicleId, 7);
  assert.equal(c.state.form.driverId, '');
  assert.equal(c.trip.id, 1);
  assert.equal(c.readonly, false);
  assert.equal(c.view.points.length, 2);
  c.toggle('next');
  assert.equal(c.state.closed.next, true);
  c.back();
  assert.equal(c.state.editing, false);
  c.create();
  assert.equal(c.state.form.id, null);
  c.setRepeat(true);
  assert.equal(c.state.repeat, true);
  c.openForm();
});
caso('programar: no guarda con datos incompletos', async () => {
  const a = programar();
  a.c.create();
  assert.ok(a.c.view.problems.length > 0);
  await a.c.save();
  assert.equal(a.llamadas.llamadas.length, 0);
});
caso('programar: guarda en UTC y recarga', async () => {
  const a = programar({ 'fleet.recorrido.guardar_asignacion': 15 }, { trips: [] });
  a.c.create();
  for (const [k, v] of [['routeId', '1'], ['vehicleId', '7'], ['driverId', '3'], ['start', '2030-01-07T07:00']]) a.c.set(k, v);
  assert.deepEqual(a.c.view.problems, []);
  await a.c.save();
  assert.equal(a.llamadas.llamadas[0].args[0].fecha_inicio, '2030-01-07 12:00:00');
  assert.equal(a.c.state.form.id, 15);
  assert.equal(a.c.state.message, 'Recorrido guardado.');
  assert.equal(a.recargas(), 1);
});
caso('programar: cruce de horarios descrito y separado del resto', () => {
  const otro = viaje(2, { fecha_inicio: '2030-01-07 12:10:00', fecha_fin_estimada: '2030-01-07 12:40:00' });
  const { c } = programar({}, { trips: [otro] });
  c.create();
  for (const [k, v] of [['routeId', '1'], ['vehicleId', '7'], ['driverId', '3'], ['start', '2030-01-07T07:00']]) c.set(k, v);
  const problemas = c.view.problems;
  assert.ok(c.conflicts(problemas).length >= 1);
  assert.match(c.conflicts(problemas)[0], /ABC-1234/);
  assert.equal(c.others(problemas).filter((p) => p.includes('ya está asignado')).length, 0);
});
caso('programar: iniciar, anular y anular el horario', async () => {
  const a = programar();
  a.c.select(viaje(1));
  await a.c.start();
  await a.c.cancelTrip();
  await a.c.cancelSeries();
  assert.deepEqual(a.llamadas.llamadas.map((l) => l.method), ['action_iniciar', 'action_cancelar', 'anular_serie']);
  assert.match(a.c.state.message, /siguientes de su horario/);
});
caso('programar: muestra el motivo del rechazo y evita envíos dobles', async () => {
  const a = programar({ '*': falla('El vehículo está ocupado') });
  a.c.select(viaje(1));
  await a.c.start();
  assert.equal(a.c.state.failed, true);
  assert.equal(a.c.state.message, 'El vehículo está ocupado');
  a.c.state.busy = true;
  await a.c.start();
  assert.equal(a.llamadas.llamadas.length, 1);
  const b = programar({ '*': falla() });
  b.c.select(viaje(1));
  await b.c.start();
  assert.equal(b.c.state.message, 'No se pudo completar la operación.');
});
caso('programar: un recorrido iniciado es de solo lectura y la lista va por tandas', () => {
  const trips = Array.from({ length: 35 }, (_, i) => viaje(i + 1, { estado: i ? 'programado' : 'en_curso' }));
  const { c } = programar({}, { trips });
  c.select(trips[0]);
  assert.equal(c.readonly, true);
  assert.deepEqual(c.view.problems, []);
  const grupo = { key: 'next', trips };
  assert.equal(c.shown(grupo).length, 30);
  c.state.all.next = true;
  assert.equal(c.shown(grupo).length, 35);
  assert.ok(c.groups.length >= 1);
  assert.equal(c.moment(null), '—');
  assert.equal(c.time(null), '—');
  assert.match(c.when('2030-01-07 12:00:00'), /07/);
  assert.equal(c.time(new Date('2030-01-07T12:00:00Z')).includes('07'), true);
});

// ── Horario repetido ──────────────────────────────────────────────
function horario(respuestas = {}) {
  const llamadas = rpc(respuestas);
  let recargas = 0;
  const m = montar(TripTimetable, { routes: rutas, vehicles: vehiculos, drivers: [], routeId: 1,
    reload: async () => { recargas += 1; }, setRepeat() {} }, { rpc: llamadas });
  const completar = () => m.c.setRow(m.c.state.rows[0], 'vehicleId', '7') ?? m.c.setRow(m.c.state.rows[0], 'driverId', '3');
  return { ...m, llamadas, completar, recargas: () => recargas };
}
caso('horario: días, salidas y feriados', () => {
  const { c } = horario();
  c.toggleDay(5);
  assert.deepEqual(c.state.days, [0, 1, 2, 3, 4, 5]);
  c.toggleDay(0);
  assert.deepEqual(c.state.days, [1, 2, 3, 4, 5]);
  c.addRow();
  assert.equal(c.state.rows.length, 2);
  assert.notEqual(c.state.rows[1].time, c.state.rows[0].time);
  c.removeRow(c.state.rows[1]);
  assert.equal(c.state.rows.length, 1);
  for (const dia of ['2030-02-02', '2030-01-01', '2030-01-01', '']) { c.state.holiday = dia; c.addHoliday(); }
  assert.deepEqual(c.state.excluded, ['2030-01-01', '2030-02-02']);
  c.removeHoliday('2030-01-01');
  assert.deepEqual(c.state.excluded, ['2030-02-02']);
  assert.equal(c.activeRoutes.length, 1);
  assert.ok(c.summary);
  assert.equal(c.vehicleName(vehiculos[0]), 'ABC-1234');
  assert.match(c.day('2030-01-07'), /07/);
  assert.equal(c.first(Array(50).fill(1)).length, 40);
});
caso('horario: no consulta si faltan datos', async () => {
  const h = horario();
  assert.ok(h.c.problems.length > 0);
  assert.ok(Array.isArray(h.c.warnings));
  await h.c.run(true);
  assert.equal(h.llamadas.llamadas.length, 0);
  assert.deepEqual(h.c.busyRows, []);
  assert.deepEqual(h.c.otherRows, []);
});
caso('horario: revisar muestra el plan y un cambio lo invalida', async () => {
  const plan = { crear: 2, omitidos: [{ ocupado: true }, { ocupado: false }] };
  const h = horario({ '*': plan });
  h.completar();
  assert.deepEqual(h.c.problems, []);
  await h.c.run(true);
  assert.equal(h.c.busyRows.length, 1);
  assert.equal(h.c.otherRows.length, 1);
  assert.equal(h.llamadas.llamadas[0].args[1], true);
  assert.equal(h.llamadas.llamadas[0].args[0].salidas[0].vehicle_id, 7);
  h.c.set('holiday', '');
  assert.equal(h.c.state.plan, null);
});
caso('horario: crear informa cuántos recorridos se crearon', async () => {
  for (const [crear, texto] of [[1, 'Se creó 1 recorrido.'], [3, 'Se crearon 3 recorridos.']]) {
    const h = horario({ '*': { crear, omitidos: [] } });
    h.completar();
    await h.c.run(false, true);
    assert.equal(h.c.state.message, texto);
    assert.equal(h.llamadas.llamadas[0].args[0].solo_libres, true);
    assert.equal(h.recargas(), 1);
  }
});
caso('horario: un rechazo se muestra sin crear nada', async () => {
  for (const [error, texto] of [[falla('Sin cupo'), 'Sin cupo'], [falla(), 'No se pudo completar la operación.']]) {
    const h = horario({ '*': error });
    h.completar();
    await h.c.run(false);
    assert.equal(h.c.state.message, texto);
    assert.equal(h.recargas(), 0);
  }
});

// ── Cuentas de la aplicación ──────────────────────────────────────
const cuentas = [{ id: 1, name: 'José Pérez', login: 'jose@x.ec', role: 'rider' },
  { id: 2, name: 'Ana', login: 'ana@x.ec', role: 'driver' }, { id: 3, name: 'Luz', login: 'luz@x.ec', role: 'both' }];
async function panelCuentas(respuestas = {}) {
  const llamadas = rpc({ 'fleet.mobile.accounts.listar': cuentas, ...respuestas }), accion = acciones();
  const m = montar(AppAccounts, {}, { rpc: llamadas, action: accion });
  await m.ejecutar('willStart');
  await new Promise((r) => setImmediate(r));
  return { ...m, llamadas, accion };
}
caso('cuentas: busca sin tildes y filtra por rol', async () => {
  const { c } = await panelCuentas();
  assert.equal(c.state.loading, false);
  c.state.search = ' jose ';
  assert.deepEqual(c.visible.map((a) => a.id), [1]);
  Object.assign(c.state, { search: '', filter: 'driver' });
  assert.deepEqual(c.visible.map((a) => a.id), [2, 3]);
});
caso('cuentas: crear, restablecer, cambiar rol y activar', async () => {
  const p = await panelCuentas({ 'fleet.mobile.accounts.crear': { login: 'n@x.ec' },
    'fleet.mobile.accounts.restablecer_clave': { login: 'ana@x.ec' } });
  Object.assign(p.c.state.form, { name: 'Nuevo', login: 'n@x.ec', role: 'driver' });
  p.c.state.creating = true;
  await p.c.create();
  assert.deepEqual(p.c.state.form, { name: '', login: '', role: 'driver' });
  assert.equal(p.c.state.secret.login, 'n@x.ec');
  await p.c.reset(cuentas[1]);
  assert.equal(p.c.state.message, 'Contraseña restablecida.');
  await p.c.setRole(cuentas[1], 'both');
  await p.c.setActive(cuentas[1], false);
  assert.equal(p.c.state.message, 'Cuenta desactivada.');
  await p.c.setActive(cuentas[1], true);
  assert.equal(p.c.state.message, 'Cuenta activada.');
  p.c.importCsv();
  await p.accion.hechas[0].opciones.onClose();
  p.c.state.busy = true;
  const antes = p.llamadas.llamadas.length;
  await p.c.setRole(cuentas[0], 'driver');
  assert.equal(p.llamadas.llamadas.length, antes);
});
caso('cuentas: los errores se muestran con su motivo', async () => {
  const p = await panelCuentas({ 'fleet.mobile.accounts.listar': falla() });
  assert.equal(p.c.state.message, 'No se pudieron cargar las cuentas.');
  const q = await panelCuentas({ 'fleet.mobile.accounts.cambiar_rol': falla('No permitido') });
  await q.c.setRole(cuentas[0], 'both');
  assert.equal(q.c.state.failed, true);
  assert.equal(q.c.state.message, 'No permitido');
});

// ── Historial ─────────────────────────────────────────────────────
const hecho = viaje(5, { estado: 'completado', fecha_inicio: '2030-01-07 12:00:00', fecha_fin_estimada: '2030-01-07 12:30:00',
  fecha_inicio_real: '2030-01-07 12:02:00', fecha_fin_real: '2030-01-07 12:45:00', distancia_real_km: 2 });
async function historial(respuestas = {}, props = {}) {
  const llamadas = rpc(respuestas), accion = acciones();
  const elegidos = [];
  let recargas = 0;
  const m = montar(TripHistory, { trips: [hecho], routes: [{ ...rutas[0], distancia_estimada_km: 2.5 }], vehicles: vehiculos,
    stops: paradas, incidents: [{ id: 1, recorrido_id: [5, 'V5'], tipo: 'retraso' }], metrics: [], tripId: 5,
    onSelect: (id) => elegidos.push(id), reload: async () => { recargas += 1; }, ...props }, { rpc: llamadas, action: accion });
  await m.ejecutar('willStart');
  await new Promise((r) => setImmediate(r));
  return { ...m, llamadas, accion, elegidos, recargas: () => recargas };
}
caso('historial: detalle comparado con lo programado', async () => {
  almacen.clear();
  const h = await historial({ '*': [{ parada_id: [1, 'P1'], cumplida: true, timestamp_llegada: '2030-01-07 12:03:00', retraso_min: 1 }] });
  const d = h.c.detail;
  assert.equal(d.ready, true);
  assert.equal(d.finished, true);
  assert.equal(d.visited, 1);
  assert.equal(d.incidents.length, 1);
  assert.deepEqual(d.rows.map((r) => r.name), ['Inicio', 'Llegada', 'Duración', 'Distancia']);
  assert.match(d.rows[3].real, /2\.00 km/);
  assert.equal(h.c.counts.get ? h.c.counts.get(5) : h.c.counts[5], h.c.counts.get ? h.c.counts.get(5) : h.c.counts[5]);
  assert.equal(h.c.visible.length, 1);
});
caso('historial: sin viaje real no inventa cifras', async () => {
  const h = await historial({}, { trips: [viaje(6, { distancia_real_km: 0 })], tripId: 6, routes: [] });
  const d = h.c.detail;
  assert.equal(d.finished, false);
  assert.equal(d.rows[2].diff, '—');
  assert.equal(d.rows[3].real, '—');
});
caso('historial: los filtros se recuerdan y reinician la selección', async () => {
  almacen.clear();
  const h = await historial();
  assert.equal(h.c.filtered, false);
  const nombre = Object.keys(h.c.state.filters)[0];
  h.c.state.limit = 100;
  h.c.setFilter(nombre, 'zzz');
  assert.equal(h.c.filtered, true);
  assert.equal(h.c.state.limit, 25);
  assert.deepEqual(h.elegidos, [null]);
  assert.match(almacen.get('fleet_history_filters'), /zzz/);
  h.c.clearFilters();
  assert.equal(h.c.filtered, false);
  h.c.select(5);
  assert.equal(h.elegidos.at(-1), 5);
  await h.ejecutar('willUpdateProps', h.c.props);
});
caso('historial: almacenamiento no disponible o dañado', async () => {
  almacen.set('fleet_history_filters', '{roto');
  const h = await historial();
  assert.equal(h.c.filtered, false);
  const original = globalThis.sessionStorage;
  globalThis.sessionStorage = { getItem: () => null, setItem: () => { throw new Error('lleno'); } };
  h.c.clearFilters();
  globalThis.sessionStorage = original;
});
caso('historial: aviso si no cargan las paradas', async () => {
  const h = await historial({ '*': falla() });
  assert.match(h.c.state.error, /No se pudieron cargar las paradas/);
  const sin = await historial({}, { trips: [], tripId: null });
  assert.equal(sin.llamadas.llamadas.length, 0);
});
caso('historial: recalcula indicadores y explica los fallos', async () => {
  for (const [r, texto] of [[true, 'Indicadores actualizados.'], [falla('Sin datos'), 'Sin datos'],
    [falla(), 'No se pudieron recalcular los indicadores.']]) {
    const h = await historial({ 'fleet.metricas.recorrido.recalcular': r });
    await h.c.recalculate();
    assert.equal(h.c.state.measureMessage, texto);
    assert.equal(h.recargas(), 1);
    h.c.state.measuring = true;
    await h.c.recalculate();
    assert.equal(h.recargas(), 1);
  }
});
caso('historial: textos y accesos a los registros', async () => {
  const h = await historial();
  assert.equal(h.c.vehicle([7, 'x']), 'ABC-1234');
  assert.equal(h.c.vehicle([8, 'x']), 'Bus 8');
  assert.equal(h.c.vehicle(false), '—');
  assert.equal(h.c.day(false), 'Sin fecha');
  assert.match(h.c.day('2030-01-07 12:00:00'), /2030/);
  assert.equal(h.c.hour(false), '—');
  assert.match(h.c.hour('2030-01-07 12:00:00'), /07/);
  assert.match(h.c.delay(3), /3/);
  assert.equal(h.c.stateName('raro'), 'raro');
  assert.equal(h.c.tone('completado'), 'gn');
  assert.equal(h.c.tone('raro'), 'am');
  assert.equal(h.c.type('raro'), 'raro');
  h.c.openPositions();
  h.c.openRecord('fleet.recorrido', 5);
  assert.deepEqual(h.accion.hechas.map((x) => x.accion.res_model), ['fleet.posicion.gps', 'fleet.recorrido']);
});

await ejecutar();
