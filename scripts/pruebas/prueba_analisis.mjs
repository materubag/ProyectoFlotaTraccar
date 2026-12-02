import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const source = name => readFileSync(new URL(`../../addons/fleet_rutas/static/src/js/${name}.js`, import.meta.url), "utf8");
const uri = src => "data:text/javascript;base64," + Buffer.from(src).toString("base64");
const {buildAnalysis, localDay, goalState, normalizeGoals} = await import(uri(source("analytics_data").replace("@fleet_rutas/js/dashboard_metrics", uri(source("dashboard_metrics"))).replace("@fleet_rutas/js/quality_data",uri(source("quality_data").replace("@fleet_rutas/js/dashboard_metrics",uri(source("dashboard_metrics"))))).replace("@fleet_rutas/js/transport_data",uri(source("transport_data").replace("@fleet_rutas/js/dashboard_metrics",uri(source("dashboard_metrics")))))));
const trip = (id, route, day, simulado = true) => ({id, ruta_id:[route,"R"+route], fecha_inicio:`2026-11-${day} 15:00:00`, simulado});
const data = {routes:[{id:1,name:"Huachi"},{id:2,name:"Ingahurco"}],
 trips:[trip(1,1,"10"),trip(2,2,"11"),trip(3,1,"12",false)],
 metrics:[{recorrido_id:[1,""],pct_puntualidad:80,integridad_gps_pct:99,calidad_sync_disponible:false,deteccion_validada:false},
 {recorrido_id:[2,""],pct_puntualidad:100,integridad_gps_pct:95,calidad_sync_disponible:true,exactitud_sincronizacion_pct:98,deteccion_validada:true,tasa_verdaderos_positivos_pct:90}],
 incidents:[{recorrido_id:[1,""],tipo:"retraso"},{recorrido_id:[2,""],tipo:"desviacion"}]};
const filters={origin:"simulado",tab:"rutas"};
let a=buildAnalysis(data,filters);
assert.equal(a.summary.trips,2);assert.equal(a.cards[1].value,90);
assert.equal(a.charts.find(c=>c.id==="operation_duration").rows.length,2);assert.equal(a.charts.find(c=>c.id==="operation_trend").rows.length,2);
a=buildAnalysis(data,{...filters,route:"1"});
assert.equal(a.summary.trips,1);assert.equal(a.cards[1].value,80);
assert.equal(a.charts.find(c=>c.id==="operation_trend").rows.length,1);assert.equal(a.summary.incidents,1);
a=buildAnalysis(data,{...filters,day:localDay(data.trips[1].fecha_inicio)});
assert.equal(a.summary.trips,1);assert.equal(a.cards[1].value,100);
a=buildAnalysis(data,{...filters,incident:"retraso"});assert.equal(a.summary.trips,1);assert.equal(a.cards[1].value,80);
a=buildAnalysis(data,{...filters,route:"2",incident:"retraso"});assert.equal(a.summary.measured,0);assert.equal(a.cards[0].value,null);
a=buildAnalysis(data,{...filters,tab:"calidad",route:"1"});assert.equal(a.cards[1].value,null);assert.equal(a.cards[3].value,null);
a=buildAnalysis(data,{...filters,tab:"calidad",route:"2"});assert.equal(a.cards[1].value,98);assert.equal(a.samples.validation,1);
a=buildAnalysis(data,{...filters,from:"2026-11-11",to:"2026-11-11"});assert.equal(a.summary.trips,1);
a=buildAnalysis(data,{...filters,origin:"real"});assert.equal(a.summary.trips,1);assert.equal(a.summary.measured,0);
const updated={...data,routes:[...data.routes,{id:9,name:"Ruta nueva"}],trips:[...data.trips,trip(4,9,"13")],metrics:[...data.metrics,{recorrido_id:[4,""],pct_puntualidad:60}]};
a=buildAnalysis(updated,filters);assert.equal(a.charts.find(c=>c.id==="operation_duration").rows.length,3);assert.equal(a.summary.measured,3);assert.equal(a.cards[1].value,80);
console.log("OK: filtros enlazados, fechas, separación de origen, ausencia de muestra y nuevas rutas/mediciones.");

