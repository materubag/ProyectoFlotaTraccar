/** @odoo-module **/
import { Component, useState, onMounted, onWillUpdateProps, onWillUnmount, useRef, xml } from "@odoo/owl";
import { buildAnalysis, DEFAULT_GOALS, INCIDENT_TYPES, localDay, METRIC_DEFS, normalizeGoals, STATUS } from "@fleet_rutas/js/analytics_data";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { QualityChart } from "@fleet_rutas/js/quality_charts";

import { generateAnalyticsData } from "@fleet_rutas/js/analytics_demo";

const format = value => value === null || value === undefined ? "Sin muestra" : Number(value).toLocaleString("es-EC",{maximumFractionDigits:1});
const point = (fraction,r=74) => ({x:100-r*Math.cos(Math.PI*fraction),y:100-r*Math.sin(Math.PI*fraction)});
const arc = (a,b) => {const p=point(a),q=point(b);return `M ${p.x} ${p.y} A 74 74 0 0 1 ${q.x} ${q.y}`;};

function chartView(c, expanded=false){
    if(c.kind==='heatmap'&&c.columns.length>8)c={...c,viewLabel:'8 de '+c.columns.length+' columnas',columns:c.columns.slice(0,8),rows:c.rows.map(r=>({...r,cells:r.cells.slice(0,8)})),note:(c.note||'')+' Mostrando 8 columnas; seleccione una ruta para explorar las restantes.'};
    const limit=c.kind==='scatter'?600:['bar','stacked','heatmap'].includes(c.kind)?(expanded?40:12):c.kind==='columns'?(expanded?80:24):240;
    if(c.rows.length<=limit)return c;
    const rows=['scatter','multiline','line','combo'].includes(c.kind)?Array.from({length:limit},(_,i)=>c.rows[Math.round(i*(c.rows.length-1)/(limit-1))]):c.rows.slice(0,limit);
    return {...c,rows,viewLabel:[c.viewLabel,rows.length+' de '+c.rows.length+' elementos'].filter(Boolean).join(' · '),note:(c.note||'')+' Vista: '+rows.length+' de '+c.rows.length+' elementos. Los KPIs usan toda la selección; filtre para explorar más.'};
}

class AnalysisChart extends Component {
    setup(){
        this.dialog=useService('dialog');
        this.trigger=useRef('zoomTrigger');
        this.zoomSource=useState({chart:this.props.chart});
        onWillUpdateProps(next=>{this.zoomSource.chart=next.chart;});
        onWillUnmount(()=>this.closeZoom?.());
    }
    zoom(){
        if(this.closeZoom)return;
        this.closeZoom=this.dialog.add(ChartModal,{
            source:this.zoomSource,
            select:(field,value)=>{this.props.select(field,value);this.closeZoom?.();},
        },{onClose:()=>{this.closeZoom=null;if(this.trigger.el?.isConnected)this.trigger.el.focus();}});
    }
    get chart(){return chartView(this.props.chart,!!this.props.expanded);}

