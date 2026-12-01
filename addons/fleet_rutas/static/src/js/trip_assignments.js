/** @odoo-module **/
/** Programar recorridos: lista de recorridos pendientes y formulario con sus puntos de control. */
import { Component, onWillStart, useState, xml } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import {
  duration, groupTrips, nextSlot, problems, routeStops, worthShowing, schedule, toDate, toLocalInput, toOdoo,
} from "@fleet_rutas/js/assignment_logic";
import { TripTimetable } from "@fleet_rutas/js/trip_timetable";

const empty = (routeId) => ({
  id: null, routeId: routeId || "", vehicleId: "", driverId: "", start: toLocalInput(nextSlot(Date.now())),
});

export class TripAssignments extends Component {
  setup() {
    this.rpc = useService("rpc");
    this.actions = useService("action");
    this.state = useState({
      form: empty(this.props.routeId), routeFilter: "", vehicleFilter: "", drivers: [],
      busy: false, message: "", failed: false, confirmCancel: false, editing: !!this.props.routeId, closed: {},
      repeat: false, confirmSeries: false, all: {},
    });
    onWillStart(async () => {
      try {
        this.state.drivers = await this.call("fleet.recorrido", "conductores_disponibles");
      } catch (e) {
        this.state.drivers = [];
      }
    });
  }

  call(model, method, args = [], kwargs = {}) {
    return this.rpc("/web/dataset/call_kw", { model, method, args, kwargs });
  }

  get activeRoutes() {
    return this.props.routes.filter((r) => r.estado === "activa");
  }
  get vehicles() {
    return this.props.vehicles.filter((v) => v.traccar_tracking_enabled);
  }
  get groups() {
    return groupTrips(this.props.trips, Date.now(), {
      routeId: this.state.routeFilter, vehicleId: this.state.vehicleFilter,
    });
  }
  /** El recorrido abierto, si sigue existiendo. */
  get trip() {
    return this.props.trips.find((t) => t.id === this.state.form.id);
  }
  get readonly() {
    return !!this.trip && this.trip.estado !== "programado";
  }

  get view() {
    const f = this.state.form;
    const route = this.props.routes.find((r) => r.id === Number(f.routeId));
    // Un recorrido iniciado conserva sus paradas aunque la ruta cambie después.
    const stops = route ? routeStops(this.props.stops, route.id) : [];
    const start = f.start ? new Date(f.start) : null;
    const valid = start && !Number.isNaN(start.getTime());
    const minutes = route ? duration(route, stops) : 0;
    return {
      route,
      minutes,
      end: valid && route ? new Date(start.getTime() + minutes * 60000) : null,
      points: schedule(stops, valid ? start : null),
      problems: this.readonly ? [] : problems({
        route, stops, start, vehicleId: Number(f.vehicleId), driverId: Number(f.driverId),
        originalStart: this.trip?.fecha_inicio, trips: this.props.trips, exclude: f.id, now: Date.now(),
        describe: (t) => `${this.moment(toDate(t.fecha_inicio))} a ${this.time(toDate(t.fecha_fin_estimada))}, ` +
          `ruta ${this.label(t.ruta_id)} (bus ${this.plate(t.vehicle_id)}${t.conductor_id ? ", conductor " + t.conductor_id[1] : ""})`,
      }),
    };
  }

  set(name, value) {
    this.state.form[name] = value;
    this.state.message = "";
  }
  create() {
    this.open(empty(this.state.routeFilter));
  }
  open(form) {
    Object.assign(this.state, {
      form, message: "", failed: false, confirmCancel: false, confirmSeries: false, editing: true,
      repeat: this.state.repeat && !form.id,
    });
  }
  select(trip) {
    this.open({
      id: trip.id, routeId: trip.ruta_id[0], vehicleId: trip.vehicle_id[0],
      driverId: trip.conductor_id ? trip.conductor_id[0] : "", start: toLocalInput(toDate(trip.fecha_inicio)),
    });
  }
  back() {
    this.state.editing = false;
  }
  /** Muestra u oculta una categoría de la lista. */
  toggle(key) {
    this.state.closed[key] = !this.state.closed[key];
  }

