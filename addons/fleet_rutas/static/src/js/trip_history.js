/** @odoo-module **/
/** Historial unificado: filtros, lista de recorridos y detalle en una sola pantalla. */
import { Component, onWillStart, onWillUpdateProps, useState, xml } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import {
  DEFAULT_FILTERS, STATES, TYPES, compareTrip, countByTrip, differenceTones, filterTrips, signed, stopRows, tripIndicators,
} from "@fleet_rutas/js/history_logic";

const PAGE = 25;
const STORAGE = "fleet_history_filters";
const TONES = { completado: "gn", con_incidencias: "rd", cancelado: "rd", en_curso: "am", programado: "am" };

export class TripHistory extends Component {
  setup() {
    this.rpc = useService("rpc");
    this.actions = useService("action");
    this.states = STATES;
    let saved = {};
    try {
      saved = JSON.parse(sessionStorage.getItem(STORAGE) || "{}");
    } catch (e) {}
    this.state = useState({
      filters: { ...DEFAULT_FILTERS, ...saved },
      limit: PAGE,
      view: "mapa",
      checks: [],
      checksFor: null,
      error: "",
      measuring: false,
      measureMessage: "",
    });
    this.request = 0;
    onWillStart(() => { this.loadChecks(this.props); });
    // El panel vuelve a leer cada pocos segundos; el detalle se actualiza con cada lectura.
    onWillUpdateProps((next) => { this.loadChecks(next); });
  }

  tripFor(props) {
    return props.trips.find((t) => t.id === props.tripId)
      || filterTrips(props.trips, this.state.filters)[0];
  }

  async loadChecks(props) {
    const trip = this.tripFor(props);
    if (!trip) return;
    const request = ++this.request;
    try {
      const checks = await this.rpc("/web/dataset/call_kw", {
        model: "fleet.cumplimiento.parada",
        method: "search_read",
        args: [],
        kwargs: {
          domain: [["recorrido_id", "=", trip.id]],
          fields: ["parada_id", "cumplida", "timestamp_llegada", "retraso_min", "llegada_estimada"],
        },
      });
      if (request !== this.request) return;
      Object.assign(this.state, { checks, checksFor: trip.id, error: "" });
    } catch (e) {
      if (request === this.request) this.state.error = "No se pudieron cargar las paradas del recorrido.";
    }
  }

  get list() {
    return filterTrips(this.props.trips, this.state.filters);
  }
  get visible() {
    return this.list.slice(0, this.state.limit);
  }
  get counts() {
    return countByTrip(this.props.incidents);
  }
  get trip() {
    return this.tripFor(this.props);
  }
  get filtered() {
    return Object.keys(DEFAULT_FILTERS).some((k) => this.state.filters[k] !== DEFAULT_FILTERS[k]);
  }

  get detail() {
    const trip = this.trip;
    const route = this.props.routes.find((r) => r.id === trip.ruta_id?.[0]);
    const metric = this.props.metrics.find((m) => m.recorrido_id[0] === trip.id);
    const c = compareTrip(trip, route, metric);
    const tone = differenceTones(c);
    const ready = this.state.checksFor === trip.id;
    const stops = ready ? stopRows(trip, this.props.stops, this.state.checks) : [];
    const km = (v) => (v === null ? "—" : `${v.toFixed(2)} km`);
    const min = (v) => (v === null ? "—" : `${v} min`);
    return {
      ready,
      stops,
      visited: stops.filter((s) => s.real).length,
      omitted: stops.filter((s) => s.status.key === "omitida").length,
      incidents: this.props.incidents.filter((i) => i.recorrido_id[0] === trip.id),
      metric,
      indicators: tripIndicators(metric),
      finished: ["completado", "con_incidencias"].includes(trip.estado),
      rows: [
        { name: "Inicio", planned: this.time(c.start.planned), real: this.time(c.start.real), diff: signed(c.start.diff, "min"), tone: tone.start },
        { name: "Llegada", planned: this.time(c.end.planned), real: this.time(c.end.real), diff: signed(c.end.diff, "min"), tone: tone.end },
        {
          name: "Duración", planned: min(c.duration.planned), real: min(c.duration.real),
          diff: c.duration.planned === null || c.duration.real === null
            ? "—" : signed(c.duration.real - c.duration.planned, "min"),
          tone: tone.duration,
        },
        { name: "Distancia", planned: km(c.distance.planned), real: km(c.distance.real), diff: signed(c.distance.diff, "km", 2), tone: tone.distance },
      ],
    };
  }