    get plot() {
        const c=this.chart, rows=c.rows;
        const max=c.max||Math.max(1,c.target?c.target*1.2:0,...rows.map(r=>r.value??0));
        const points=rows.map((r,i)=>({...r,x:55+(rows.length===1?235:i*470/Math.max(1,rows.length-1)),
            y:r.value===null?182:182-Math.max(0,Math.min(1,r.value/max))*140,
            width:r.value===null?0:Math.max(0,Math.min(100,r.value/max*100)),
            showLabel:rows.length<=6||i%Math.ceil(rows.length/5)===0||i===rows.length-1}));
        return {max,points,target:c.target===null||c.target===undefined?null:Math.min(100,c.target/max*100),
            segments:points.slice(1).map((p,i)=>({id:i,a:points[i],b:p})).filter(s=>s.a.value!==null&&s.b.value!==null)};
    }
    get gauge() {
        const c=this.chart, max=c.max, target=c.target, high=c.better===1;
        const warning=high?Math.max(0,target-5):Math.min(max,target+Math.max(target*.25,target===0?1:0));
        const bounds=high?[0,warning,target,max]:[0,target,warning,max];
        const colors=high?[STATUS.missed.color,STATUS.risk.color,STATUS.met.color]:[STATUS.met.color,STATUS.risk.color,STATUS.missed.color];
        const bands=colors.map((color,i)=>({id:i,color,path:arc(Math.max(0,Math.min(1,bounds[i]/max)),Math.max(0,Math.min(1,bounds[i+1]/max)))})).filter((b,i)=>bounds[i+1]>bounds[i]);
        const value=c.rows[0].value, ratio=Math.max(0,Math.min(1,(value||0)/max));
        return {bands,needle:point(ratio,57),markA:point(target/max,84),markB:point(target/max,63),value,max};
    }
    get donut() {
        const total=this.chart.rows.reduce((s,r)=>s+(r.value||0),0); let accumulated=0;
        return {total,rows:this.chart.rows.map(r=>{
            const length=total?r.value/total*377:0,offset=-accumulated;accumulated+=length;
            return {...r,dash:`${length} ${377-length}`,offset,share:total?r.value/total*100:0};
        })};
    }
    format(value){return format(value);}
    choose(row){if(this.chart.dimension)this.props.select(this.chart.dimension,row.filterKey||row.key);}
    key(ev,row){if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();this.choose(row);}}
}
AnalysisChart.components={QualityChart};
AnalysisChart.template=xml`
<section t-att-class="'card analytics_chart kind_'+chart.kind+' chart_'+chart.id">
 <header t-if="!props.expanded"><h3><t t-esc="chart.title"/> <small t-if="chart.unit">(<t t-esc="chart.unit"/>)</small></h3><button class="analytics_zoom" t-ref="zoomTrigger" t-on-click="zoom" t-att-aria-label="'Ampliar gráfico: '+chart.title" title="Ampliar gráfico"><i class="fa fa-expand" aria-hidden="true"/></button></header>
 <small t-if="chart.viewLabel" class="analytics_view_limit">Vista: <t t-esc="chart.viewLabel"/> · KPIs de toda la selección</small>
 <t t-set="p" t-value="plot"/>
 <QualityChart t-if="['heatmap','multiline','columns','scatter','stacked','combo','table'].includes(chart.kind)" chart="chart" select="props.select"/>
 <t t-elif="chart.kind==='gauge'">
  <t t-set="g" t-value="gauge"/>
  <svg class="analytics_gauge" viewBox="0 0 200 154" role="img" t-att-aria-label="chart.title+': '+format(g.value)+' '+chart.unit+'; meta '+chart.target">
   <path t-foreach="g.bands" t-as="b" t-key="b.id" t-att-d="b.path" t-att-stroke="b.color" stroke-width="17" fill="none"/>
   <line t-att-x1="g.markA.x" t-att-y1="g.markA.y" t-att-x2="g.markB.x" t-att-y2="g.markB.y" stroke="#161616" stroke-width="2"/>
   <t t-if="g.value!==null"><line x1="100" y1="100" t-att-x2="g.needle.x" t-att-y2="g.needle.y" stroke="#161616" stroke-width="3"/><circle cx="100" cy="100" r="5" fill="#161616"/></t>
   <text x="18" y="118" text-anchor="middle">0</text><text x="184" y="118" text-anchor="middle" t-esc="format(g.max)"/>
   <text x="100" y="133" text-anchor="middle" class="gauge_value" t-esc="format(g.value)"/>
   <text x="100" y="150" text-anchor="middle">Meta de referencia: <t t-esc="format(chart.target)"/> <t t-esc="chart.unit"/></text>
  </svg>
 </t>
 <t t-elif="chart.kind==='donut'">
  <t t-set="d" t-value="donut"/>
  <div class="analytics_donut_wrap">
   <svg class="analytics_donut" viewBox="0 0 180 180" role="img" t-att-aria-label="chart.title+': '+d.total+' '+chart.unit">
    <circle cx="90" cy="90" r="60" fill="none" stroke="#e0e0e0" stroke-width="22"/>
    <circle t-foreach="d.rows.filter(r=>r.value)" t-as="r" t-key="r.key" cx="90" cy="90" r="60" fill="none" t-att-stroke="r.color" stroke-width="22" t-att-stroke-dasharray="r.dash" t-att-stroke-dashoffset="r.offset" transform="rotate(-90 90 90)" class="donut_slice" role="button" tabindex="0" t-att-aria-label="r.label+': '+r.value" t-on-click="()=>this.choose(r)" t-on-keydown="ev=>this.key(ev,r)"><title><t t-esc="r.label"/>: <t t-esc="r.value"/> (<t t-esc="format(r.share)"/> %)</title></circle>
    <text x="90" y="89" text-anchor="middle" class="donut_value" t-esc="d.total"/><text x="90" y="108" text-anchor="middle" t-esc="chart.unit"/>
   </svg>
   <div class="analytics_legend"><button t-foreach="d.rows" t-as="r" t-key="r.key" t-on-click="()=>this.choose(r)" t-att-disabled="!chart.dimension" t-att-title="format(r.share)+' %'"><i t-att-style="'background:'+r.color"/><span t-esc="r.label"/><b t-esc="r.value"/></button></div>
  </div>
 </t>
 <p class="lb" t-elif="!chart.rows.length">Sin mediciones en esta selección.</p>
 <t t-elif="chart.kind==='bar'">
  <div class="analytics_scale"><span>0</span><span><t t-esc="format(p.max)"/> <t t-esc="chart.unit"/></span></div>
  <button t-foreach="p.points" t-as="r" t-key="r.key" class="analytics_bar" t-on-click="()=>this.choose(r)" t-att-title="r.label+': '+format(r.value)+' '+chart.unit+'. Filtrar selección.'">
   <span class="analytics_bar_label" t-esc="r.label"/><span class="analytics_track"><i t-att-style="'width:'+r.width+'%;background:'+r.color"/><em t-if="p.target!==null" class="analytics_target_tick" t-att-style="'left:'+p.target+'%'"/></span><b t-esc="format(r.value)"/>
  </button>
  <small class="analytics_target_caption" t-if="p.target!==null">┆ Meta <t t-esc="chart.better===-1?'≤':'≥'"/> <t t-esc="format(chart.target)"/> <t t-esc="chart.unit"/></small>
 </t>
 <t t-else="">
  <svg class="analytics_line" viewBox="0 0 580 224" role="img" t-att-aria-label="chart.title+' ('+chart.unit+')'">
   <t t-foreach="[0,.5,1]" t-as="tick" t-key="tick"><line x1="55" x2="525" t-att-y1="182-tick*140" t-att-y2="182-tick*140" class="analytics_gridline"/><text x="43" t-att-y="186-tick*140" text-anchor="end" t-esc="format(p.max*tick)"/></t>
   <line t-if="p.target!==null" x1="55" x2="525" t-att-y1="182-p.target*1.4" t-att-y2="182-p.target*1.4" class="analytics_target_line"/>
   <line t-foreach="p.segments" t-as="s" t-key="s.id" t-att-x1="s.a.x" t-att-y1="s.a.y" t-att-x2="s.b.x" t-att-y2="s.b.y" class="analytics_segment" t-att-style="'stroke:'+chart.color"/>
   <g t-foreach="p.points" t-as="r" t-key="r.key" role="button" tabindex="0" class="analytics_point" t-on-click="()=>this.choose(r)" t-on-keydown="ev=>this.key(ev,r)" t-att-aria-label="r.key+': '+format(r.value)+' '+chart.unit+'. Filtrar período'">
    <title><t t-esc="r.key"/>: <t t-esc="format(r.value)"/> <t t-esc="chart.unit"/></title>
    <circle t-if="r.value!==null" t-att-cx="r.x" t-att-cy="r.y" r="5" t-att-style="'fill:'+chart.color"/>
    <text t-if="r.showLabel" t-att-x="r.x" y="209" text-anchor="middle" t-esc="r.label"/>
    <text t-if="r.value!==null &amp;&amp; (r_last || p.points.length &lt; 5)" t-att-x="r.x" t-att-y="r.y-13" text-anchor="middle" t-esc="format(r.value)"/>
   </g>
  </svg>
  <small class="analytics_target_caption" t-if="p.target!==null">┄ Meta de referencia: <t t-esc="format(chart.target)"/> <t t-esc="chart.unit"/></small>
 </t>
 <p t-if="chart.note &amp;&amp; ['bar','donut'].includes(chart.kind)" class="quality_chart_note" t-esc="chart.note"/>
</section>`;