  async run(work, done) {
    if (this.state.busy) return;
    Object.assign(this.state, { busy: true, message: "", failed: false, confirmCancel: false });
    try {
      await work();
      await this.props.reload();
      this.state.message = done;
    } catch (e) {
      this.state.failed = true;
      this.state.message = e?.data?.message || "No se pudo completar la operación.";
    } finally {
      this.state.busy = false;
    }
  }
  save() {
    const f = this.state.form;
    if (this.view.problems.length) return;
    return this.run(async () => {
      const id = await this.call("fleet.recorrido", "guardar_asignacion", [{
        ruta_id: Number(f.routeId), vehicle_id: Number(f.vehicleId), conductor_id: Number(f.driverId) || false,
        fecha_inicio: toOdoo(f.start),
      }, f.id || false]);
      f.id = id;
    }, "Recorrido guardado.");
  }
  start() {
    const id = this.state.form.id;
    return this.run(() => this.call("fleet.recorrido", "action_iniciar", [[id]]), "Recorrido iniciado.");
  }
  cancelTrip() {
    const id = this.state.form.id;
    return this.run(() => this.call("fleet.recorrido", "action_cancelar", [[id]]), "Recorrido anulado.");
  }
  cancelSeries() {
    const id = this.state.form.id;
    this.state.confirmSeries = false;
    return this.run(() => this.call("fleet.recorrido", "anular_serie", [id]), "Se anularon este recorrido y los siguientes de su horario.");
  }
  /** Un horario largo no llena la lista: se muestra por tandas. */
  shown(group) {
    return this.state.all[group.key] ? group.trips : group.trips.slice(0, 30);
  }
  conflicts(list) {
    return list.filter((p) => p.includes("ya está asignado"));
  }
  others(list) {
    return worthShowing(list.filter((p) => !p.includes("ya está asignado")));
  }
  setRepeat(value) {
    this.state.repeat = value;
    this.state.message = "";
  }
  openForm() {
    this.actions.doAction({
      type: "ir.actions.act_window", res_model: "fleet.recorrido", res_id: this.state.form.id, views: [[false, "form"]],
    });
  }

