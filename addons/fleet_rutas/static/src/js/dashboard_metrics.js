/** @odoo-module **/
/** Cálculos del dashboard sobre los registros leídos. Sin dependencias, para poder probarlos. */

export const toDate = (value) => (value ? new Date(value.replace(" ", "T") + "Z") : null);

const DAY = 86400000;

/** "auto" muestra datos reales si ya hay recorridos reales medidos; nunca los mezcla. */
export function resolveOrigin(requested, trips, metrics) {
  if (requested !== "auto") return requested;
  const measured = new Set(metrics.map((m) => m.recorrido_id[0]));
  return trips.some((t) => !t.simulado && measured.has(t.id)) ? "real" : "simulado";
}

export function periodRange(days, now = Date.now()) {
  if (!days) return { current: null, previous: null };
  const span = Number(days) * DAY;
  return {
    current: [now - span, now],
    previous: [now - 2 * span, now - span],
  };
}

export function selectTrips(trips, { routeId, origin, range }) {
  return trips.filter((t) => {
    if (routeId && t.ruta_id[0] !== Number(routeId)) return false;
    if (origin === "real" && t.simulado) return false;
    if (origin === "simulado" && !t.simulado) return false;
    if (!range) return true;
    const start = toDate(t.fecha_inicio).getTime();
    return start >= range[0] && start < range[1];
  });
}

/** Media de los valores presentes: un dato que falta no cuenta como cero. */
const average = (rows, field) => {
  const values = rows.map((row) => row[field]).filter((v) => v !== null && v !== undefined && v !== "");
  return values.length ? values.reduce((sum, v) => sum + Number(v || 0), 0) / values.length : null;
};

/** Odoo guarda retraso 0 si el bus no visitó ninguna parada: ahí no hay retraso que medir. */
export const withoutFalseDelays = (metrics) => metrics.map((m) =>
  m.pct_paradas_cumplidas === 0 ? { ...m, retraso_promedio_min: null } : m);

/** Un valor null significa "sin muestra", que no es lo mismo que cero. */
export function summarize(trips, metrics, incidents) {
  const ids = new Set(trips.map((t) => t.id));
  const measured = withoutFalseDelays(metrics.filter((m) => ids.has(m.recorrido_id[0])));
  const events = incidents.filter((i) => ids.has(i.recorrido_id[0]));
  const measuredIds = new Set(measured.map((m) => m.recorrido_id[0]));
  const hours = measured.reduce((sum, m) => sum + Number(m.duracion_real_min || 0), 0) / 60;
  const measuredEvents = events.filter((i) => measuredIds.has(i.recorrido_id[0])).length;
  return {
    trips: trips.length,
    measured: measured.length,
    incidents: events.length,
    pct_cumplimiento_ruta: average(measured, "pct_cumplimiento_ruta"),
    pct_puntualidad: average(measured, "pct_puntualidad"),
    retraso_promedio_min: average(measured, "retraso_promedio_min"),
    pct_paradas_cumplidas: average(measured, "pct_paradas_cumplidas"),
    pct_desviacion_ruta: average(measured, "pct_desviacion_ruta"),
    diferencia_distancia_km: average(measured, "diferencia_distancia_km"),
    distancia_real_km: average(measured, "distancia_real_km"),
    duracion_real_min: average(measured, "duracion_real_min"),
    frecuencia_incidencias: hours > 0 ? measuredEvents / hours : null,
    integridad_gps_pct: average(measured, "integridad_gps_pct"),
    exactitud_sincronizacion_pct: average(
      measured.filter((m) => m.calidad_sync_disponible), "exactitud_sincronizacion_pct"),
    tiempo_respuesta_ms: average(measured, "tiempo_respuesta_ms"),
    tasa_verdaderos_positivos_pct: average(
      measured.filter((m) => m.deteccion_validada), "tasa_verdaderos_positivos_pct"),
  };
}

export function formatValue(value, digits = 1) {
  return value === null || value === undefined ? "Sin muestra" : value.toFixed(digits);
}