/** Modal de Odoo: conserva el foco, el cierre con Escape y la interactividad. */
class ChartModal extends Component {
    setup(){
        const shell=useRef('shell');
        onMounted(()=>{
            const modal=shell.el.querySelector('[role="dialog"]');
            modal.setAttribute('aria-modal','true');modal.setAttribute('aria-label',this.props.source.chart.title);
            shell.el.querySelector('.analytics_modal_close').focus();
        });
    }
    onBackdrop(ev){if(ev.target.classList.contains('modal'))this.props.close();}
}
ChartModal.components={Dialog,AnalysisChart};
ChartModal.template=xml`
<div t-ref="shell" class="analytics_modal_shell" t-on-click="onBackdrop">
 <Dialog title="props.source.chart.title" size="'xl'" footer="false" contentClass="'analytics_chart_dialog'">
  <t t-set-slot="header">
   <h4 class="modal-title"><t t-esc="props.source.chart.title"/><small t-if="props.source.chart.unit"> (<t t-esc="props.source.chart.unit"/>)</small></h4>
   <button type="button" class="analytics_modal_close" aria-label="Cerrar gráfico ampliado" title="Cerrar" t-on-click="props.close"><i class="fa fa-times" aria-hidden="true"/></button>
  </t>
  <div class="o_fleet_rutas_dashboard analytics_modal_host"><div class="analytics_bi">
   <AnalysisChart chart="props.source.chart" expanded="true" select="props.select"/>
  </div></div>
 </Dialog>
</div>`;

