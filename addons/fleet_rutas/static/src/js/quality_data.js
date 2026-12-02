/** @odoo-module **/
import { shortRoute as short } from "@fleet_rutas/js/dashboard_metrics";

/** Evidencia actual separada de las métricas persistidas del recorrido. */
export function buildQualityBoard({data, trips, measured, routes, trend, defs, goals, palette, status, classify, grain}) {
    const ids = new Set(trips.map(t => t.id));
    const tripMap = new Map(trips.map(t => [t.id, t]));
    const counts = groups => new Map((groups || []).filter(g => ids.has(g.recorrido_id[0]))
        .map(g => [g.recorrido_id[0], g.recorrido_id_count ?? g.__count ?? 0]));
    const gps = counts(data.gpsGroups), originals = counts(data.originalGroups);
    // Las novedades las escribe el conductor: no son detecciones automáticas que validar.
    const events = data.incidents.filter(i => ids.has(i.recorrido_id[0]) && i.tipo !== "novedad");
    const validated = events.filter(i => ["verdadero", "falso"].includes(i.validacion));
    const validatedTrips = new Set(validated.map(i => i.recorrido_id[0]));
    const evidence = {
        positions: [...gps.values()].reduce((a, b) => a + b, 0),
        originals: [...originals.values()].reduce((a, b) => a + b, 0),
        events: events.length, validated: validated.length,
        missingOriginals: measured.filter(m => m.calidad_sync_disponible && !originals.get(m.recorrido_id[0])).length,
        missingValidation: measured.filter(m => m.deteccion_validada && !validatedTrips.has(m.recorrido_id[0])).length,
        loaded: Array.isArray(data.gpsGroups) && Array.isArray(data.originalGroups),
    };
    const routeColor = id => palette[Math.abs(id - 1) % palette.length];
    const scatter = measured.filter(m => Number.isFinite(m.tiempo_respuesta_ms) && Number.isFinite(m.integridad_gps_pct))
        .map(m => {
            const trip = tripMap.get(m.recorrido_id[0]);
            return {key: String(trip.id), filterKey: String(trip.ruta_id[0]),
                label: `${trip.name || m.recorrido_id[1]} · ${trip.ruta_id[1]}`,
                x: m.tiempo_respuesta_ms, y: m.integridad_gps_pct, size: gps.get(trip.id) || 0,
                color: routeColor(trip.ruta_id[0])};
        });
    const legend = routes.filter(r => r.measured).map(r => ({key: String(r.id), label: short(r.name), color: routeColor(r.id)}));
    return {evidence, charts: [
        {id: "quality_matrix", title: "Mapa de metas por ruta", kind: "heatmap", unit: "", dimension: "route",
            columns: defs.map(d => ({key: d.field, label: d.label, unit: d.unit})),
            rows: routes.map(r => ({key: String(r.id), label: r.name, short: short(r.name),
                cells: defs.map(d => {
                    const value = r[d.field], state = classify(value, goals[d.field], d.better);
                    return {key: d.field, value, unit: d.unit, state, label: status[state].label,
                        target: goals[d.field], better: d.better};
                })})), note: "Color = cumplimiento de la meta; cada celda conserva su unidad."},
        {id: "quality_trend", title: "Integridad y exactitud en el tiempo", kind: "multiline", unit: "%", dimension: grain, max: 100,
            series: [{key: "integrity", label: "Integridad GPS", color: palette[0]}, {key: "sync", label: "Exactitud", color: palette[1]}],
            rows: trend.map(t => ({key: t.key, label: t.label, values: [t.integridad_gps_pct, t.exactitud_sincronizacion_pct]})),
            note: "Medias de las métricas guardadas; exactitud solo con disponibilidad marcada."},
        {id: "quality_compare", title: "Calidad de datos por ruta", kind: "columns", unit: "%", dimension: "route", max: 100,
            series: [{key: "integrity", label: "Integridad", color: palette[0]}, {key: "sync", label: "Exactitud", color: palette[1]},
                {key: "precision", label: "Precisión", color: palette[3]}],
            rows: routes.map(r => ({key: String(r.id), label: r.name, short: short(r.name),
                values: [r.integridad_gps_pct, r.exactitud_sincronizacion_pct, r.tasa_verdaderos_positivos_pct]})),
            note: "Las tres series comparten unidad (%); sus muestras pueden diferir."},
        {id: "quality_scatter", title: "Tiempo de cálculo frente a integridad", kind: "scatter", unit: "", dimension: "route",
            xLabel: "Tiempo de cálculo (ms)", yLabel: "Integridad GPS (%)", rows: scatter, legend,
            note: "Cada burbuja es un recorrido; tamaño = posiciones GPS. Ejes ajustados a la muestra."},
        {id: "quality_validation", title: "Validación actual de las incidencias", kind: "stacked", unit: "eventos", dimension: "route",
            series: [{key: "true", label: "Verdadero positivo", color: "#198038"}, {key: "false", label: "Falso positivo", color: "#da1e28"},
                {key: "pending", label: "Sin validar", color: "#a8a8a8"}],
            rows: routes.map(r => {
                const tripIds = new Set(trips.filter(t => t.ruta_id[0] === r.id).map(t => t.id));
                const selected = events.filter(i => tripIds.has(i.recorrido_id[0]));
                return {key: String(r.id), label: r.name, short: short(r.name), values: [
                    selected.filter(i => i.validacion === "verdadero").length,
                    selected.filter(i => i.validacion === "falso").length,
                    selected.filter(i => !["verdadero", "falso"].includes(i.validacion)).length]};
            }), note: "Conteos actuales: vacíos y pendientes se consideran sin validar."},
    ]};
}
