/** @odoo-module **/
/**
 * Reglas de la pantalla de asignaciones, sin dependencias para poder probarlas.
 * Sirven para avisar antes de guardar; quien decide es el servidor (fleet_asignacion.py).
 */
const MINUTE = 60000;
const PAST_MARGIN = 5;
const DEFAULT_DURATION = 30;
const two = (n) => String(n).padStart(2, "0");

export const toDate = (value) => (value ? new Date(value.replace(" ", "T") + "Z") : null);
/** Fecha de un campo datetime-local (hora local) al texto UTC que guarda Odoo. */
export const toOdoo = (local) => (local ? new Date(local).toISOString().slice(0, 19).replace("T", " ") : "");
export function toLocalInput(date) {
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}T${two(date.getHours())}:${two(date.getMinutes())}`;
}
/** Próximo cuarto de hora, como salida propuesta. */
export function nextSlot(now) {
  const step = 15 * MINUTE;
  return new Date(Math.floor(now / step) * step + step);
}

const minutesOfDay = (hours) => Math.round(hours * 60);

export function routeStops(stops, routeId) {
  return stops.filter((s) => s.active && s.ruta_id[0] === routeId)
    .sort((a, b) => a.secuencia - b.secuencia || a.id - b.id);
}

export function duration(route, stops) {
  const span = stops.length > 1
    ? (minutesOfDay(stops[stops.length - 1].hora_prevista) - minutesOfDay(stops[0].hora_prevista) + 1440) % 1440
    : 0;
  return Math.max(route?.duracion_estimada_min || 0, span) || DEFAULT_DURATION;
}

/** Hora prevista de cada punto de control si el recorrido sale en `start`. */
export function schedule(stops, start) {
  return stops.map((stop, i) => ({
    id: stop.id,
    number: i + 1,
    name: stop.name,
    tolerance: stop.tolerancia_min,
    time: start ? new Date(start.getTime() +
      ((minutesOfDay(stop.hora_prevista) - minutesOfDay(stops[0].hora_prevista) + 1440) % 1440) * MINUTE) : null,
  }));
}

/** Primer recorrido programado o en curso que se cruza con el intervalo. */
export function conflict(trips, { field, id, start, end, exclude, now }) {
  if (!id || !start) return undefined;
  return trips.find((t) => {
    if (t.id === exclude || t[field]?.[0] !== id || t.fecha_fin_real) return false;
    if (!["programado", "en_curso"].includes(t.estado)) return false;
    const from = toDate(t.fecha_inicio).getTime();
    let to = toDate(t.fecha_fin_estimada)?.getTime() || from + DEFAULT_DURATION * MINUTE;
    if (t.estado === "en_curso") to = Math.max(to, now + MINUTE);
    return start.getTime() < to && from < end.getTime();
  });
}

/** Lista de motivos por los que no se puede guardar; vacía si la asignación es válida. */
export function problems({ route, stops, vehicleId, driverId, start, originalStart, trips, exclude, now, describe }) {
  const list = [];
  if (!route) list.push("Elija una ruta.");
  else if (stops.length < 2) list.push("La ruta necesita al menos dos paradas.");
  if (!vehicleId) list.push("Elija un vehículo.");
  if (!start || Number.isNaN(start.getTime())) {
    list.push("Indique la fecha y hora de salida.");
    return list;
  }
  const unchanged = originalStart && toDate(originalStart).getTime() === start.getTime();
  if (!unchanged && start.getTime() < now - PAST_MARGIN * MINUTE) list.push("La salida no puede estar en el pasado.");
  const end = new Date(start.getTime() + duration(route, stops) * MINUTE);
  for (const [field, id, who] of [["vehicle_id", vehicleId, "El vehículo"], ["conductor_id", driverId, "El conductor"]]) {
    const other = conflict(trips, { field, id, start, end, exclude, now });
    if (other) list.push(`${who} ya está asignado: ${describe(other)}`.replace(/\.?$/, "."));
  }
  return list;
}

/** En curso, próximas y vencidas (programadas cuya hora ya terminó sin iniciarse). */
export function groupTrips(trips, now, { routeId = "", vehicleId = "" } = {}) {
  const match = trips.filter((t) => (!routeId || t.ruta_id[0] === Number(routeId))
    && (!vehicleId || t.vehicle_id[0] === Number(vehicleId)));
  const start = (t) => toDate(t.fecha_inicio).getTime();
  const end = (t) => toDate(t.fecha_fin_estimada)?.getTime() || start(t) + DEFAULT_DURATION * MINUTE;
  const planned = match.filter((t) => t.estado === "programado");
  return [
    { key: "active", name: "En curso", trips: match.filter((t) => t.estado === "en_curso") },
    { key: "next", name: "Próximos", trips: planned.filter((t) => end(t) >= now).sort((a, b) => start(a) - start(b)) },
    { key: "expired", name: "Sin iniciar (hora vencida)", trips: planned.filter((t) => end(t) < now).sort((a, b) => start(b) - start(a)) },
  ];
}

export const WEEKDAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
const MAX_DAYS = 200;

/** Una hora después, para proponer la siguiente salida del día. */
export function nextDeparture(time) {
  const [h, m] = String(time || "06:00").split(":").map(Number);
  return `${two((h + 1) % 24)}:${two(m || 0)}`;
}

/** Datos que faltan para revisar un horario; los cruces los comprueba el servidor. */
export function timetableProblems({ routeId, from, to, days, rows }) {
  const list = [];
  if (!routeId) list.push("Elija una ruta.");
  const span = (Date.parse(to) - Date.parse(from)) / 86400000;
  if (!from || !to) list.push("Indique desde y hasta qué fecha.");
  else if (span < 0) list.push("La fecha final no puede ser anterior a la inicial.");
  else if (span >= MAX_DAYS) list.push(`El periodo no puede pasar de ${MAX_DAYS} días.`);
  if (!days.length) list.push("Elija al menos un día de servicio.");
  if (rows.some((r) => !r.time)) list.push("Indique la hora de cada salida.");
  if (rows.some((r) => !r.vehicleId)) list.push("Elija el vehículo de cada salida.");
  return list;
}