/** better: 1 si subir es mejorar, -1 si bajar es mejorar, 0 si no se juzga. */
export function compare(current, previous, better) {
  if (current === null || previous === null) return { text: "Sin período anterior comparable", tone: "" };
  const change = current - previous;
  if (Math.abs(change) < 0.05) return { text: "Igual que el período anterior", tone: "" };
  const direction = change * better > 0 ? "up" : "down";
  const tone = better ? direction : "";
  return {
    text: `${change > 0 ? "▲" : "▼"} ${Math.abs(change).toFixed(1)} frente al período anterior`,
    tone,
  };
}

export function byRoute(routes, trips, metrics, incidents) {
  return routes.map((route) => ({
    id: route.id,
    name: route.name,
    distance: route.distancia_estimada_km,
    ...summarize(trips.filter((t) => t.ruta_id[0] === route.id), metrics, incidents),
  }));
}

/** Series porcentuales del panel; el orden y el color de cada una no cambian con los filtros. */
export const SERIES = [
  { key: "cumplimiento", field: "pct_cumplimiento_ruta", name: "Cumplimiento" },
  { key: "puntualidad", field: "pct_puntualidad", name: "Puntualidad" },
  { key: "paradas", field: "pct_paradas_cumplidas", name: "Paradas cumplidas" },
];

/** Barras agrupadas por ruta. Una ruta sin recorridos medidos no se dibuja como cero. */
export function routeChart(rows) {
  const clamp = (v) => Math.max(0, Math.min(100, v));
  return {
    groups: rows.filter((r) => r.measured > 0).map((r) => ({
      id: r.id,
      name: r.name,
      measured: r.measured,
      bars: SERIES.map((s) => ({
        ...s,
        value: r[s.field],
        label: r[s.field] === null ? "Sin muestra" : `${r[s.field].toFixed(1)} %`,
        width: r[s.field] === null ? 0 : clamp(r[s.field]),
      })),
    })),
    without: rows.filter((r) => !r.measured).map((r) => r.name),
  };
}

/** Puntualidad y cumplimiento por día local, para los últimos días con mediciones. */
export function dailyTrend(trips, metrics, incidents, limit = 14) {
  const measured = new Set(metrics.map((m) => m.recorrido_id[0]));
  const days = new Map();
  for (const trip of trips) {
    if (!measured.has(trip.id)) continue;
    const date = toDate(trip.fecha_inicio);
    const key = [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"),
      String(date.getDate()).padStart(2, "0")].join("-");
    if (!days.has(key)) days.set(key, []);
    days.get(key).push(trip);
  }
  return [...days.keys()].sort((a, b) => a.localeCompare(b)).slice(-limit).map((key) => ({
    key,
    label: `${key.slice(8, 10)}/${key.slice(5, 7)}`,
    ...summarize(days.get(key), metrics, incidents),
  }));
}

/** Barras proporcionales al tipo más frecuente, de mayor a menor. */
export function incidentsByType(types, trips, incidents) {
  const ids = new Set(trips.map((t) => t.id));
  const selected = incidents.filter((i) => ids.has(i.recorrido_id[0]));
  const rows = Object.entries(types).map(([type, name]) => ({
    type,
    name,
    count: selected.filter((i) => i.tipo === type).length,
  }));
  const max = Math.max(1, ...rows.map((r) => r.count));
  return rows
    .map((r) => ({ ...r, width: (r.count / max) * 100, share: selected.length ? (r.count / selected.length) * 100 : 0 }))
    .sort((a, b) => b.count - a.count);
}

/** Nombre corto para ejes: sin código y, en «Ruta X: descripción», solo X. */
export function shortRoute(name) {
  const clean = String(name || "").replace(/^\[(?=[A-Z-]*\d)[A-Z0-9-]+\]\s*/, "");
  return clean.includes(":") ? clean.split(":")[0].replace(/^Ruta\s+/i, "") : clean;
}

const REPORT_CARDS = [
  ["Cumplimiento de rutas", "pct_cumplimiento_ruta", "%"], ["Puntualidad", "pct_puntualidad", "%"],
  ["Retraso promedio", "retraso_promedio_min", "min"], ["Paradas cumplidas", "pct_paradas_cumplidas", "%"],
  ["Desviación de ruta", "pct_desviacion_ruta", "%"], ["Diferencia de distancia", "diferencia_distancia_km", "km"],
  ["Tiempo de recorrido", "duracion_real_min", "min"], ["Incidencias", "incidents", "eventos"],
  ["Integridad GPS", "integridad_gps_pct", "%"], ["Exactitud Traccar–Odoo", "exactitud_sincronizacion_pct", "%"],
  ["Tiempo del cálculo", "tiempo_respuesta_ms", "ms"], ["Precisión de incidencias", "tasa_verdaderos_positivos_pct", "%"],
];
const REPORT_COLORS = ["#0057ff", "#e8710a", "#109d73", "#7c3aed"];