// Calendario, comparación temporal y metas: casos de negocio del tablero BI.
a=buildAnalysis(data,{...filters,year:"2026",month:"11"});assert.equal(a.summary.trips,2);
a=buildAnalysis(data,{...filters,year:"2025"});assert.equal(a.summary.trips,0);
a=buildAnalysis(data,{...filters,month:"10"});assert.equal(a.summary.measured,0);
a=buildAnalysis(data,{...filters,grain:"month"});assert.equal(a.charts.find(c=>c.id==="operation_trend").rows.length,1);assert.equal(a.charts.find(c=>c.id==="operation_trend").dimension,"month");
a=buildAnalysis(data,filters);assert.equal(a.cards[1].evolution.delta,20);assert.equal(a.cards[1].evolution.good,true);
const separated={...data,trips:[data.trips[0],{...data.trips[1],fecha_inicio:"2026-11-13 15:00:00"}]};
a=buildAnalysis(separated,filters);assert.equal(a.cards[1].evolution.delta,null);
assert.equal(goalState(95,95,1),"met");assert.equal(goalState(90,95,1),"risk");assert.equal(goalState(89,95,1),"missed");
assert.equal(goalState(5,5,-1),"met");assert.equal(goalState(6.25,5,-1),"risk");assert.equal(goalState(6.3,5,-1),"missed");assert.equal(goalState(null,95,1),"unknown");
a=buildAnalysis(data,{...filters,goalMetric:"pct_puntualidad",goalFilter:"met"});assert.equal(a.summary.trips,1);assert.equal(a.cards[1].value,100);
a=buildAnalysis(data,{...filters,goalMetric:"pct_puntualidad",goalFilter:"risk",goals:{pct_puntualidad:85}});assert.equal(a.summary.trips,1);assert.equal(a.cards[1].value,80);
a=buildAnalysis(data,{...filters,tab:"calidad",goalMetric:"exactitud_sincronizacion_pct",goalFilter:"unknown"});assert.equal(a.summary.trips,1);assert.equal(a.cards[1].value,null);
assert.equal(normalizeGoals({pct_puntualidad:-1}).pct_puntualidad,95);assert.equal(normalizeGoals({pct_puntualidad:101}).pct_puntualidad,95);
const monthData={...data,trips:[{...data.trips[0],fecha_inicio:"2025-12-31 15:00:00"},{...data.trips[1],fecha_inicio:"2026-01-01 15:00:00"}]};
a=buildAnalysis(monthData,{...filters,grain:"month"});assert.equal(a.cards[1].evolution.delta,20);
console.log("OK: años/meses/días, agrupación, períodos consecutivos, semáforos, metas editables y filtros por meta sin confundir ausencia de muestra.");

// Evidencia actual independiente de las banderas de las métricas simuladas.
const evidenceData={...data,
 gpsGroups:[{recorrido_id:[1,""],recorrido_id_count:10},{recorrido_id:[2,""],__count:20}],
 originalGroups:[],incidents:[{recorrido_id:[1,""],tipo:"retraso",validacion:false},
 {recorrido_id:[2,""],tipo:"desviacion",validacion:"pendiente"}]};
