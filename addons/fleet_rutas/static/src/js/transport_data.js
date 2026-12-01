/** @odoo-module **/
import { shortRoute as short, summarize, toDate } from "@fleet_rutas/js/dashboard_metrics";

const mean = values => values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
const textValue = value => value === null ? "Sin muestra" : Number(value).toLocaleString("es-EC", {maximumFractionDigits: 1});
export function percentile(values, p) {
    if (!values.length) return null;
    const sorted = [...values].sort((a, b) => a - b), index = (sorted.length - 1) * p;
    return sorted[Math.floor(index)] + (sorted[Math.ceil(index)] - sorted[Math.floor(index)]) * (index % 1);
}

function transportBoard({data, trips, measured, routes, trend, stateRows, filters, palette, types, goals, classify, localDay, now, stop = 0, stopCohort = trips, allChecks = data.checks || []}) {
    const ids = new Set(trips.map(t => t.id)), tripMap = new Map(trips.map(t => [t.id, t]));
    const vehicleMap = new Map((data.vehicles || []).map(v => [v.id, v.license_plate || v.display_name]));
    const events = data.incidents.filter(i => ids.has(i.recorrido_id[0]));
    const grain = ["day", "month", "year"].includes(filters.grain) ? filters.grain : "day";
    const lengths = { year: 4, month: 7, day: 10 };
    const dateKey = value => localDay(value).slice(0, lengths[grain] || 10);
    const dateLabel = key => {
        if (grain === "day") return key.slice(8) + "/" + key.slice(5, 7);
        return grain === "month" ? key.slice(5) + "/" + key.slice(0, 4) : key;
    };
    const card = (label, value, unit = "", color = palette[0]) => ({field: label, label, value, unit, color});
    if (filters.tab === "rutas") {
        const durations = routes.map(route => {
            const paired = measured.filter(m => tripMap.get(m.recorrido_id[0]).ruta_id[0] === route.id).map(m => {
                const t = tripMap.get(m.recorrido_id[0]);
                const estimate = t.fecha_fin_estimada && t.fecha_inicio ? (toDate(t.fecha_fin_estimada) - toDate(t.fecha_inicio)) / 60000 : null;
                return {real: m.duracion_real_min, estimate};
            }).filter(p => Number.isFinite(p.real) && Number.isFinite(p.estimate) && p.estimate >= 0);
            return {key: String(route.id), label: route.name, short: short(route.name), values: [mean(paired.map(p => p.estimate)), mean(paired.map(p => p.real))]};
        });
        const delays = measured.map(m => m.retraso_promedio_min).filter(v => Number.isFinite(v) && v >= 0);
        const limits = [0, 1, 2, 3, 5, 10, 20, Infinity];
        const bins = limits.slice(0, -1).map((low, i) => ({key: String(i), label: i === limits.length - 2 ? "≥20" : `${low}–${limits[i + 1]}`, short: i === limits.length - 2 ? "≥20" : `${low}–${limits[i + 1]}`,
            values: [delays.filter(v => v >= low && v < limits[i + 1]).length]}));
        const average = mean(delays), deviation = average === null ? null : Math.sqrt(mean(delays.map(v => (v - average) ** 2)));
        return {charts: [
            {id: "operation_trend", wide: true, title: "Puntualidad y cumplimiento en el tiempo", kind: "multiline", unit: "%", max: 100, dimension: grain,
                series: [{key: "punctuality", label: "Puntualidad", color: palette[0]}, {key: "compliance", label: "Cumplimiento", color: palette[1]}],
                rows: trend.map(t => ({key: t.key, label: t.label, values: [t.pct_puntualidad, t.pct_cumplimiento_ruta]})), note: "Medias por período de las mediciones guardadas. Seleccione un punto para filtrar."},
            {id: "states", title: "Recorridos por estado", kind: "donut", unit: "recorridos", dimension: "tripState", rows: stateRows},
            {id: "operation_duration", title: "Duración real frente a programada", kind: "columns", unit: "min", dimension: "route", max: null,
                series: [{key: "planned", label: "Programada", color: palette[5]}, {key: "actual", label: "Real", color: palette[0]}], rows: durations,
                note: "Comparación emparejada: solo recorridos con métrica y fechas programadas válidas. No usa la duración actual de la ruta para viajes antiguos."},
            {id: "operation_delay", title: "Distribución del retraso por recorrido", kind: "columns", unit: "recorridos", dimension: "", max: null,
                series: [{key: "count", label: "Recorridos", color: palette[4]}], rows: bins,
                note: `Retraso promedio por recorrido (min). Mediana ${textValue(percentile(delays, .5))} · P90 ${textValue(percentile(delays, .9))} · P95 ${textValue(percentile(delays, .95))} · Desv. estándar ${textValue(deviation)}. Intervalos [inicio, fin); último sin límite.`},
        ]};
    }
    if (filters.tab === "incidencias") {
        const levels = [{key: "critica", label: "Crítica", color: "#a2191f"}, {key: "alta", label: "Alta", color: "#fd625e"},
            {key: "media", label: "Media", color: "#c19c00"}, {key: "baja", label: "Baja", color: "#8ad4eb"}, {key: "unknown", label: "Sin clasificar", color: "#a8a8a8"}];
        const pending = events.filter(i => !i.resuelta).sort((a, b) => {
            const rank = value => {const n = levels.findIndex(s => s.key === value); return n < 0 ? 4 : n;};
            return rank(a.severidad) - rank(b.severidad) || toDate(a.timestamp) - toDate(b.timestamp);
        });
        const dates = [...new Set(events.map(i => dateKey(i.timestamp)))].sort((a, b) => a.localeCompare(b));
        const detected = events.filter(i => i.tipo !== "novedad");
        return {cards: [card("Incidencias", events.length), card("Críticas pendientes", pending.filter(i => i.severidad === "critica").length, "", "#a2191f"),
            card("Resueltas", events.length ? events.filter(i => i.resuelta).length / events.length * 100 : null, "%", palette[1]),
            card("Validación confirmada", detected.filter(i => ["verdadero", "falso"].includes(i.validacion)).length, "de " + detected.length, palette[2])],
            facts: [{label: "Pendientes", value: pending.length, unit: ""}], charts: [
                {id: "incident_severity", title: "Incidencias por tipo y severidad", kind: "stacked", unit: "eventos", dimension: "incident", series: levels,
                    rows: Object.entries(types).map(([key, label]) => ({key, label, short: label, values: levels.map(s => events.filter(i => i.tipo === key && (s.key === "unknown" ? !levels.slice(0, 4).some(l => l.key === i.severidad) : i.severidad === s.key)).length)})),
                    note: "Conteos actuales. Seleccionar un tipo conserva los recorridos que presentaron ese evento."},
                {id: "incident_resolution", title: "Estado actual por fecha del evento", kind: "stacked", unit: "eventos", dimension: "",
                    series: [{key: "solved", label: "Resueltas", color: palette[1]}, {key: "pending", label: "Pendientes", color: palette[3]}],
                    rows: dates.map(key => {const selected = events.filter(i => dateKey(i.timestamp) === key); return {key, label: key, short: dateLabel(key), values: [selected.filter(i => i.resuelta).length, selected.filter(i => !i.resuelta).length]};}),
                    note: "Agrupado por detección, no por cierre: el sistema no guarda una fecha específica de resolución."},
                {id: "incident_pending", title: "Incidencias pendientes más graves", kind: "table", unit: "", dimension: "route",
                    columns: ["Severidad", "Tipo", "Ruta", "Vehículo", "Antigüedad"], rows: pending.slice(0, 8).map(i => {
                        const t = tripMap.get(i.recorrido_id[0]);
                        return {key: String(i.id), filterKey: String(t.ruta_id[0]), label: i.descripcion || types[i.tipo], values: [levels.find(s => s.key === i.severidad)?.label || "Sin clasificar", types[i.tipo] || i.tipo, short(t.ruta_id[1]), vehicleMap.get(t.vehicle_id?.[0]) || t.vehicle_id?.[1] || (t.vehicle_id ? "Vehículo " + t.vehicle_id[0] : "Sin vehículo"), Math.max(0, Math.floor((now - toDate(i.timestamp)) / 86400000)) + " d"]};
                    }), note: `Se muestran hasta 8 de ${pending.length} pendientes, ordenadas por severidad y antigüedad. Resolver no equivale a validar.`},
            ]};
    }
    if (filters.tab === "paradas") {
        const finalIds = new Set(trips.filter(t => ["completado", "con_incidencias"].includes(t.estado)).map(t => t.id));
        const checks = (data.checks || []).filter(c => finalIds.has(c.recorrido_id[0]));
        const grouped = new Map(), cohort = new Map(stopCohort.filter(t => ["completado", "con_incidencias"].includes(t.estado)).map(t => [t.id, t]));
        for (const c of allChecks.filter(c => cohort.has(c.recorrido_id[0]))) {
            if (!grouped.has(c.parada_id[0])) grouped.set(c.parada_id[0], []);
            grouped.get(c.parada_id[0]).push(c);
        }
        const stopRows = [...grouped].map(([id, selected]) => {
            const visited = selected.filter(c => c.cumplida), delay = mean(visited.map(c => Math.max(0, c.retraso_min)));
            const trip = cohort.get(selected[0].recorrido_id[0]);
            return {key: String(id), filterKey: String(id), label: selected[0].parada_id[1], delay,
                values: [selected[0].parada_id[1], short(trip.ruta_id[1]), textValue(delay) + (delay === null ? "" : " min"), textValue((selected.length - visited.length) / selected.length * 100) + " %", String(selected.length)]};
        }).sort((a, b) => (b.delay ?? -1) - (a.delay ?? -1));
        const maxDelay = Math.max(1, ...stopRows.map(r => r.delay || 0));
        stopRows.forEach(r => {r.bars = {2: (r.delay || 0) / maxDelay * 100};});
        const vehicles = (data.vehicles || []).filter(v => trips.some(t => t.vehicle_id?.[0] === v.id));
        const columns = routes.map(r => ({key: String(r.id), label: short(r.name), unit: "%"}));
        const visited = checks.filter(c => c.cumplida);
        return {cards: [card("Paradas evaluadas", checks.length), card("Visitas cumplidas", visited.length),
            card("Omisiones registradas", checks.length - visited.length, "", palette[3]),
            card("Retraso en visitas", mean(visited.map(c => Math.max(0, c.retraso_min))), "min", palette[2])],
            facts: [{label: "Rutas", value: routes.length, unit: ""}, {label: "Vehículos", value: vehicles.length, unit: ""}], charts: [
                {id: "stop_hotspots", title: "Paradas que concentran retrasos", kind: "table", unit: "", dimension: "stop", columns: ["Parada", "Ruta", "Retraso medio", "Omitidas", "Evaluaciones"], rows: stopRows.slice(0, 8),
                    note: "Hasta 8 paradas. Solo evaluaciones de recorridos finalizados; ausencia de evaluación no se considera omisión. Retraso positivo de visitas; los adelantos cuentan como 0."},
                {id: "vehicle_route", title: "Puntualidad por vehículo y ruta", kind: "heatmap", rowLabel: "Vehículo", unit: "%", dimension: "vehicle", columns,
                    rows: vehicles.map(v => ({key: String(v.id), label: v.display_name || v.license_plate, short: v.license_plate || v.display_name,
                        cells: routes.map(r => {const selected = trips.filter(t => t.vehicle_id?.[0] === v.id && t.ruta_id[0] === r.id); const value = summarize(selected, measured, events).pct_puntualidad; const state = classify(value, goals.pct_puntualidad, 1); return {key: String(r.id), value, unit: "%", state, label: state, target: goals.pct_puntualidad, better: 1};})})),
                    note: "Media de métricas por combinación. Seleccionar una fila filtra el vehículo. Sin muestra no equivale a cero."},
                {id: "route_comparison", title: "Comparación entre rutas", kind: "table", unit: "", dimension: "route",
                    columns: ["Ruta", "Recorridos", "Puntualidad %", "Cumplimiento %", "Retraso min", "Real − prog. min", "Incidencias"],
                    rows: routes.map(r => {const selected = measured.filter(m => tripMap.get(m.recorrido_id[0]).ruta_id[0] === r.id); const differences = selected.map(m => {const t = tripMap.get(m.recorrido_id[0]); return t.fecha_fin_estimada && t.fecha_inicio ? m.duracion_real_min - (toDate(t.fecha_fin_estimada) - toDate(t.fecha_inicio)) / 60000 : null;}).filter(Number.isFinite); return {key: String(r.id), label: r.name, values: [short(r.name), String(r.trips), textValue(r.pct_puntualidad), textValue(r.pct_cumplimiento_ruta), textValue(r.retraso_promedio_min), textValue(mean(differences)), String(r.incidents)]};}),
                    note: "Diferencia positiva: más duración que la programada. Valores de métricas guardadas; no se recalculan recorridos."},
            ]};
    }
    return {};
}