/** Instantánea del Resumen para el PDF; `text` traduce fechas, tipos, estados y vehículos como la pantalla. */
export function summaryReport(board, { filters, updated, text }) {
  const number = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  const shown = (v) => (number(v) === null ? "Sin muestra" : v.toFixed(1));
  const details = [...board.cards, ...board.quality];
  const cards = REPORT_CARDS.map(([label, field, unit], i) => {
    const panel = details.find((c) => c.name === label) || {};
    const change = panel.change?.text.replace("▲", "Sube").replace("▼", "Baja");
    const value = number(board.summary[field]);
    return { label, unit: value === null ? "" : unit, value, color: REPORT_COLORS[i % 4],
      detail: change || panel.detail || "" };
  });
  const series = (list) => list.map((s, i) => ({ key: s.key, label: s.name, color: REPORT_COLORS[i] }));
  const table = (id, title, columns, rows, note = "") =>
    ({ id, title, kind: "table", unit: "", columns, rows: rows.map((values, i) => ({ key: String(i), values })), note });
  // Solo rutas con recorridos en la selección; cinco filas siguen legibles en su recuadro.
  const routes = board.routes.filter((r) => r.trips > 0).sort((a, b) => b.measured - a.measured || b.trips - a.trips);
  return {
    page: "resumen", title: "Resumen de indicadores", filters, updated,
    sample: `${board.summary.trips} recorridos / ${board.summary.measured} medidos.`,
    cards, facts: [],
    charts: [
      { id: "summary_routes", title: "Resultados por ruta", kind: "columns", unit: "%", max: 100, series: series(board.series),
        rows: board.chart.groups.slice(0, 8).map((g) => ({ key: String(g.id), label: g.name, short: shortRoute(g.name),
          values: g.bars.map((b) => number(b.value)) })),
        note: board.chart.groups.length > 8 ? "Primeras 8 rutas con mediciones." : "Solo rutas con recorridos medidos." },
      { id: "summary_incidents", title: "Incidencias más frecuentes", kind: "bar", unit: "eventos",
        rows: board.incidentBars.map((i) => ({ key: i.type, label: i.name, value: i.count, color: REPORT_COLORS[0] })),
        note: `${board.summary.incidents} incidencias en la selección.` },
      { id: "summary_trend", title: "Evolución por día", kind: "multiline", unit: "%", max: 100,
        series: series(board.series.slice(0, 2)),
        rows: board.trend.map((d) => ({ key: d.key, label: d.label,
          values: [number(d.pct_cumplimiento_ruta), number(d.pct_puntualidad)] })),
        note: "Últimos días con recorridos medidos." },
      table("summary_comparison", "Comparación entre rutas",
        ["Ruta", "Recorridos", "Cumplimiento %", "Puntualidad %", "Retraso min", "Desviación %", "Incidencias"],
        routes.slice(0, 5).map((r) => [r.name, String(r.trips), shown(r.pct_cumplimiento_ruta), shown(r.pct_puntualidad),
          shown(r.retraso_promedio_min), shown(r.pct_desviacion_ruta), String(r.incidents)]),
        routes.length > 5 ? `5 de ${routes.length} rutas, primero las que tienen mediciones.` : "Rutas con recorridos en la selección."),
      table("summary_pending", "Incidencias pendientes", ["Tipo", "Fecha", "Descripción"],
        board.pending.map((i) => [text.type(i.tipo), text.stamp(i.timestamp), i.descripcion || ""]),
        `Se muestran ${board.pending.length} de ${board.pendingTotal} pendientes.`),
      table("summary_recent", "Últimos recorridos", ["Ruta", "Salida", "Vehículo", "Estado", "Datos"],
        board.recent.map((t) => [t.ruta_id[1], text.stamp(t.fecha_inicio), text.vehicle(t.vehicle_id),
          text.status(t.estado), text.origin(t)])),
    ],
  };
}