a=buildAnalysis(evidenceData,{...filters,tab:"calidad"});
assert.deepEqual(a.charts.filter(c=>c.kind!=="gauge").map(c=>c.kind),["heatmap","multiline","columns","scatter","stacked","combo","donut","multiline","columns"]);
assert.equal(a.evidence.positions,30);assert.equal(a.evidence.originals,0);assert.equal(a.evidence.validated,0);
assert.equal(a.evidence.missingOriginals,1);assert.equal(a.evidence.missingValidation,1);
assert.deepEqual(a.charts.find(c=>c.kind==="stacked").rows.map(r=>r.values),[[0,0,1],[0,0,1]]);
assert.equal(a.charts.find(c=>c.kind==="heatmap").rows[0].cells[1].value,null);
a=buildAnalysis({...evidenceData,incidents:[{recorrido_id:[1,""],tipo:"retraso",validacion:"verdadero"},{recorrido_id:[2,""],tipo:"desviacion",validacion:"falso"}],originalGroups:[{recorrido_id:[2,""],recorrido_id_count:15}]},{...filters,tab:"calidad",route:"2"});
assert.equal(a.evidence.validated,1);assert.equal(a.evidence.positions,20);assert.equal(a.evidence.originals,15);assert.equal(a.evidence.missingValidation,0);
assert.deepEqual(a.charts.find(c=>c.kind==="stacked").rows[0].values,[0,1,0]);
console.log("OK: calidad diferenciada, evidencia agrupada por recorrido, validaciones vacías como pendientes y filtrado coherente por ruta.");

// Nuevas páginas: datos históricos emparejados, severidad, paradas finalizadas e integración global.
const expanded={...data,vehicles:[{id:10,license_plate:"BUS-1"},{id:20,license_plate:"BUS-2"}],
 trips:[{...data.trips[0],name:"T1",vehicle_id:[10,"BUS-1"],estado:"completado",fecha_fin_estimada:"2026-11-10 16:00:00"},
 {...data.trips[1],name:"T2",vehicle_id:[20,"BUS-2"],estado:"en_curso",fecha_fin_estimada:"2026-11-11 15:30:00"}],
 metrics:[{...data.metrics[0],duracion_real_min:70,retraso_promedio_min:0},{...data.metrics[1],duracion_real_min:40,retraso_promedio_min:30}],
 incidents:[{id:1,recorrido_id:[1,"T1"],tipo:"retraso",severidad:"critica",resuelta:false,validacion:false,timestamp:"2026-11-10 15:10:00"},
 {id:2,recorrido_id:[2,"T2"],tipo:"desviacion",severidad:"alta",resuelta:true,validacion:"verdadero",timestamp:"2026-11-11 15:10:00"}],
 checks:[{recorrido_id:[1,"T1"],parada_id:[100,"Terminal"],cumplida:true,retraso_min:-2},
 {recorrido_id:[1,"T1"],parada_id:[101,"Campus"],cumplida:false,retraso_min:0},
 {recorrido_id:[2,"T2"],parada_id:[102,"Hospital"],cumplida:false,retraso_min:0}],
 syncs:[{fecha_inicio:"2026-11-10 15:00:00",fecha_fin:"2026-11-10 15:00:02",estado:"completado",duracion_segundos:2,registros_nuevos:4,registros_duplicados:3,registros_error:0},
 {fecha_inicio:"2026-11-11 15:00:00",fecha_fin:"2026-11-11 15:00:04",estado:"error",duracion_segundos:4,registros_nuevos:0,registros_duplicados:0,registros_error:1}]};