export function buildIntegrationBoard({logs = [], filters, palette, localDay, now}) {
    const selected = logs.filter(s => {
        const d = localDay(s.fecha_inicio), date = toDate(s.fecha_inicio);
        return date && (!filters.period || (date >= now - Number(filters.period) * 86400000 && date <= now)) &&
            (!filters.year || d.slice(0, 4) === String(filters.year)) && (!filters.month || d.slice(5, 7) === filters.month) && (!filters.day || d === filters.day);
    });
    const finished = selected.filter(s => ["completado", "error"].includes(s.estado));
    const completed = finished.filter(s => s.estado === "completado");
    const dates = [...new Set(finished.map(s => localDay(s.fecha_inicio)))].sort((a, b) => a.localeCompare(b));
    const globalNote='Ámbito global: solo fecha; no responde a ruta, vehículo ni origen de recorrido.';
    const extraCharts=[
        {id:'integration_success',title:'Estado de los intentos de sincronización',kind:'donut',unit:'intentos',dimension:'',rows:[{key:'ok',label:'Completados',value:completed.length,color:palette[0]},{key:'error',label:'Con error',value:finished.length-completed.length,color:'#d13438'},{key:'running',label:'En proceso',value:selected.length-finished.length,color:palette[4]}],note:globalNote},
        {id:'integration_duration',title:'Duración de sincronización por día',kind:'multiline',unit:'s',dimension:'',series:[{key:'seconds',label:'Duración media',color:palette[2]}],rows:dates.map(key=>({key,label:key.slice(8)+'/'+key.slice(5,7),values:[mean(finished.filter(s=>localDay(s.fecha_inicio)===key&&s.fecha_fin).map(s=>s.duracion_segundos))]})),note:globalNote+' Media de intentos con fecha de fin.'},
        {id:'integration_errors',title:'Registros con error por día',kind:'columns',unit:'registros',dimension:'',series:[{key:'errors',label:'Errores',color:palette[3]}],rows:dates.map(key=>({key,label:key.slice(8)+'/'+key.slice(5,7),values:[finished.filter(s=>localDay(s.fecha_inicio)===key).reduce((sum,s)=>sum+s.registros_error,0)]})),note:globalNote+' Conteos de registros; no son defectos únicos de software.'},
    ];
    return {extraCharts, facts: [{label: "Intentos completados", value: finished.length ? completed.length / finished.length * 100 : null, unit: "%"},
        {label: "Duración media", value: mean(finished.filter(s => s.fecha_fin).map(s => s.duracion_segundos)), unit: "s"},
        {label: "Duplicados evitados", value: finished.reduce((sum, s) => sum + s.registros_duplicados, 0), unit: ""}],
        chart: {id: "integration_history", wide: true, title: "Integración Traccar–Odoo por día", kind: "combo", unit: "registros", dimension: "", max: null,
            series: [{key: "new", label: "Posiciones nuevas", color: palette[1]}, {key: "errors", label: "Registros con error", color: palette[3]}],
            rows: dates.map(key => {const batch = finished.filter(s => localDay(s.fecha_inicio) === key); return {key, label: key.slice(8) + "/" + key.slice(5, 7), values: [batch.reduce((a, s) => a + s.registros_nuevos, 0), batch.reduce((a, s) => a + s.registros_error, 0)]};}),
            note: "Ámbito global: solo filtros de fecha. Ruta, vehículo y origen no aplican al log de sincronización. Barras = nuevos, línea = errores de registros; no son defectos únicos ni disponibilidad temporal."}};
}