  label(pair) {
    return pair ? pair[1] || "—" : "—";
  }
  vehicleName(v) {
    return v.license_plate || v.display_name;
  }
  plate(pair) {
    const v = this.props.vehicles.find((x) => x.id === pair?.[0]);
    return v ? this.vehicleName(v) : this.label(pair);
  }
  moment(date) {
    return date ? date.toLocaleString("es-EC", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
  }
  when(value) {
    return this.moment(toDate(value));
  }
  time(date) {
    return date ? date.toLocaleTimeString("es-EC", { hour: "2-digit", minute: "2-digit" }) : "—";
  }
}

TripAssignments.components = { TripTimetable };
TripAssignments.props = ["trips", "routes", "vehicles", "stops", "routeId", "reload"];

TripAssignments.template = xml/* xml */`
<div t-att-class="'th as' + (state.editing ? ' th_chosen' : '')">
  <div class="fleet_routes_layout">
    <aside class="card fleet_routes_list th_list" aria-label="Recorridos">
      <h3>Recorridos</h3>
      <div class="fleet_route_actions">
        <button type="button" class="btn p uta-btn-primary fleet_route_new as_new" t-on-click="create">
          <i class="fa fa-plus" aria-hidden="true" /> Nuevo
        </button>
      </div>
      <div class="as_filters">
        <label>Ruta<select t-on-change="(ev) => state.routeFilter = ev.target.value">
          <option value="">Todas</option>
          <option t-foreach="props.routes" t-as="r" t-key="r.id" t-att-value="r.id" t-att-selected="state.routeFilter == r.id" t-esc="r.name" />
        </select></label>
        <label>Vehículo<select t-on-change="(ev) => state.vehicleFilter = ev.target.value">
          <option value="">Todos</option>
          <option t-foreach="vehicles" t-as="v" t-key="v.id" t-att-value="v.id" t-att-selected="state.vehicleFilter == v.id" t-esc="vehicleName(v)" />
        </select></label>
      </div>
      <div class="as_groups">
        <t t-foreach="groups" t-as="g" t-key="g.key">
          <h4>
            <button type="button" class="as_group" t-att-aria-expanded="state.closed[g.key] ? 'false' : 'true'" t-on-click="() => this.toggle(g.key)">
              <i t-att-class="'fa ' + (state.closed[g.key] ? 'fa-angle-right' : 'fa-angle-down')" aria-hidden="true" />
              <span><t t-esc="g.name" /> <span class="lb">(<t t-esc="g.trips.length" />)</span></span>
            </button>
          </h4>
          <t t-if="!state.closed[g.key]">
            <button t-foreach="shown(g)" t-as="t" t-key="t.id" type="button"
                    t-att-class="'fleet_route_item' + (state.form.id === t.id ? ' selected' : '')"
                    t-att-aria-current="state.form.id === t.id ? 'true' : undefined" t-on-click="() => this.select(t)">
              <b t-esc="when(t.fecha_inicio)" />
              <span t-esc="label(t.ruta_id)" />
              <span><i class="fa fa-bus" aria-hidden="true" /> <t t-esc="plate(t.vehicle_id)" /></span>
              <span class="fleet_route_tags">
                <span t-att-class="'pill ' + (g.key === 'expired' ? 'rd' : 'am')" t-esc="g.key === 'active' ? 'En curso' : g.key === 'next' ? 'Programado' : 'Vencido'" />
                <span class="pill" t-if="t.serie">Horario</span>
                <span class="pill" t-if="t.simulado">Simulado</span>
              </span>
            </button>
            <p class="lb" t-if="!g.trips.length">Ninguno.</p>
            <button type="button" class="btn s" t-if="shown(g).length &lt; g.trips.length" t-on-click="() => state.all[g.key] = true">
              Ver los <t t-esc="g.trips.length" />
            </button>
          </t>
        </t>
      </div>
    </aside>

    <section class="fleet_routes_detail th_detail" aria-label="Formulario del recorrido">
      <t t-set="d" t-value="view" />
      <button type="button" class="btn s th_back" t-on-click="back"><i class="fa fa-arrow-left" aria-hidden="true" /> Volver a la lista</button>
      <TripTimetable t-if="state.repeat and !state.form.id" routes="props.routes" vehicles="vehicles"
                     drivers="state.drivers" routeId="state.form.routeId" reload="props.reload" setRepeat.bind="setRepeat" />
      <form class="card fleet_route_summary" t-else="" t-on-submit.prevent="save">
        <div class="fleet_route_summary_header">
          <h3 t-esc="readonly ? 'Recorrido en curso' : state.form.id ? 'Modificar recorrido' : 'Nuevo recorrido'" />
          <div class="tt_mode" role="group" aria-label="Tipo de programación" t-if="!state.form.id">
            <button type="button" class="btn s" aria-pressed="true">Una salida</button>
            <button type="button" class="btn s" aria-pressed="false" t-on-click="() => this.setRepeat(true)">Horario</button>
          </div>
          <div class="fleet_route_summary_actions">
            <button type="submit" class="btn p" t-if="!readonly" t-att-disabled="state.busy or d.problems.length > 0">
              <i class="fa fa-check" aria-hidden="true" /> Guardar recorrido
            </button>
            <t t-if="trip and !readonly">
              <button type="button" class="btn s" t-att-disabled="state.busy" t-on-click="start"><i class="fa fa-play" aria-hidden="true" /> Iniciar ahora</button>
              <button type="button" class="btn s" t-if="!state.confirmCancel" t-att-disabled="state.busy" t-on-click="() => state.confirmCancel = true"><i class="fa fa-ban" aria-hidden="true" /> Anular</button>
              <t t-else="">
                <button type="button" class="btn s as_danger" t-on-click="cancelTrip">Confirmar anulación</button>
                <button type="button" class="btn s" t-on-click="() => state.confirmCancel = false">Conservar</button>
              </t>
            </t>
            <t t-if="trip and trip.serie and !readonly">
              <button type="button" class="btn s" t-if="!state.confirmSeries" t-att-disabled="state.busy" t-on-click="() => state.confirmSeries = true"><i class="fa fa-calendar-times-o" aria-hidden="true" /> Anular esta y las siguientes</button>
              <t t-else="">
                <button type="button" class="btn s as_danger" t-on-click="cancelSeries">Confirmar: anular las siguientes</button>
                <button type="button" class="btn s" t-on-click="() => state.confirmSeries = false">Conservar</button>
              </t>
            </t>
            <button type="button" class="btn s" t-if="trip" t-on-click="openForm"><i class="fa fa-external-link" aria-hidden="true" /> Abrir ficha</button>
          </div>
        </div>
        <p class="lb" t-if="readonly">Un recorrido iniciado no se puede modificar.</p>
        <fieldset class="as_fields" t-att-disabled="readonly or state.busy">
          <label><span>Ruta <span class="req" aria-hidden="true">*</span></span><select name="ruta" t-on-change="(ev) => this.set('routeId', ev.target.value)">
            <option value="">Elegir ruta…</option>
            <option t-foreach="activeRoutes" t-as="r" t-key="r.id" t-att-value="r.id" t-att-selected="state.form.routeId == r.id" t-esc="r.name" />
          </select></label>
          <label><span>Vehículo <span class="req" aria-hidden="true">*</span></span><select name="vehiculo" t-on-change="(ev) => this.set('vehicleId', ev.target.value)">
            <option value="">Elegir vehículo…</option>
            <option t-foreach="vehicles" t-as="v" t-key="v.id" t-att-value="v.id" t-att-selected="state.form.vehicleId == v.id" t-esc="vehicleName(v)" />
          </select></label>
          <label><span>Salida <span class="req" aria-hidden="true">*</span></span><input name="salida" type="datetime-local" t-att-value="state.form.start" t-on-change="(ev) => this.set('start', ev.target.value)" /></label>
          <label><span>Conductor <span class="req" aria-hidden="true">*</span></span><select name="conductor" t-on-change="(ev) => this.set('driverId', ev.target.value)">
            <option value="">Elegir conductor…</option>
            <option t-foreach="state.drivers" t-as="u" t-key="u.id" t-att-value="u.id" t-att-selected="state.form.driverId == u.id" t-esc="u.name" />
          </select></label>
        </fieldset>
        <div class="as_conflict" role="alert" t-if="conflicts(d.problems).length">
          <b><i class="fa fa-exclamation-circle" aria-hidden="true" /> Horario ocupado: no se puede guardar</b>
          <ul><li t-foreach="conflicts(d.problems)" t-as="p" t-key="p" t-esc="p" /></ul>
        </div>
        <div class="as_problems" role="status" t-if="others(d.problems).length">
          <i class="fa fa-info-circle" aria-hidden="true" />
          <div>
            <ul>
              <li t-foreach="others(d.problems)" t-as="p" t-key="p" t-esc="p" />
            </ul>
          </div>
        </div>
        <p t-if="state.message" t-att-class="state.failed ? 'as_message error' : 'as_message'" t-att-role="state.failed ? 'alert' : 'status'" t-esc="state.message" />
        <div class="g g4" t-if="d.end">
          <div><span class="lb">Llegada estimada</span><b t-esc="moment(d.end)" /></div>
          <div><span class="lb">Duración</span><b><t t-esc="d.minutes" /> min</b></div>
          <div><span class="lb">Distancia estimada</span><b><t t-esc="(d.route.distancia_estimada_km || 0).toFixed(1)" /> km</b></div>
          <div><span class="lb">Puntos de control</span><b t-esc="d.points.length" /></div>
        </div>
      </form>

      <div class="card" t-if="!state.repeat or state.form.id">
        <h3>Puntos de control</h3>
        <p t-if="!d.route">Elija una ruta para ver sus puntos de control y horas previstas.</p>
        <p t-elif="!d.points.length">La ruta no tiene paradas.</p>
        <div t-else="" class="tw">
          <table class="uta-table th_compare">
            <thead><tr><th scope="col">N.º</th><th scope="col">Nombre</th><th scope="col">Hora prevista</th><th scope="col">Tolerancia</th></tr></thead>
            <tbody>
              <tr t-foreach="d.points" t-as="p" t-key="p.id">
                <td t-esc="p.number" /><td t-esc="p.name" /><td t-esc="time(p.time)" /><td><t t-esc="p.tolerance" /> min</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </div>
</div>`;