a=buildAnalysis(expanded,filters);
assert.deepEqual(a.charts.find(c=>c.id==="operation_duration").rows.map(r=>r.values),[[60,70],[30,40]]);
assert.equal(a.charts.find(c=>c.id==="operation_delay").rows.reduce((n,r)=>n+r.values[0],0),2);
assert.equal(a.charts.find(c=>c.id==="operation_delay").rows.at(-1).values[0],1);
a=buildAnalysis(expanded,{...filters,vehicle:"10"});assert.equal(a.summary.trips,1);
a=buildAnalysis(expanded,{...filters,tab:"incidencias"});assert.equal(a.cards[1].value,1);assert.equal(a.cards[2].value,50);assert.equal(a.cards[3].value,1);
assert.equal(a.charts.find(c=>c.id==="incident_pending").rows.length,1);
a=buildAnalysis(expanded,{...filters,tab:"paradas"});assert.equal(a.cards[0].value,2);assert.equal(a.cards[2].value,1);assert.equal(a.cards[3].value,0);
assert.equal(a.charts.find(c=>c.id==="vehicle_route").rows.length,2);
assert.equal(a.charts.find(c=>c.id==="route_duration_gap").rows[0].values[0],10);
a=buildAnalysis(expanded,{...filters,tab:"calidad",route:"1",vehicle:"10"});
let integration=a.charts.find(c=>c.id==="integration_history");assert.equal(integration.facts[0].value,50);assert.equal(integration.facts[1].value,3);assert.equal(integration.facts[2].value,3);
a=buildAnalysis(expanded,{...filters,tab:"calidad",day:"2026-11-11"});integration=a.charts.find(c=>c.id==="integration_history");assert.equal(integration.facts[0].value,0);assert.equal(integration.rows.length,1);
console.log("OK: vehículo, fechas programadas históricas, histograma sin pérdida de extremos, incidencias reales, paradas en curso excluidas e integración con ámbito propio.");

const {generateAnalyticsData}=await import('./datos_dashboard.mjs');
const config={count:10000,routes:20,days:365,seed:741,now:Date.UTC(2026,10,28,20)};
const demo=generateAnalyticsData(config);
assert.deepEqual(demo,generateAnalyticsData(config));
assert.equal(demo.trips.length,10000);assert.equal(demo.checks.length,40000);
assert.ok(demo.trips.every(t=>t.simulado));
assert.throws(()=>generateAnalyticsData({count:50000}));
const start=performance.now();
for(const tab of ['rutas','incidencias','paradas','calidad']) {
 const view=buildAnalysis(demo,{origin:'simulado',tab},config.now);
 assert.equal(view.summary.trips,10000);
 assert.ok(view.charts.filter(c=>c.kind==='table').length===0);
 if(tab==='paradas') {
  assert.equal(view.charts.find(c=>c.id==='route_scatter').rows.length,10000);
  assert.equal(view.cards[0].value,40000);
 }
 if(tab==='calidad')assert.equal(view.charts.find(c=>c.id==='integration_success').rows.reduce((sum,r)=>sum+r.value,0),365);
}
console.log('OK: generador reproducible de 10.000 recorridos / 40.000 paradas; cuatro análisis en '+Math.round(performance.now()-start)+' ms.');

const {shortRoute}=await import(uri(source("dashboard_metrics")));
assert.deepEqual(["Ruta D","Ruta de prueba","[DEMO] Centro - UTA","[RUTA-01] Ruta Norte: Residencias"].map(shortRoute),
 ["Ruta D","Ruta de prueba","[DEMO] Centro - UTA","Norte"]);
a=buildAnalysis({...data,routes:[...data.routes,{id:7,name:"Sin viajes"}]},{...filters,tab:"calidad"});
assert.equal(a.charts.find(c=>c.id==="quality_matrix").rows.length,2);
console.log("OK: nombres cortos legibles y rutas sin mediciones fuera de las comparaciones.");

// OWL detiene la pantalla (modo desarrollador) si dos elementos de un t-foreach comparten t-key.
const unique=(list,key,name)=>{const keys=list.map(x=>x[key]);assert.ok(keys.every(k=>k!==undefined),name+": falta "+key);assert.equal(new Set(keys).size,keys.length,name+": "+key+" repetido");};
for(const tab of ["rutas","incidencias","paradas","calidad"]){
 const view=buildAnalysis(data,{...filters,tab});
 unique(view.cards,"field",tab+" indicadores");unique(view.facts,"label",tab+" datos");unique(view.charts,"id",tab+" gráficos");
}
console.log("OK: claves únicas de indicadores, datos y gráficos en las cuatro pantallas.");

