/** @odoo-module **/
import {withoutFalseDelays, byRoute, periodRange, resolveOrigin, selectTrips, summarize, toDate } from "@fleet_rutas/js/dashboard_metrics";
import { buildQualityBoard } from "@fleet_rutas/js/quality_data";
import { buildTransportBoard, buildIntegrationBoard } from "@fleet_rutas/js/transport_data";

// Paleta categórica Carbon: independiente del acento de acciones y del semáforo.
export const PALETTE = ["#0057ff", "#0f9d76", "#7c3aed", "#e8710a", "#32a8c8", "#64748b"];
export const STATUS = {met: {label:"En meta",color:"#198038"}, risk:{label:"En riesgo",color:"#b28600"},
    missed:{label:"Fuera de meta",color:"#da1e28"}, unknown:{label:"Sin muestra",color:"#6f6f6f"}};
export const INCIDENT_TYPES = {retraso:"Retraso",parada_omitida:"Parada omitida",desviacion:"Desvío",
    incompleto:"Recorrido incompleto",senal_perdida:"Pérdida de señal",velocidad:"Exceso de velocidad",novedad:"Novedad del conductor"};
export const METRIC_DEFS = [
    {field:"pct_cumplimiento_ruta",label:"Cumplimiento",unit:"%",target:95,better:1,group:"rutas"},
    {field:"pct_puntualidad",label:"Puntualidad",unit:"%",target:95,better:1,group:"rutas"},
    {field:"retraso_promedio_min",label:"Retraso promedio",unit:"min",target:5,better:-1,group:"rutas"},
    {field:"pct_paradas_cumplidas",label:"Paradas cumplidas",unit:"%",target:98,better:1,group:"rutas"},
    {field:"integridad_gps_pct",label:"Integridad GPS",unit:"%",target:98,better:1,group:"calidad"},
    {field:"exactitud_sincronizacion_pct",label:"Exactitud Traccar–Odoo",unit:"%",target:99,better:1,group:"calidad",available:"calidad_sync_disponible"},
    {field:"tiempo_respuesta_ms",label:"Tiempo de cálculo",unit:"ms",target:250,better:-1,group:"calidad"},
    {field:"tasa_verdaderos_positivos_pct",label:"Precisión de incidencias",unit:"%",target:95,better:1,group:"calidad",available:"deteccion_validada"},
];
export const DEFAULT_GOALS = Object.fromEntries(METRIC_DEFS.map(d=>[d.field,d.target]));
export function localDay(value) {
    const d=toDate(value);
    return d ? [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-") : "";
}
export function goalState(value, target, better) {
    if (value === null || value === undefined) return "unknown";
    if (better*value >= better*target) return "met";
    const slack = target===0 ? 1 : 0;
    const margin = better===1 ? 5 : Math.max(target*.25, slack);
    return better*(value-target) >= -margin ? "risk" : "missed";
}
export function normalizeGoals(goals={}) {
    if(!goals||typeof goals!=="object")goals={};
    return Object.fromEntries(METRIC_DEFS.map(d=>{
        const n=goals[d.field];
        const top=d.unit==="%"?100:100000;
        return [d.field,typeof n==="number" && Number.isFinite(n) && n>=0 && n<=top ? n : d.target];
    }));
}
function metricValue(row, def) {
    if (!row || (def.available && !row[def.available])) return null;
    return typeof row[def.field]==="number" ? row[def.field] : null;
}
function nextBucket(key, grain) {
    const [y,m=1,d=1]=key.split("-").map(Number);
    const date=new Date(Date.UTC(y,grain==="year"?0:m-1,d));
    if(grain==="year")date.setUTCFullYear(y+1);
    else if(grain==="month")date.setUTCMonth(m);
    else date.setUTCDate(d+1);
    return date.toISOString().slice(0,KEY_LENGTH[grain]||10);
}
export function groupTrend(trips, metrics, incidents, grain="day") {
    const measured=new Set(metrics.map(m=>m.recorrido_id[0])); const groups=new Map();
    for(const t of trips) {
        if(!measured.has(t.id))continue;
        const key=localDay(t.fecha_inicio).slice(0,KEY_LENGTH[grain]||10);
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(t);
    }
    return [...groups.keys()].sort((a,b)=>a.localeCompare(b)).map(key=>({key,label:periodLabel(key,grain),...summarize(groups.get(key),metrics,incidents)}));
}
const KEY_LENGTH = {year:4, month:7, day:10};
function periodLabel(key, grain) {
    if(grain==="day")return key.slice(8)+"/"+key.slice(5,7);
    return grain==="month"?key.slice(5)+"/"+key.slice(0,4):key;
}
/** Mediciones de cada recorrido calculadas solo con su visita a la parada indicada. */
function atStop(data, stop) {
    const checks=(data.checks||[]).filter(c=>c.parada_id[0]===stop), byTrip=new Map();
    for(const c of checks){
        if(!byTrip.has(c.recorrido_id[0]))byTrip.set(c.recorrido_id[0],[]);
        byTrip.get(c.recorrido_id[0]).push(c);
    }
    const metrics=data.metrics.filter(m=>byTrip.has(m.recorrido_id[0])).map(m=>{
        const own=byTrip.get(m.recorrido_id[0]), visited=own.filter(c=>c.cumplida);
        const share=list=>list.length/own.length*100;
        return {...m,pct_paradas_cumplidas:share(visited),pct_cumplimiento_ruta:share(visited),pct_puntualidad:share(own.filter(c=>c.puntual)),
            retraso_promedio_min:visited.length?visited.reduce((sum,c)=>sum+Math.max(0,c.retraso_min),0)/visited.length:null};
    });
    return {...data,checks,metrics};
}
/** Cumple los filtros de calendario, vehículo y estado. */
function matches(trip, filters) {
    const key=localDay(trip.fecha_inicio);
    const rules=[
        [filters.year, ()=>key.slice(0,4)===String(filters.year)],
        [filters.month, ()=>key.slice(5,7)===String(filters.month).padStart(2,"0")],
        [filters.day, ()=>key===filters.day],
        [filters.vehicle, ()=>trip.vehicle_id?.[0]===Number(filters.vehicle)],
        [filters.from, ()=>key>=filters.from],
        [filters.to, ()=>key<=filters.to],
        [filters.tripState, ()=>trip.estado===filters.tripState],
    ];
    return rules.every(([active,test])=>!active||test());
}
/** Recorridos que entran en el análisis con todos los filtros aplicados. */
function cohort(data, filters, {origin, goalDef, goals, now}) {
    let trips=selectTrips(data.trips,{routeId:filters.route,origin,range:periodRange(filters.period,now).current}).filter(t=>matches(t,filters));
    if(filters.trip)trips=trips.filter(t=>t.id===Number(filters.trip));
    if(filters.incident){const ids=new Set(data.incidents.filter(i=>i.tipo===filters.incident).map(i=>i.recorrido_id[0]));trips=trips.filter(t=>ids.has(t.id));}
    if(filters.goalFilter && filters.goalFilter!=="all") {
        const rows=new Map(data.metrics.map(m=>[m.recorrido_id[0],m]));
        trips=trips.filter(t=>goalState(metricValue(rows.get(t.id),goalDef),goals[goalDef.field],goalDef.better)===filters.goalFilter);
    }
    return trips;
}
function direction(delta) {
    if(delta===null)return "none";
    if(Math.abs(delta)<.05)return "flat";
    return delta>0?"up":"down";
}
/** Cambio frente al período anterior, solo si ambos son consecutivos y tienen medición. */
function evolution(def, trend, grain) {
    const last=trend.at(-1), prev=trend.at(-2);
    const comparable=last && prev && nextBucket(prev.key,grain)===last.key && last[def.field]!==null && prev[def.field]!==null;
    const delta=comparable ? last[def.field]-prev[def.field] : null;
    return {delta,unit:def.unit==="%"?"pp":def.unit,direction:direction(delta),
        good:delta===null||Math.abs(delta)<.05?null:delta*def.better>0,
        label:comparable?`${last.label} vs ${prev.label}`:"Sin períodos consecutivos comparables"};
}
function goalCard(def, index, {summary, goals, trend, grain}) {
    const value=summary[def.field], target=goals[def.field], status=goalState(value,target,def.better);
    return {...def,value,target,status,statusLabel:STATUS[status].label,color:PALETTE[index],
        spark:trend.map(t=>t[def.field]),evolution:evolution(def,trend,grain)};
}
function countStates(trips) {
    const states={programado:"Programado",en_curso:"En curso",completado:"Completado",con_incidencias:"Con incidencias",cancelado:"Cancelado"};
    const colors={programado:"#12239e",en_curso:"#59b4d9",completado:"#118dff",con_incidencias:"#e66c37",cancelado:"#a19f9d"};
    const rows=Object.entries(states).map(([key,label])=>({key,label,value:trips.filter(t=>t.estado===key).length,color:colors[key]}));
    const unknown=trips.filter(t=>!states[t.estado]).length;
    if(unknown)rows.push({key:"unknown",label:"Sin estado",value:unknown,color:"#6f6f6f"});
    return rows;
}
/** Cifras de contexto cuando la sección no define las suyas. */
function summaryFacts(summary, evidence) {
    if(!evidence)return [
        {label:"Recorridos",value:summary.trips,unit:""},{label:"Incidencias",value:summary.incidents,unit:""},
        {label:"Duración media",value:summary.duracion_real_min,unit:"min"},{label:"Desviación GPS",value:summary.pct_desviacion_ruta,unit:"%"},
    ];
    return [
        {label:"Medidos",value:summary.measured,unit:""},{label:"Posiciones GPS",value:evidence.loaded?evidence.positions:null,unit:""},
        {label:"Con JSON original",value:evidence.loaded?evidence.originals:null,unit:""},
        {label:"Eventos validados",value:evidence.validated,unit:"de "+evidence.events},
    ];
}
function goalChart(def, goals, summary) {
    const value=summary[def.field], target=goals[def.field];
    return {id:"goal",title:`Meta · ${def.label}`,unit:def.unit,kind:"gauge",max:def.unit==="%"?100:Math.max(target*2,value||0,1),
        target,better:def.better,rows:[{key:def.field,label:def.label,value,color:STATUS[goalState(value,target,def.better)].color}]};
}
/** Una cohorte alimenta todos los gráficos, metas y el PDF. No modifica métricas persistidas. */
export function buildAnalysis(data, filters, now=Date.now()) {
    data={...data,metrics:withoutFalseDelays(data.metrics)};
    const goals=normalizeGoals(filters.goals); const quality=filters.tab==="calidad";
    const grain=["day","month","year"].includes(filters.grain)?filters.grain:"day";
    const defs=METRIC_DEFS.filter(d=>d.group===(quality?"calidad":"rutas"));
    const goalDef=defs.find(d=>d.field===filters.goalMetric)||defs[quality?0:1];
    const origin=resolveOrigin(filters.origin,data.trips,data.metrics);
    let trips=cohort(data,filters,{origin,goalDef,goals,now});
    // La parada elegida limita el análisis a sus visitas; el gráfico de paradas conserva todas para poder cambiar.
    const stop=filters.tab==="paradas"?Number(filters.stop)||0:0, stopCohort=trips, allChecks=data.checks||[];
    if(stop){data=atStop(data,stop);const visited=new Set(data.checks.map(c=>c.recorrido_id[0]));trips=trips.filter(t=>visited.has(t.id));}
    const summary=summarize(trips,data.metrics,data.incidents);
    const allRoutes=byRoute(data.routes.filter(r=>!filters.route||r.id===Number(filters.route)),trips,data.metrics,data.incidents);
    // Las comparaciones por ruta solo incluyen las que tienen mediciones.
    const routes=allRoutes.filter(r=>r.measured);
    const trend=groupTrend(trips,data.metrics,data.incidents,grain);
    const ids=new Set(trips.map(t=>t.id));const measured=data.metrics.filter(m=>ids.has(m.recorrido_id[0]));
    const cards=defs.map((def,index)=>goalCard(def,index,{summary,goals,trend,grain}));
    const stateRows=countStates(trips);
    const validated=measured.filter(m=>m.deteccion_validada).length;
    const synced=measured.filter(m=>m.calidad_sync_disponible).length;
    const qualityBoard=quality?buildQualityBoard({data,trips,measured,routes,trend,defs,goals,palette:PALETTE,status:STATUS,classify:goalState,grain}):null;
    const transport=buildTransportBoard({data,trips,measured,routes,trend,stateRows,filters,palette:PALETTE,types:INCIDENT_TYPES,goals,classify:goalState,localDay,now,stop,stopCohort,allChecks});
    const integration=quality?buildIntegrationBoard({logs:data.syncs,filters,palette:PALETTE,localDay,now}):null;
    if(integration)integration.chart.facts=integration.facts;
    return {origin,summary,cards:transport.cards||cards,goalDef,goals,grain,
        evidence:qualityBoard?.evidence,
        samples:{sync:synced,validation:validated},
        facts:transport.facts||summaryFacts(summary,qualityBoard?.evidence),
        charts:[...(quality?[...qualityBoard.charts,integration.chart,...integration.extraCharts]:(transport.charts||[])),
        ...(["rutas","calidad"].includes(filters.tab)?[goalChart(goalDef,goals,summary)]:[]),
        ]};
}