export class FleetAnalytics extends Component {
 setup(){
  let saved={};try{saved=JSON.parse(sessionStorage.getItem("fleet_dashboard_analysis")||"{}")||{};}catch(_){}
  this.pages=[{id:"rutas",label:"Operación"},{id:"incidencias",label:"Incidencias"},{id:"paradas",label:"Rutas y paradas"},{id:"calidad",label:"Calidad e integración"}];
  this.state=useState({tab:this.pages.some(p=>p.id===saved.tab)?saved.tab:"rutas",route:saved.route||"",vehicle:saved.vehicle||"",period:saved.period??"30",origin:saved.origin||"auto",
   year:saved.year||"",month:saved.month||"",day:saved.day||"",incident:saved.incident||"",tripState:saved.tripState||"",grain:saved.grain||"day",
   goalMetric:saved.goalMetric||"pct_puntualidad",goalFilter:saved.goalFilter||"all",goals:normalizeGoals(saved.goals),filtersOpen:false,busy:false,error:"",demoMode:false,demoRevision:0,demoOpen:false,demoCount:5000,demoRoutes:12,demoDays:365});
  this.select=this.select.bind(this);
  this.months=["Enero","Febrero","Marzo","Abril","Mayo","Junio","Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"];
  this.status=STATUS;
 }
 get data(){void this.state.demoRevision;return this.state.demoMode?this.demoData:this.props;}
 get analysis(){
  const data=this.data,key=JSON.stringify([this.state.tab,this.state.route,this.state.vehicle,this.state.period,this.state.origin,this.state.year,this.state.month,this.state.day,this.state.incident,this.state.tripState,this.state.grain,this.state.goalMetric,this.state.goalFilter,this.state.goals]);
  const refs=[data.trips,data.metrics,data.incidents,data.routes,data.vehicles,data.checks,data.syncs,data.gpsGroups,data.originalGroups];
  if(!this.cached||key!==this.cached.key||refs.some((r,i)=>r!==this.cached.refs[i]))this.cached={key,refs,value:buildAnalysis(data,this.state)};
  return this.cached.value;
 }
 generateDemo(){try{this.demoData=generateAnalyticsData({count:Number(this.state.demoCount),routes:Number(this.state.demoRoutes),days:Number(this.state.demoDays)});this.reset();this.state.demoMode=true;this.state.demoRevision++;this.cached=null;this.state.error='';}catch(e){this.state.error=e.message;}}
 liveData(){this.state.demoMode=false;this.demoData=null;this.cached=null;this.reset();}

