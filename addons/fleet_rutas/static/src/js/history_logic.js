/** @odoo-module **/
/** Reglas del historial de recorridos. Sin dependencias, para poder probarlas. */

export const STATES = {
  programado: "Programado",
  en_curso: "En curso",
  completado: "Completado",
  con_incidencias: "Con incidencias",
  cancelado: "Cancelado",
};

export const TYPES = {
  retraso: "Retraso",
  parada_omitida: "Parada omitida",
  desviacion: "Desvío",
  incompleto: "Recorrido incompleto",
  senal_perdida: "Pérdida de señal",
  velocidad: "Exceso de velocidad",
  novedad: "Novedad del conductor",
};

const MINUTE = 60000;
const toDate = (value) => (value ? new Date(value.replace(" ", "T") + "Z") : null);
const two = (n) => String(n).padStart(2, "0");

/** Día local (AAAA-MM-DD) de una fecha UTC de Odoo, comparable con un campo de fecha. */
export function localDay(value) {
  const d = toDate(value);
  return d ? `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}` : "";
}

/** "realizados" excluye los programados: esos se gestionan en Asignaciones. */
export const DEFAULT_FILTERS = { from: "", to: "", routeId: "", vehicleId: "", state: "realizados", origin: "" };

export function filterTrips(trips, filters) {
  const f = { ...DEFAULT_FILTERS, ...filters };
  return trips.filter((t) => {
    if (f.routeId && t.ruta_id?.[0] !== Number(f.routeId)) return false;
    if (f.vehicleId && t.vehicle_id?.[0] !== Number(f.vehicleId)) return false;
    if (f.state === "realizados" && t.estado === "programado") return false;
    if (f.state && f.state !== "realizados" && t.estado !== f.state) return false;
    if (f.origin && (f.origin === "simulado") !== !!t.simulado) return false;
    const day = localDay(t.fecha_inicio);
    if (f.from && day < f.from) return false;
    if (f.to && day > f.to) return false;
    return true;
  });
}

const minutesBetween = (a, b) => (a && b ? Math.round((b - a) / MINUTE) : null);

/**
 * Programado frente a real. La distancia programada se toma de la medición, si existe,
 * porque la ruta pudo editarse después del recorrido. null significa "sin dato".
 */
export function compareTrip(trip, route, metric) {
  const start = toDate(trip.fecha_inicio);
  let end = toDate(trip.fecha_fin_estimada);
  if (!end && start && route?.duracion_estimada_min) {
    end = new Date(start.getTime() + route.duracion_estimada_min * MINUTE);
  }
  const realStart = toDate(trip.fecha_inicio_real);
  const realEnd = toDate(trip.fecha_fin_real);
  const started = !!realStart;
  const realKm = started ? Number(trip.distancia_real_km || 0) : null;
  let plannedKm = route?.distancia_estimada_km || null;
  if (metric) plannedKm = Number(metric.distancia_real_km) - Number(metric.diferencia_distancia_km);
  return {
    start: { planned: start, real: realStart, diff: minutesBetween(start, realStart) },
    end: { planned: end, real: realEnd, diff: minutesBetween(end, realEnd) },
    duration: { planned: minutesBetween(start, end), real: minutesBetween(realStart, realEnd) },
    distance: {
      planned: plannedKm,
      real: realKm,
      diff: plannedKm !== null && realEnd ? realKm - plannedKm : null,
    },
  };
}

const DELAY_TOLERANCE = 5; // minutos, la misma del retraso de inicio y llegada
const DISTANCE_TOLERANCE = 0.1; // diez por ciento de la distancia programada

function distanceTone(ratio) {
  if (ratio < -DISTANCE_TOLERANCE) return "rd";
  return ratio > DISTANCE_TOLERANCE ? "am" : "";
}

/**
 * Gravedad de cada diferencia: "" dentro de lo aceptable, "am" fuera de tolerancia y
 * "rd" si se recorrió bastante menos de lo previsto (recorrido a medias).
 */
export function differenceTones(c, tolerance = DELAY_TOLERANCE) {
  const outside = (value) => (value !== null && Math.abs(value) > tolerance ? "am" : "");
  const { planned, real } = c.duration;
  const km = c.distance.diff !== null && c.distance.planned ? c.distance.diff / c.distance.planned : 0;
  return {
    start: outside(c.start.diff),
    end: outside(c.end.diff),
    duration: outside(planned === null || real === null ? null : real - planned),
    distance: distanceTone(km),
  };
}