  setFilter(name, value) {
    this.state.filters[name] = value;
    this.afterFilter();
  }
  clearFilters() {
    this.state.filters = { ...DEFAULT_FILTERS };
    this.afterFilter();
  }
  afterFilter() {
    this.state.limit = PAGE;
    try {
      sessionStorage.setItem(STORAGE, JSON.stringify(this.state.filters));
    } catch (e) {}
    // La selección anterior puede quedar fuera del filtro: se muestra el primero de la lista.
    this.props.onSelect(null);
    this.loadChecks({ ...this.props, tripId: null });
  }
  select(id) {
    this.state.measureMessage = "";
    this.props.onSelect(id);
  }

  /** Vuelve a calcular los indicadores, por ejemplo después de validar incidencias. */
  async recalculate() {
    if (this.state.measuring) return;
    Object.assign(this.state, { measuring: true, measureMessage: "" });
    try {
      await this.rpc("/web/dataset/call_kw", {
        model: "fleet.metricas.recorrido", method: "recalcular", args: [this.trip.id], kwargs: {},
      });
      this.state.measureMessage = "Indicadores actualizados.";
    } catch (e) {
      this.state.measureMessage = e?.data?.message || "No se pudieron recalcular los indicadores.";
    }
    await this.props.reload();
    this.state.measuring = false;
  }

  label(pair) {
    return pair ? pair[1] || "—" : "—";
  }
  vehicle(pair) {
    const v = this.props.vehicles.find((x) => x.id === pair?.[0]);
    return v?.license_plate || v?.display_name || this.label(pair);
  }
  day(value) {
    return value ? new Date(value.replace(" ", "T") + "Z")
      .toLocaleDateString("es-EC", { day: "2-digit", month: "short", year: "numeric" }) : "Sin fecha";
  }
  time(date) {
    return date ? date.toLocaleTimeString("es-EC", { hour: "2-digit", minute: "2-digit" }) : "—";
  }
  hour(value) {
    return value ? this.time(new Date(value.replace(" ", "T") + "Z")) : "—";
  }
  delay(value) {
    return signed(value, "min");
  }
  stateName(value) {
    return STATES[value] || value;
  }
  tone(value) {
    return TONES[value] || "am";
  }
  type(value) {
    return TYPES[value] || value;
  }

  openPositions() {
    this.actions.doAction({
      type: "ir.actions.act_window",
      name: `Registros GPS · ${this.trip.name}`,
      res_model: "fleet.posicion.gps",
      views: [[false, "list"], [false, "form"]],
      domain: [["recorrido_id", "=", this.trip.id]],
    });
  }
  openRecord(model, id) {
    this.actions.doAction({
      type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]],
    });
  }
}

TripHistory.props = ["trips", "routes", "vehicles", "stops", "incidents", "metrics", "tripId", "updated", "onSelect", "reload"];