 get defs(){return METRIC_DEFS.filter(d=>d.group===(this.state.tab==="calidad"?"calidad":"rutas"));}
 get hasGoals(){return ["rutas","calidad"].includes(this.state.tab);}
 get pageLabel(){return this.pages.find(p=>p.id===this.state.tab).label;}
 get vehicleName(){return this.data.vehicles.find(v=>v.id===Number(this.state.vehicle))?.license_plate||"Todos los vehículos";}
 get years(){return [...new Set(this.data.trips.map(t=>localDay(t.fecha_inicio).slice(0,4)))].filter(Boolean).sort().reverse();}
 get days(){return [...new Set(this.data.trips.map(t=>localDay(t.fecha_inicio)))].filter(k=>(!this.state.year||k.startsWith(this.state.year))&&(!this.state.month||k.slice(5,7)===this.state.month)).sort().reverse();}
 get routeName(){return this.data.routes.find(r=>r.id===Number(this.state.route))?.name||"Todas las rutas";}
 get calendarLabel(){return this.state.period?`Últimos ${this.state.period} días`:this.state.day||[this.state.year||"Todos los años",this.state.month&&this.months[Number(this.state.month)-1]].filter(Boolean).join(" · ");}
 get filterCount(){return [this.state.route,this.state.vehicle,this.state.period,this.state.year,this.state.month,this.state.day,this.state.incident,this.state.tripState,this.state.origin!=="auto",this.state.goalFilter!=="all"].filter(Boolean).length;}
 get context(){return [this.routeName,this.state.vehicle&&this.vehicleName,this.calendarLabel,this.state.incident&&"Con "+this.incidentLabel(this.state.incident),this.state.tripState&&this.state.tripState.replaceAll("_"," "),this.state.goalFilter!=="all"&&this.status[this.state.goalFilter]?.label].filter(Boolean).join(" · ");}
 format(v){return format(v);}
 save(){const {tab,route,vehicle,period,origin,year,month,day,incident,tripState,grain,goalMetric,goalFilter,goals}=this.state;try{sessionStorage.setItem("fleet_dashboard_analysis",JSON.stringify({tab,route,vehicle,period,origin,year,month,day,incident,tripState,grain,goalMetric,goalFilter,goals}));}catch(_){}}
 change(field,value){
  this.state[field]=value;
  if(field==="period"){this.state.year="";this.state.month="";this.state.day="";}
  if(["year","month","day"].includes(field))this.state.period="";
  if(field==="tab")this.state.goalFilter="all";
  if(field==="year"){this.state.month="";this.state.day="";}
  if(field==="month")this.state.day="";
  if(field==="tab"&&!this.defs.some(d=>d.field===this.state.goalMetric)){this.state.goalMetric=this.defs[field==="rutas"?1:0].field;this.state.goalFilter="all";}
  this.save();
 }
 select(field,value){
  if(field==='vehicleRoute'){const clear=this.state.vehicle===value.vehicle&&this.state.route===value.route;this.state.vehicle=clear?'':value.vehicle;this.change('route',clear?'':value.route);return;}
  if(field==="month"&&value.length===7){const same=this.state.year===value.slice(0,4)&&this.state.month===value.slice(5);this.state.year=value.slice(0,4);this.change("month",same?"":value.slice(5));}
  else this.change(field,this.state[field]===value?"":value);
 }
 setGoal(def,ev){const n=Number(ev.target.value);if(ev.target.value===""||!Number.isFinite(n)||n<0||n>(def.unit==="%"?100:100000)){ev.target.value=this.state.goals[def.field];return;}this.state.goals[def.field]=n;this.save();}
 reset(){Object.assign(this.state,{route:"",vehicle:"",period:"",origin:"auto",year:"",month:"",day:"",incident:"",tripState:"",goalFilter:"all"});this.save();}
 resetGoals(){this.state.goals={...DEFAULT_GOALS};this.save();}
 incidentLabel(v){return INCIDENT_TYPES[v]||v;}
 spark(card){const source=card.spark||[];const values=source.filter(v=>v!==null);if(!values.length)return "";const lo=Math.min(...values),hi=Math.max(...values),span=hi-lo||1;let path="",gap=true;source.forEach((v,i)=>{if(v===null){gap=true;return;}path+=(gap?"M":"L")+(i*100/Math.max(1,source.length-1))+","+(25-(v-lo)/span*20)+" ";gap=false;});return path;}
 async exportPdf(){
  if(this.state.busy)return;this.state.busy=true;this.state.error="";
  const a=this.analysis;
  const payload={page:this.state.tab,title:"Análisis de "+this.pageLabel,
   filters:[this.routeName,this.state.vehicle&&this.vehicleName,this.calendarLabel,`Origen: ${a.origin}`,`Agrupación: ${{day:"día",month:"mes",year:"año"}[this.state.grain]}`,
    this.state.incident&&`Recorridos con ${this.incidentLabel(this.state.incident)}`,this.state.tripState&&`Estado: ${this.state.tripState}`,
    this.state.goalFilter!=="all"&&`Meta de ${a.goalDef.label}: ${this.status[this.state.goalFilter].label}`].filter(Boolean),
   updated:this.state.demoMode?"Prueba en memoria":this.props.updated,sample:`${a.summary.trips} recorridos / ${a.summary.measured} medidos. Metas de referencia editables.`+(a.evidence?` Evidencia actual: ${a.evidence.originals} posiciones con original; ${a.evidence.validated}/${a.evidence.events} eventos validados. KPIs y series son mediciones guardadas.`:''),cards:a.cards,facts:a.facts,charts:a.charts.filter(c=>c.kind!=="gauge").map(c=>chartView(c)),demo:this.state.demoMode};
  try{const form=new FormData();form.append("csrf_token",odoo.csrf_token);form.append("payload",JSON.stringify(payload));
   const r=await fetch("/fleet_rutas/analisis/pdf",{method:"POST",body:form,credentials:"same-origin"});if(!r.ok||!(r.headers.get("content-type")||"").includes("application/pdf"))throw new Error();
   const url=URL.createObjectURL(await r.blob()),link=document.createElement("a");link.href=url;link.download=`dashboard-${this.state.tab}.pdf`;link.click();setTimeout(()=>URL.revokeObjectURL(url),10000);
  }catch(_){this.state.error="No se pudo descargar el PDF. Reintente con la sesión activa.";}finally{this.state.busy=false;}
 }
}
FleetAnalytics.components={AnalysisChart};
FleetAnalytics.template=xml`
<div t-att-class="'fleet_analytics analytics_bi analytics_page_'+state.tab+(state.tab==='calidad'?' analytics_quality':'')">
 <div class="analytics_commandbar">
  <div class="analytics_heading"><h2><t t-esc="pageLabel"/> · Traza bus</h2><div class="analytics_header_sub"><t t-esc="analysis.origin==='simulado'?'Datos simulados':analysis.origin==='todos'?'Datos reales y simulados':'Datos reales'"/><t t-if="props.updated"> · <t t-if="state.demoMode">prueba en memoria</t><t t-else="">actualizado <t t-esc="props.updated"/></t></t></div></div>
  <div class="fleet_subtabs" role="tablist" aria-label="Análisis">
   <button t-foreach="pages" t-as="page" t-key="page.id" role="tab" t-att-aria-selected="state.tab===page.id?'true':'false'" t-att-class="state.tab===page.id?'active':''" t-on-click="()=>this.change('tab',page.id)" t-esc="page.label"/>
  </div>
  <div class="analytics_commands">
   <button class="btn s analytics_icon" aria-label="Prueba de carga" title="Prueba de carga" t-on-click="()=>state.demoOpen=!state.demoOpen"><i class="fa fa-flask" aria-hidden="true"/></button>
   <button class="btn s" t-on-click="()=>state.filtersOpen=!state.filtersOpen" t-att-aria-expanded="state.filtersOpen?'true':'false'" aria-controls="analytics_filters"><i class="fa fa-sliders" aria-hidden="true"/> Filtros <b t-if="filterCount" t-esc="filterCount"/></button>
   <button class="btn s analytics_icon" aria-label="Actualizar datos" t-att-disabled="state.demoMode" title="Actualizar datos" t-on-click="()=>props.onRefresh()"><i class="fa fa-refresh" aria-hidden="true"/></button>
   <button class="btn s analytics_icon" aria-label="Ver registros" t-att-disabled="state.demoMode" t-att-title="state.demoMode?'Salga de la prueba para abrir registros de Odoo':'Ver registros'" t-on-click="()=>props.onRecords(state.tab)"><i class="fa fa-table" aria-hidden="true"/></button>
   <button class="btn p" t-on-click="exportPdf" t-att-disabled="state.busy" aria-label="Descargar gráficos en PDF" title="Descargar gráficos en PDF"><i class="fa fa-download" aria-hidden="true"/> <t t-esc="state.busy?'…':'Exportar PDF'"/></button>
  </div>
 </div>
 <section t-if="state.demoOpen" class="analytics_demo_controls">
  <b>Generador de prueba</b><label>Recorridos<input type="number" min="10" max="20000" t-model="state.demoCount"/></label><label>Rutas<input type="number" min="1" max="40" t-model="state.demoRoutes"/></label><label>Días<input type="number" min="1" max="1095" t-model="state.demoDays"/></label><button class="btn p" t-on-click="generateDemo">Generar</button><button t-if="state.demoMode" class="btn s" t-on-click="liveData">Volver a Odoo</button>
 </section>
 <div t-if="state.demoMode" class="analytics_demo_banner" role="status">PRUEBA EN MEMORIA · <t t-esc="data.trips.length"/> recorridos sintéticos. Sin escrituras en Odoo. <button t-on-click="liveData">Salir de prueba</button></div>
 <section t-if="state.filtersOpen" id="analytics_filters" class="analytics_filter_panel" aria-label="Filtros y metas">
  <div class="analytics_filter_heading"><b>Filtrar análisis</b><button class="analytics_text_btn" t-on-click="reset"><i class="fa fa-undo" aria-hidden="true"/> Restablecer</button></div>
  <div class="analytics_filter_grid">
   <label>Ruta<select aria-label="Ruta" t-att-value="state.route" t-on-change="ev=>this.change('route',ev.target.value)"><option value="">Todas las rutas</option><option t-foreach="data.routes" t-as="r" t-key="r.id" t-att-value="r.id" t-esc="r.name"/></select></label>
   <label>Vehículo<select aria-label="Vehículo" t-att-value="state.vehicle" t-on-change="ev=>this.change('vehicle',ev.target.value)"><option value="">Todos los vehículos</option><option t-foreach="data.vehicles" t-as="v" t-key="v.id" t-att-value="v.id" t-esc="v.license_plate||v.display_name"/></select></label>
   <label>Período<select aria-label="Período" t-att-value="state.period" t-on-change="ev=>this.change('period',ev.target.value)"><option value="">Todo el historial</option><option value="7">Últimos 7 días</option><option value="30">Últimos 30 días</option><option value="90">Últimos 90 días</option></select></label>
   <label>Año<select aria-label="Año" t-att-value="state.year" t-on-change="ev=>this.change('year',ev.target.value)"><option value="">Todos los años</option><option t-foreach="years" t-as="year" t-key="year" t-att-value="year" t-esc="year"/></select></label>
   <label>Mes<select aria-label="Mes" t-att-value="state.month" t-on-change="ev=>this.change('month',ev.target.value)"><option value="">Todos los meses</option><option t-foreach="months" t-as="month" t-key="month" t-att-value="(month_index+1).toString().padStart(2,'0')" t-esc="month"/></select></label>
   <label>Día<select aria-label="Día" t-att-value="state.day" t-on-change="ev=>this.change('day',ev.target.value)"><option value="">Todos los días</option><option t-foreach="days" t-as="day" t-key="day" t-att-value="day" t-esc="day.split('-').reverse().join('/')"/></select></label>
   <label>Datos<select aria-label="Datos" t-att-value="state.origin" t-on-change="ev=>this.change('origin',ev.target.value)"><option value="auto">Automático</option><option value="real">Reales</option><option value="simulado">Simulados</option><option value="todos">Todos (mezclados)</option></select></label>
   <label>Agrupar evolución<select aria-label="Agrupar evolución" t-att-value="state.grain" t-on-change="ev=>this.change('grain',ev.target.value)"><option value="day">Por día</option><option value="month">Por mes</option><option value="year">Por año</option></select></label>
   <label t-if="hasGoals">Indicador de meta<select aria-label="Indicador de meta" t-att-value="analysis.goalDef.field" t-on-change="ev=>this.change('goalMetric',ev.target.value)"><option t-foreach="defs" t-as="def" t-key="def.field" t-att-value="def.field" t-esc="def.label"/></select></label>
   <label t-if="hasGoals">Cumplimiento de meta<select aria-label="Cumplimiento de meta" t-att-value="state.goalFilter" t-on-change="ev=>this.change('goalFilter',ev.target.value)"><option value="all">Todos los recorridos</option><option value="met">En meta</option><option value="risk">En riesgo</option><option value="missed">Fuera de meta</option><option value="unknown">Sin muestra</option></select></label>
  </div>
  <details t-if="hasGoals" class="analytics_goals"><summary><i class="fa fa-bullseye" aria-hidden="true"/> Metas de referencia · editables</summary><div class="analytics_goal_inputs"><label t-foreach="defs" t-as="def" t-key="def.field"><span><t t-esc="def.label"/> (<t t-esc="def.better===1?'≥':'≤'"/> <t t-esc="def.unit"/>)</span><input type="number" min="0" t-att-max="def.unit==='%'?100:100000" step="0.1" t-att-value="state.goals[def.field]" t-on-change="ev=>this.setGoal(def,ev)"/></label></div><button class="analytics_text_btn" t-on-click="resetGoals">Restaurar metas de referencia</button><div class="analytics_goal_preview"><AnalysisChart chart="analysis.charts.find(c=>c.kind==='gauge')" select="select"/></div></details>
 </section>
 <p class="fleet_notice is_error" t-if="state.error" role="alert" t-esc="state.error"/>
 <t t-set="a" t-value="analysis"/>
 <div class="analytics_selection"><span t-att-class="'pill '+(a.origin==='real'?'':'is_warning')" t-esc="a.origin==='simulado'?'Simulados':a.origin==='todos'?'Reales + simulados':'Reales'"/><span class="analytics_selection_text" t-att-title="context" t-esc="context"/><button t-if="filterCount" class="analytics_text_btn" t-on-click="reset" aria-label="Quitar filtros" title="Quitar filtros"><i class="fa fa-times" aria-hidden="true"/></button></div>
 <div class="analytics_kpis">
  <article class="card analytics_metric" t-foreach="a.cards" t-as="k" t-key="k.field" t-att-style="'--metric-color:'+k.color">
   <div class="analytics_metric_header"><span t-esc="k.label"/><span t-if="k.status" t-att-class="'analytics_status '+k.status"><i/><t t-esc="k.statusLabel"/></span></div>
   <div class="analytics_metric_value"><b t-esc="format(k.value)"/><small t-if="k.value!==null" t-esc="k.unit"/><svg t-if="k.spark" viewBox="0 0 100 30" class="analytics_spark" aria-hidden="true"><path t-att-d="spark(k)" fill="none" t-att-stroke="k.color" stroke-width="2"/></svg></div>
   <div t-if="k.target!==undefined" class="analytics_metric_goal">Meta <t t-esc="k.better===1?'≥':'≤'"/> <t t-esc="format(k.target)"/> <t t-esc="k.unit"/> <small>· referencia</small></div>
   <div t-if="k.evolution" t-att-class="'analytics_evolution '+(k.evolution.good===null?'neutral':k.evolution.good?'positive':'negative')" t-att-title="k.evolution.delta===null?k.evolution.label:'Evolución de los dos últimos períodos consecutivos; la cifra principal es la media de la selección.'">
    <i t-att-class="'fa '+(k.evolution.direction==='up'?'fa-arrow-up':k.evolution.direction==='down'?'fa-arrow-down':k.evolution.direction==='flat'?'fa-minus':'fa-ellipsis-h')"/>
    <t t-if="k.evolution.delta!==null"><b><t t-esc="format(Math.abs(k.evolution.delta))"/> <t t-esc="k.evolution.unit"/></b> · <t t-esc="k.evolution.label"/></t><t t-else="">Sin comparación</t>
   </div>
  </article>
 </div>
 <div class="analytics_facts"><div t-foreach="a.facts" t-as="fact" t-key="fact.label"><span t-esc="fact.label"/><b><t t-esc="format(fact.value)"/> <small t-if="fact.value!==null" t-esc="fact.unit"/></b></div><small><t t-esc="a.summary.measured"/> medidos · clic en un gráfico para filtrar</small></div>
 <p class="quality_evidence_notice" t-if="a.evidence &amp;&amp; a.evidence.loaded &amp;&amp; (a.evidence.missingOriginals || a.evidence.missingValidation)"><i class="fa fa-info-circle" aria-hidden="true"/> Evidencia por revisar: <t t-esc="a.evidence.missingOriginals"/> métricas sin JSON original y <t t-esc="a.evidence.missingValidation"/> sin eventos validados actualmente. Los KPIs muestran valores guardados.</p>
 <div class="analytics_charts"><AnalysisChart t-foreach="a.charts.filter(c=>c.kind!=='gauge')" t-as="chart" t-key="chart.id" chart="chart" select="select"/></div>
 <p class="lb analytics_footnote" t-if="state.tab==='calidad'">KPIs, matriz y series: métricas guardadas. Validación y originales: registros actuales. Tiempo de cálculo sin red ni interfaz.</p>
</div>`;