/** Mismo criterio que el modelo: puntual si el retraso no supera la tolerancia. */
export function stopStatus(check, tolerance, tripState) {
  if (check?.cumplida) {
    if (check.retraso_min > tolerance) return { key: "tarde", label: "Con retraso", tone: "am" };
    if (check.retraso_min < -tolerance) return { key: "antes", label: "Adelantada", tone: "am" };
    return { key: "puntual", label: "A tiempo", tone: "gn" };
  }
  if (["programado", "en_curso"].includes(tripState)) return { key: "pendiente", label: "Pendiente", tone: "" };
  if (tripState === "cancelado") return { key: "sin", label: "Sin visita", tone: "" };
  return { key: "omitida", label: "Omitida", tone: "rd" };
}

/**
 * Paradas del recorrido en orden. Si tiene controles registrados se usan esas paradas
 * (aunque la ruta haya cambiado); si no, las paradas activas de su ruta.
 */
export function stopRows(trip, stops, checks) {
  const byStop = new Map(checks.map((c) => [c.parada_id[0], c]));
  const own = stops
    .filter((p) => (byStop.size ? byStop.has(p.id) : p.active && p.ruta_id[0] === trip.ruta_id[0]))
    .sort((a, b) => a.secuencia - b.secuencia || a.id - b.id);
  const start = toDate(trip.fecha_inicio);
  return own.map((stop) => {
    const check = byStop.get(stop.id);
    const offset = Math.max((stop.minutos_desde_salida || 0) - (own[0].minutos_desde_salida || 0), 0);
    const visited = !!check?.cumplida;
    return {
      id: stop.id,
      name: stop.name,
      planned: start ? new Date(start.getTime() + offset * MINUTE) : null,
      real: visited ? toDate(check.timestamp_llegada) : null,
      delay: visited ? check.retraso_min : null,
      estimated: visited && !!check.llegada_estimada,
      tolerance: stop.tolerancia_min,
      status: stopStatus(check, stop.tolerancia_min, trip.estado),
    };
  });
}

export function countByTrip(incidents) {
  const counts = new Map();
  for (const i of incidents) counts.set(i.recorrido_id[0], (counts.get(i.recorrido_id[0]) || 0) + 1);
  return counts;
}

export function signed(value, unit, digits = 0) {
  if (value === null || value === undefined) return "—";
  const text = Math.abs(value).toFixed(digits);
  if (Number(text) === 0) return `Sin diferencia`;
  return `${value > 0 ? "+" : "−"}${text} ${unit}`;
}

const withUnit = (value, unit) => (unit ? `${value} ${unit}` : value);
const INDICATORS = [
  ["pct_cumplimiento_ruta", "Cumplimiento de ruta", "%"],
  ["pct_puntualidad", "Puntualidad", "%"],
  ["retraso_promedio_min", "Retraso promedio", "min"],
  ["pct_paradas_cumplidas", "Paradas cumplidas", "%"],
  ["pct_desviacion_ruta", "Desviación de ruta", "%"],
  ["frecuencia_incidencias", "Incidencias por hora", ""],
  ["integridad_gps_pct", "Integridad GPS", "%"],
  ["exactitud_sincronizacion_pct", "Exactitud Traccar–Odoo", "%", "calidad_sync_disponible"],
  ["tasa_verdaderos_positivos_pct", "Precisión de incidencias", "%", "deteccion_validada"],
  ["tiempo_respuesta_ms", "Tiempo del cálculo", "ms"],
];

/** Indicadores de un recorrido medido. Sin la muestra que exigen, no se muestran como cero. */
export function tripIndicators(metric) {
  if (!metric) return [];
  // Sin ninguna parada visitada Odoo guarda retraso 0, pero no hay llegada que medir.
  const missing = (field, requires) => (requires && !metric[requires]) ||
    (field === "retraso_promedio_min" && metric.pct_paradas_cumplidas === 0);
  return INDICATORS.map(([field, name, unit, requires]) => ({
    field,
    name,
    value: missing(field, requires) ? "Sin muestra"
      : withUnit(Number(metric[field] || 0).toFixed(1), unit),
  }));
}