// Rutas y paradas: elegir una parada o un recorrido actualiza el resto de gráficos.
const visit=(id,stop,delay,done=true,onTime=false)=>({recorrido_id:[id,""],parada_id:[stop,"Punto "+stop],cumplida:done,retraso_min:delay,puntual:onTime});
const stopData={routes:[{id:1,name:"Test"}],vehicles:[{id:5,license_plate:"Bus01"}],incidents:[],
 trips:[1,2].map(id=>({...trip(id,1,"1"+id),name:"V"+id,estado:"completado",vehicle_id:[5,"Bus01"],fecha_fin_estimada:`2026-11-1${id} 15:30:00`})),
 metrics:[1,2].map(id=>({recorrido_id:[id,""],pct_puntualidad:50,pct_cumplimiento_ruta:0,retraso_promedio_min:4,duracion_real_min:30+id})),
 checks:[visit(1,10,1,true,true),visit(1,11,9),visit(2,10,3),visit(2,11,0,false)]};
const board=extra=>buildAnalysis(stopData,{...filters,tab:"paradas",...extra});
const chart=(view,id)=>view.charts.find(c=>c.id===id);
a=board({});assert.equal(a.cards[0].value,4);assert.equal(chart(a,"stop_hotspots").dimension,"stop");assert.equal(chart(a,"route_scatter").dimension,"trip");
a=board({stop:"10"});
assert.deepEqual(a.cards.map(c=>c.value),[2,2,0,2]);
assert.equal(chart(a,"vehicle_route").rows[0].cells[0].value,50);
assert.deepEqual(chart(a,"route_comparison").rows[0].values,[50,100]);
assert.deepEqual(chart(a,"route_scatter").rows.map(r=>r.y),[1,3]);
assert.equal(chart(a,"stop_hotspots").rows.length,2);assert.equal(chart(a,"stop_hotspots").rows.find(r=>r.key==="11").color,"#c8cfdb");
a=board({stop:"11"});assert.deepEqual(a.cards.map(c=>c.value),[2,1,1,9]);assert.equal(chart(a,"vehicle_route").rows[0].cells[0].value,0);
a=board({trip:"2"});assert.equal(a.summary.trips,1);assert.deepEqual(a.cards.map(c=>c.value),[2,1,1,3]);assert.equal(chart(a,"route_scatter").rows.length,1);
console.log("OK: la parada y el recorrido elegidos actualizan indicadores y gráficos.");

// Sin paradas visitadas no hay retraso, las novedades cuentan como incidencia y las paradas homónimas se distinguen.
const noVisit={...stopData,metrics:[{...stopData.metrics[0],pct_paradas_cumplidas:0,retraso_promedio_min:0},{...stopData.metrics[1],pct_paradas_cumplidas:50,retraso_promedio_min:6}],
 incidents:[{recorrido_id:[1,""],tipo:"novedad",timestamp:"2026-11-11 15:00:00"},{recorrido_id:[1,""],tipo:"retraso",timestamp:"2026-11-11 15:00:00"}],
 checks:[visit(1,10,1),{...visit(1,11,9),parada_id:[11,"Punto 10"]}]};
a=buildAnalysis(noVisit,filters);assert.equal(a.summary.retraso_promedio_min,6);
assert.equal(chart(a,"operation_delay").rows.reduce((sum,r)=>sum+r.values[0],0),1);
a=buildAnalysis(noVisit,{...filters,tab:"incidencias"});
assert.equal(chart(a,"incident_severity").rows.reduce((sum,r)=>sum+r.values.reduce((x,y)=>x+y,0),0),a.cards[0].value);
assert.equal(a.cards[3].unit,"de 1");
a=buildAnalysis(noVisit,{...filters,tab:"calidad"});assert.equal(a.evidence.events,1);
a=buildAnalysis(noVisit,{...filters,tab:"paradas"});
assert.equal(new Set(chart(a,"stop_hotspots").rows.map(r=>r.label)).size,2);
console.log("OK: sin retrasos ficticios, novedades contadas y paradas homónimas distinguidas.");