/** Presentación gráfica: conserva denominadores y fechas del análisis original. */
export function buildTransportBoard(args) {
    const board=transportBoard(args), {filters,palette,trips,measured,stop}=args;
    if(filters.tab==='incidencias') {
        const c=board.charts.find(c=>c.id==='incident_pending');
        c.kind='bar';c.title='Antigüedad de incidencias pendientes';c.unit='días';
        c.rows=c.rows.map(r=>({...r,label:r.values[1]+' · '+r.values[2],value:Number(r.values[4].split(' ')[0]),color:r.values[0]==='Crítica'?'#a2191f':palette[3]}));
    }
    if(filters.tab==='paradas') {
        const stops=board.charts.find(c=>c.id==='stop_hotspots');stops.kind='bar';stops.unit='min';
        // Paradas con el mismo nombre (otra ruta, o una versión anterior de la misma) deben distinguirse.
        const names=stops.rows.map(r=>r.label), seen=new Map();
        stops.rows=stops.rows.map(r=>{
            if(names.filter(n=>n===r.label).length<2)return r;
            const label=r.label+' · '+r.values[1], n=(seen.get(label)||0)+1;seen.set(label,n);
            return {...r,label:n>1?label+' ('+n+')':label};
        });
        const delayColor=r=>r.delay>3?'#d13438':palette[0];
        stops.rows=stops.rows.map(r=>({...r,value:r.delay,color:stop&&r.key!==String(stop)?'#c8cfdb':delayColor(r)}));
        stops.note+=' Seleccione una parada para filtrar el tablero; otra vez para quitarla.';
        const routes=board.charts.find(c=>c.id==='route_comparison');
        const historicalTrips=new Map(trips.map(t=>[t.id,t]));
        const gapRows=args.routes.map(r=>({key:String(r.id),label:r.name,short:short(r.name),values:[mean(measured.filter(m=>historicalTrips.get(m.recorrido_id[0]).ruta_id[0]===r.id).map(m=>{
            const trip=historicalTrips.get(m.recorrido_id[0]);
            return Number.isFinite(m.duracion_real_min)&&trip.fecha_inicio&&trip.fecha_fin_estimada?m.duracion_real_min-(toDate(trip.fecha_fin_estimada)-toDate(trip.fecha_inicio))/60000:null;
        }).filter(Number.isFinite))]}));
        routes.title='Puntualidad y cumplimiento por ruta';routes.kind='columns';routes.unit='%';routes.max=100;
        routes.series=[{key:'punctuality',label:'Puntualidad',color:palette[0]},{key:'compliance',label:'Cumplimiento',color:palette[1]}];
        routes.rows=args.routes.map(r=>({key:String(r.id),label:r.name,short:short(r.name),values:[r.pct_puntualidad,r.pct_cumplimiento_ruta]}));
        routes.note='Medias por recorrido medido. Seleccione una ruta para filtrar el tablero.';
        if(stop){routes.title='Puntualidad y visitas a la parada por ruta';routes.series[1].label='Visitas cumplidas';}
        board.charts.push({id:'route_duration_gap',title:'Duración real menos programada',kind:'columns',unit:'min',dimension:'route',series:[{key:'gap',label:'Diferencia',color:palette[3]}],rows:gapRows,note:'Positivo: más tiempo que el programado; negativo: menos tiempo. Solo viajes con ambas duraciones.'});
        const map=new Map(trips.map(t=>[t.id,t]));
        board.charts.push({id:'route_scatter',title:'Duración frente a retraso por recorrido',kind:'scatter',unit:'',dimension:'trip',xLabel:'Duración real (min)',yLabel:'Retraso promedio (min)',
            rows:measured.filter(m=>Number.isFinite(m.duracion_real_min)&&Number.isFinite(m.retraso_promedio_min)).map(m=>{const t=map.get(m.recorrido_id[0]);return {key:String(t.id),filterKey:String(t.id),label:t.name+' · '+t.ruta_id[1],x:m.duracion_real_min,y:m.retraso_promedio_min,size:1,color:palette[t.ruta_id[0]%palette.length]};}),
            legend:args.routes.map(r=>({key:String(r.id),dimension:'route',label:short(r.name),color:palette[r.id%palette.length]})),note:'Cada punto es un recorrido medido; seleccione un punto para ver solo ese recorrido, o una ruta de la leyenda.'});
    }
    return board;
}
