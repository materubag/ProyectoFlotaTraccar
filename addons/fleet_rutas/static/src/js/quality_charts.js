/** @odoo-module **/
import { Component, xml } from "@odoo/owl";

/** Eje vertical de la dispersión: se ajusta a los datos sin pasar del 100 %. */
function scatterRange(chart, finite) {
    const percent = chart.yLabel?.includes('%');
    const floor = Math.floor(Math.min(...finite, percent ? 100 : 0) - .5);
    const min = Math.max(0, percent ? Math.min(99, floor) : floor);
    const ceil = Math.max(min + 1, Math.ceil(Math.max(min + 1, ...finite) + .5));
    return [min, percent ? Math.min(100, ceil) : ceil];
}

function axisMinimum(chart, finite, columns) {
    if (columns) return Math.min(0, ...finite);
    if (chart.unit !== '%') return 0;
    return Math.max(0, Math.floor((Math.min(100, ...finite) - 1) / 5) * 5);
}

function axisRange(chart, finite, columns) {
    return [axisMinimum(chart, finite, columns), chart.max || Math.max(1, Math.ceil(Math.max(0, ...finite) * 1.1))];
}

export class QualityChart extends Component {
    format(value) { return value === null || value === undefined ? "Sin muestra" : Number(value).toLocaleString("es-EC", {maximumFractionDigits: 1}); }
    choose(row) { const field = row.dimension || this.props.chart.dimension; if (field) this.props.select(field, row.filterKey || row.key); }
    chooseCell(row,cell){if(this.props.chart.id==='vehicle_route')this.props.select('vehicleRoute',{vehicle:row.key,route:cell.key});else this.choose(row);}
    key(ev, row) { if (["Enter", " "].includes(ev.key)) { ev.preventDefault(); this.choose(row); } }
    get stack() {
        const c = this.props.chart;
        const totals = c.rows.map(r => r.values.reduce((a, b) => a + b, 0));
        const max = Math.max(1, ...totals);
        return {max, rows: c.rows.map((r, i) => ({...r, total: totals[i], width: totals[i] / max * 100,
            parts: r.values.map((value, n) => ({...c.series[n], value, width: totals[i] ? value / totals[i] * 100 : 0}))}))};
    }
    get plot() {
        const c = this.props.chart, scatter = c.kind === "scatter", columns = ["columns", "combo"].includes(c.kind);
        const finite = c.rows.flatMap(r => scatter ? [r.y] : r.values).filter(Number.isFinite);
        const xs = scatter ? c.rows.map(r => r.x) : [];
        const [minY, maxY] = scatter ? scatterRange(c, finite) : axisRange(c, finite, columns);
        const minX = scatter && xs.length ? Math.max(0, Math.floor(Math.min(...xs) * .9 / 10) * 10) : 0;
        const maxX = scatter ? Math.max(minX + 10, Math.ceil(Math.max(1, ...xs) * 1.1 / 10) * 10) : 1;
        const right = 634, span = right - 64;
        const x = value => 64 + (value - minX) / (maxX - minX) * span;
        const y = value => 208 - (value - minY) / (maxY - minY) * 174;
        const position = (r, i) => {
            if (scatter) return x(r.x);
            if (columns) return 64 + (i + .5) * groupWidth;
            return 64 + (c.rows.length === 1 ? span/2 : i * span / (c.rows.length - 1));
        };
        const groupWidth = span / Math.max(1, c.rows.length);
        const maxSize = Math.max(1, ...c.rows.map(r => r.size || 0));
        const rows = c.rows.map((r, i) => ({...r, short: r.short || r.label, hitX:64+i*groupWidth, hitWidth:groupWidth,
            px: position(r, i),
            py: scatter ? y(r.y) : 0, radius: c.id==='route_scatter'?4:2+6.5*Math.sqrt((r.size || 0)/maxSize),
            showLabel: c.rows.length <= 6 || i % Math.ceil(c.rows.length / 5) === 0 || i === c.rows.length - 1,
            bars: columns ? r.values.map((value, s) => ({key: c.series[s].key, value, color: c.series[s].color,
                label: c.series[s].label, x: 64 + i * groupWidth + groupWidth * .15 + s * groupWidth * .7 / (c.kind === "combo" ? 1 : c.series.length),
                y: value === null ? y(0) : Math.min(y(0),y(value)), height: value === null ? 0 : Math.abs(y(0) - y(value)),
                width: Math.max(.5, groupWidth * .7 / (c.kind === "combo" ? 1 : c.series.length) - 3)})) : [],
        }));
        const series = (c.series || []).map((s, n) => {
            const points = rows.map(r => ({...r, value: r.values[n], py: r.values[n] === null ? null : y(r.values[n])}));
            return {...s, points, segments: points.slice(1).map((b, i) => ({key: i, a: points[i], b}))
                .filter(s => s.a.py !== null && s.b.py !== null)};
        });
        return {rows, series, right, zero:y(0), yTicks: [0, .5, 1].map(t => ({value: minY + t * (maxY - minY), y: 208 - t * 174})),
            xTicks: [0, .5, 1].map(t => ({value: minX + t * (maxX - minX), x: 64 + t * span}))};
    }
}
QualityChart.template = xml`
<div class="quality_visual">
 <div class="integration_facts" t-if="props.chart.facts"><div t-foreach="props.chart.facts" t-as="fact" t-key="fact.label"><span t-esc="fact.label"/><b><t t-esc="format(fact.value)"/> <small t-if="fact.value!==null" t-esc="fact.unit"/></b></div></div>
 <t t-if="props.chart.kind==='table'">
  <table class="analytics_data_table"><thead><tr><th t-foreach="props.chart.columns" t-as="col" t-key="col" t-esc="col"/></tr></thead><tbody>
   <tr t-foreach="props.chart.rows" t-as="r" t-key="r.key"><td t-foreach="r.values" t-as="cell" t-key="cell_index" t-att-title="r.label">
    <button t-if="cell_index===0 &amp;&amp; props.chart.dimension" class="analytics_text_btn" t-on-click="()=>this.choose(r)" t-esc="cell"/>
    <t t-else=""><span class="analytics_table_bar" t-if="r.bars &amp;&amp; r.bars[cell_index]!==undefined"><i t-att-style="'width:'+r.bars[cell_index]+'%'"/></span><t t-esc="cell"/></t>
   </td></tr>
   <tr t-if="!props.chart.rows.length"><td t-att-colspan="props.chart.columns.length">Sin registros en esta selección.</td></tr>
  </tbody></table>
 </t>
 <t t-elif="props.chart.kind==='heatmap'">
  <table class="quality_matrix"><thead><tr><th t-esc="props.chart.rowLabel||'Ruta'"/><th t-foreach="props.chart.columns" t-as="col" t-key="col.key" t-esc="col.label"/></tr></thead>
   <tbody><tr t-foreach="props.chart.rows" t-as="r" t-key="r.key"><th><button t-on-click="()=>this.choose(r)" t-att-title="r.label" t-esc="r.short"/></th>
    <td t-foreach="r.cells" t-as="cell" t-key="cell.key"><button t-att-class="'quality_cell '+cell.state" t-on-click="()=>this.chooseCell(r,cell)" t-att-title="r.label+': '+format(cell.value)+' '+cell.unit+' · '+cell.label+' · meta '+cell.target+' '+cell.unit"><b t-esc="format(cell.value)"/><small t-if="cell.value!==null" t-esc="cell.unit"/></button></td>
   </tr></tbody>
  </table>
  <div class="quality_status_legend"><span class="met">● En meta</span><span class="risk">● En riesgo</span><span class="missed">● Fuera</span><span class="unknown">● Sin muestra</span></div>
 </t>
 <t t-elif="props.chart.kind==='stacked'">
  <t t-set="s" t-value="stack"/>
  <div class="quality_stack_scale">0 — <t t-esc="s.max"/> eventos</div>
  <button t-foreach="s.rows" t-as="r" t-key="r.key" class="quality_stack_row" t-on-click="()=>this.choose(r)" t-att-title="r.label+': '+r.total+' eventos. Filtrar ruta.'">
   <span t-esc="r.short"/><span class="quality_stack_track"><span class="quality_stack_fill" t-att-style="'width:'+r.width+'%'">
    <i t-foreach="r.parts" t-as="part" t-key="part.key" t-att-style="'width:'+part.width+'%;background:'+part.color" t-att-title="part.label+': '+part.value"><t t-if="part.width>12" t-esc="part.value"/></i>
   </span></span><b t-esc="r.total"/>
  </button>
 </t>
 <t t-else="">
  <t t-set="p" t-value="plot"/>
  <p t-if="!p.rows.length" class="lb">Sin mediciones en esta selección.</p>
  <svg t-else="" viewBox="0 0 680 270" class="quality_cartesian" role="img" t-att-aria-label="props.chart.title">
   <t t-foreach="p.yTicks" t-as="tick" t-key="tick.y"><line x1="64" t-att-x2="p.right" t-att-y1="tick.y" t-att-y2="tick.y" class="analytics_gridline"/><text x="52" t-att-y="tick.y+4" text-anchor="end" t-esc="format(tick.value)"/></t>
   <line t-if="p.yTicks[0].value&lt;0" x1="64" t-att-x2="p.right" t-att-y1="p.zero" t-att-y2="p.zero" stroke="#64748b"/>
   <t t-if="props.chart.kind==='scatter'">
    <t t-foreach="p.xTicks" t-as="tick" t-key="tick.x"><text t-att-x="tick.x" y="231" text-anchor="middle" t-esc="format(tick.value)"/></t>
    <text x="350" y="258" text-anchor="middle" t-esc="props.chart.xLabel"/>
    <text x="17" y="135" transform="rotate(-90 17 135)" text-anchor="middle" t-esc="props.chart.yLabel"/>
    <circle t-foreach="p.rows" t-as="r" t-key="r.key" t-att-cx="r.px" t-att-cy="r.py" t-att-r="r.radius" t-att-fill="r.color" fill-opacity=".65" stroke="#ffffff" stroke-width="1" role="button" tabindex="0" class="quality_scatter_point" t-on-click="()=>this.choose(r)" t-on-keydown="ev=>this.key(ev,r)" t-att-aria-label="r.label+': '+props.chart.xLabel+' '+format(r.x)+', '+props.chart.yLabel+' '+format(r.y)"><title><t t-esc="r.label"/>: <t t-esc="format(r.x)"/> · <t t-esc="props.chart.yLabel"/> <t t-esc="format(r.y)"/></title></circle>
   </t>
   <t t-elif="props.chart.kind==='columns' || props.chart.kind==='combo'">
    <g t-foreach="p.rows" t-as="r" t-key="r.key" t-att-role="props.chart.dimension?'button':undefined" t-att-tabindex="props.chart.dimension?0:undefined" t-att-aria-label="r.label" t-on-click="()=>this.choose(r)" t-on-keydown="ev=>this.key(ev,r)">
     <rect t-att-x="r.hitX" y="28" t-att-width="r.hitWidth" height="210" fill="transparent"/>
     <t t-foreach="r.bars.filter(b=>props.chart.kind!=='combo'||b.key===props.chart.series[0].key)" t-as="bar" t-key="bar.key"><rect t-if="bar.value!==null" t-att-x="bar.x" t-att-y="bar.y" t-att-width="bar.width" t-att-height="bar.height" t-att-fill="bar.color" class="quality_column"><title><t t-esc="r.label"/> · <t t-esc="bar.label"/>: <t t-esc="format(bar.value)"/> <t t-esc="props.chart.unit"/></title></rect></t>
     <text t-if="r.showLabel" t-att-x="r.px" y="233" text-anchor="middle" t-esc="r.short.length>18?r.short.slice(0,17)+'…':r.short"/>
    </g>
    <t t-if="props.chart.kind==='combo'" t-foreach="p.series.slice(1)" t-as="series" t-key="series.key">
     <line t-foreach="series.segments" t-as="segment" t-key="segment.key" t-att-x1="segment.a.px" t-att-y1="segment.a.py" t-att-x2="segment.b.px" t-att-y2="segment.b.py" t-att-stroke="series.color" stroke-width="2.5"/>
     <circle t-foreach="series.points.filter(r=>r.py!==null)" t-as="r" t-key="r.key" t-att-cx="r.px" t-att-cy="r.py" r="4" t-att-fill="series.color"><title><t t-esc="r.key"/> · <t t-esc="series.label"/>: <t t-esc="format(r.value)"/></title></circle>
    </t>
   </t>
   <t t-else="">
    <g t-foreach="p.series" t-as="series" t-key="series.key">
     <line t-foreach="series.segments" t-as="segment" t-key="segment.key" t-att-x1="segment.a.px" t-att-y1="segment.a.py" t-att-x2="segment.b.px" t-att-y2="segment.b.py" t-att-stroke="series.color" stroke-width="2.5"/>
     <t t-foreach="series.points" t-as="r" t-key="r.key"><circle t-if="r.py!==null" t-att-cx="r.px" t-att-cy="r.py" r="4" t-att-fill="series.color" role="button" tabindex="0" class="quality_trend_point" t-on-click="()=>this.choose(r)" t-on-keydown="ev=>this.key(ev,r)" t-att-aria-label="series.label+' '+r.key+': '+format(r.value)+' '+props.chart.unit"><title><t t-esc="series.label"/> · <t t-esc="r.key"/>: <t t-esc="format(r.value)"/> <t t-esc="props.chart.unit"/></title></circle></t>
    </g>
    <text t-foreach="p.rows.filter(r=>r.showLabel)" t-as="r" t-key="r.key" t-att-x="r.px" y="233" text-anchor="middle" t-esc="r.label"/>
   </t>
  </svg>
 </t>
 <div class="quality_series_legend" t-if="props.chart.series"><span t-foreach="props.chart.series" t-as="series" t-key="series.key"><i t-att-style="'background:'+series.color"/><t t-esc="series.label"/></span></div>
 <div class="quality_series_legend" t-if="props.chart.legend"><button t-foreach="props.chart.legend" t-as="r" t-key="r.key" t-on-click="()=>this.choose(r)"><i t-att-style="'background:'+r.color"/><t t-esc="r.label"/></button></div>
 <p class="quality_chart_note" t-esc="props.chart.note"/>
</div>`;