TripHistory.template = xml/* xml */`
<div t-att-class="'th' + (props.tripId ? ' th_chosen' : '')">
  <form class="th_filters card" aria-label="Filtros del historial" t-on-submit.prevent="() => {}">
    <label>Desde<input type="date" t-att-value="state.filters.from" t-att-max="state.filters.to || undefined"
        t-on-change="(ev) => this.setFilter('from', ev.target.value)" /></label>
    <label>Hasta<input type="date" t-att-value="state.filters.to" t-att-min="state.filters.from || undefined"
        t-on-change="(ev) => this.setFilter('to', ev.target.value)" /></label>
    <label>Ruta<select t-on-change="(ev) => this.setFilter('routeId', ev.target.value)">
        <option value="">Todas</option>
        <option t-foreach="props.routes" t-as="r" t-key="r.id" t-att-value="r.id" t-att-selected="state.filters.routeId == r.id" t-esc="r.name" />
      </select></label>
    <label>Vehículo<select t-on-change="(ev) => this.setFilter('vehicleId', ev.target.value)">
        <option value="">Todos</option>
        <option t-foreach="props.vehicles" t-as="v" t-key="v.id" t-att-value="v.id" t-att-selected="state.filters.vehicleId == v.id" t-esc="v.license_plate || v.display_name" />
      </select></label>
    <label>Estado<select t-on-change="(ev) => this.setFilter('state', ev.target.value)">
        <option value="realizados" t-att-selected="state.filters.state === 'realizados'">Todos los realizados</option>
        <option value="" t-att-selected="state.filters.state === ''">Incluir programados</option>
        <option t-foreach="Object.keys(states)" t-as="k" t-key="k" t-att-value="k" t-att-selected="state.filters.state === k" t-esc="states[k]" />
      </select></label>
    <label>Datos<select t-on-change="(ev) => this.setFilter('origin', ev.target.value)">
        <option value="">Reales y simulados</option>
        <option value="real" t-att-selected="state.filters.origin === 'real'">Solo reales</option>
        <option value="simulado" t-att-selected="state.filters.origin === 'simulado'">Solo simulados</option>
      </select></label>
    <button type="button" class="btn s" t-att-disabled="!filtered" t-on-click="clearFilters">Limpiar filtros</button>
  </form>

  <div class="th_layout">
    <section class="th_list card" aria-label="Recorridos">
      <p class="lb" role="status"><t t-esc="list.length" /> recorridos</p>
      <ul>
        <li t-foreach="visible" t-as="t" t-key="t.id">
          <button type="button" t-att-class="'th_item' + (trip and trip.id === t.id ? ' on' : '')"
                  t-att-aria-current="trip and trip.id === t.id ? 'true' : undefined" t-on-click="() => this.select(t.id)">
            <span class="th_line"><b><t t-esc="day(t.fecha_inicio)" /> · <t t-esc="hour(t.fecha_inicio)" /></b>
              <span t-att-class="'pill ' + tone(t.estado)" t-esc="stateName(t.estado)" /></span>
            <span t-esc="label(t.ruta_id)" />
            <span class="th_line lb">
              <span><i class="fa fa-bus" aria-hidden="true" /> <t t-esc="vehicle(t.vehicle_id)" /></span>
              <span t-if="t.simulado" class="th_sim">Simulado</span>
              <span t-if="counts.get(t.id)"><i class="fa fa-exclamation-triangle" aria-hidden="true" /> <t t-esc="counts.get(t.id)" /> <t t-esc="counts.get(t.id) === 1 ? 'incidencia' : 'incidencias'" /></span>
            </span>
          </button>
        </li>
      </ul>
      <p t-if="!list.length">Ningún recorrido coincide con los filtros.</p>
      <button t-if="list.length > state.limit" type="button" class="btn s th_more" t-on-click="() => state.limit += 25">Mostrar más</button>
    </section>

    <section class="th_detail" aria-label="Detalle del recorrido">
      <div t-if="!trip" class="card"><p>Seleccione un recorrido para ver su detalle.</p></div>
      <t t-else="">
        <t t-set="d" t-value="detail" />
        <button type="button" class="btn s th_back" t-on-click="() => this.select(null)"><i class="fa fa-arrow-left" aria-hidden="true" /> Volver a la lista</button>
        <div class="card th_head">
          <div>
            <h2 t-esc="label(trip.ruta_id)" />
            <p class="lb"><t t-esc="day(trip.fecha_inicio)" /> · <t t-esc="hour(trip.fecha_inicio)" /> · Vehículo <t t-esc="vehicle(trip.vehicle_id)" /></p>
          </div>
          <div class="th_tags">
            <span t-att-class="'pill ' + tone(trip.estado)" t-esc="stateName(trip.estado)" />
            <span class="pill am" t-if="trip.simulado">Datos simulados</span>
            <span class="pill gn" t-else="">Datos reales</span>
          </div>
          <div class="th_actions">
            <button type="button" class="btn s" t-on-click="openPositions"><i class="fa fa-list" aria-hidden="true" /> Ver registros GPS</button>
            <button type="button" class="btn s" t-on-click="() => this.openRecord('fleet.recorrido', trip.id)"><i class="fa fa-external-link" aria-hidden="true" /> Abrir ficha</button>
          </div>
        </div>

        <div class="card tw">
          <table class="uta-table th_compare">
            <caption>Programado frente a real</caption>
            <thead><tr><th scope="col">Dato</th><th scope="col">Programado</th><th scope="col">Real</th><th scope="col">Diferencia</th></tr></thead>
            <tbody>
              <tr t-foreach="d.rows" t-as="r" t-key="r.name">
                <th scope="row" t-esc="r.name" /><td t-esc="r.planned" /><td t-esc="r.real" />
                <td><span t-att-class="r.tone ? 'pill ' + r.tone : 'th_dentro'" t-esc="r.diff"
                          t-att-title="r.tone ? 'Fuera de lo aceptable' : undefined" /></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="card">
          <div class="th_switch" role="group" aria-label="Vista del mapa">
            <button type="button" t-att-class="state.view === 'mapa' ? 'btn p' : 'btn s'" t-att-aria-pressed="state.view === 'mapa' ? 'true' : 'false'" t-on-click="() => state.view = 'mapa'">Mapa del recorrido</button>
            <button type="button" t-att-class="state.view === 'repeticion' ? 'btn p' : 'btn s'" t-att-aria-pressed="state.view === 'repeticion' ? 'true' : 'false'" t-on-click="() => state.view = 'repeticion'">Repetición</button>
          </div>
          <!-- La clave recrea el marco y evita entradas extra en el historial del navegador. -->
          <t t-if="state.view === 'mapa'">
            <iframe t-key="'m' + trip.id" class="fleet_map_frame" title="Traza GPS y ruta programada" t-att-src="'/fleet_rutas/mapa/' + trip.id + '?embed=1'" />
          </t>
          <t t-else="">
            <iframe t-key="'r' + trip.id" class="fleet_map_frame fleet_replay_frame" title="Repetición del recorrido" t-att-src="'/fleet_rutas/repeticion/' + trip.id" />
          </t>
        </div>

        <div class="card th_indicators" t-if="d.finished">
          <div class="th_line">
            <h3>Indicadores del recorrido</h3>
            <div class="th_actions">
              <button type="button" class="btn s" t-att-disabled="state.measuring" t-on-click="recalculate"
                      title="Úselo después de validar incidencias"><i class="fa fa-refresh" aria-hidden="true" /> Recalcular</button>
              <button type="button" class="btn s" t-if="d.metric" t-on-click="() => this.openRecord('fleet.metricas.recorrido', d.metric.id)">Ver detalle</button>
            </div>
          </div>
          <p t-if="state.measureMessage" role="status" t-esc="state.measureMessage" />
          <p t-if="!d.indicators.length">Este recorrido todavía no tiene indicadores calculados.</p>
          <dl t-else="">
            <div t-foreach="d.indicators" t-as="i" t-key="i.field"><dt t-esc="i.name" /><dd t-esc="i.value" /></div>
          </dl>
        </div>

        <p t-if="state.error" role="alert" class="card" t-esc="state.error" />
        <div class="card tw">
          <h3>Paradas
            <span class="lb" t-if="d.ready"> · <t t-esc="d.visited" /> de <t t-esc="d.stops.length" /> visitadas<t t-if="d.omitted">, <t t-esc="d.omitted" /> sin visitar</t></span></h3>
          <p t-if="!d.ready and !state.error" role="status">Cargando paradas…</p>
          <p t-elif="d.ready and !d.stops.length">La ruta no tiene paradas registradas.</p>
          <table t-elif="d.ready" class="uta-table">
            <thead><tr><th scope="col">#</th><th scope="col">Parada</th><th scope="col">Prevista</th><th scope="col">Real</th><th scope="col">Diferencia</th><th scope="col">Estado</th></tr></thead>
            <tbody>
              <tr t-foreach="d.stops" t-as="p" t-key="p.id">
                <td t-esc="p_index + 1" /><td t-esc="p.name" /><td t-esc="time(p.planned)" />
                <td><t t-esc="time(p.real)" /><div class="lb" t-if="p.estimated" title="Deducida entre dos posiciones GPS">Estimada</div></td>
                <td><t t-esc="delay(p.delay)" /><div class="lb">Tolerancia <t t-esc="p.tolerance" /> min</div></td>
                <td><span t-att-class="'pill ' + p.status.tone" t-esc="p.status.label" /></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="card">
          <h3>Incidencias <span class="lb"> · <t t-esc="d.incidents.length" /></span></h3>
          <p t-if="!d.incidents.length">Sin incidencias registradas.</p>
          <ul class="th_incidents">
            <li t-foreach="d.incidents" t-as="i" t-key="i.id">
              <button type="button" t-on-click="() => this.openRecord('fleet.incidencia', i.id)">
                <span class="th_line"><b t-esc="type(i.tipo)" />
                  <span t-att-class="'pill ' + (i.resuelta ? 'gn' : 'am')" t-esc="i.resuelta ? 'Resuelta' : 'Pendiente'" /></span>
                <span t-esc="i.descripcion" />
                <span t-if="i.justificacion"><b>Justificación del conductor:</b> <t t-esc="i.justificacion" /></span>
                <span class="lb"><t t-esc="day(i.timestamp)" /> · <t t-esc="hour(i.timestamp)" /></span>
              </button>
            </li>
          </ul>
        </div>
      </t>
    </section>
  </div>
</div>`;
