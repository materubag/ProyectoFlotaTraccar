/** @odoo-module **/
/** Asignaciones: lista de recorridos pendientes y formulario con sus puntos de control. */
import { Component, onWillStart, useState, xml } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import {
  duration, groupTrips, nextSlot, problems, routeStops, schedule, toDate, toLocalInput, toOdoo,
} from "@fleet_rutas/js/assignment_logic";

const empty = (routeId) => ({
  id: null, routeId: routeId || "", vehicleId: "", driverId: "", start: toLocalInput(nextSlot(Date.now())),
});

export class TripAssignments extends Component {
  setup() {
    this.rpc = useService("rpc");
    this.actions = useService("action");
    this.state = useState({
      form: empty(this.props.routeId), routeFilter: "", vehicleFilter: "", drivers: [],
      busy: false, message: "", failed: false, confirmCancel: false, editing: !!this.props.routeId,
    });
    onWillStart(async () => {
      try {
        this.state.drivers = await this.call("res.users", "search_read", [], {
          domain: [["share", "=", false]], fields: ["name"], order: "name",
        });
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
        describe: (t) => `${this.label(t.ruta_id)}, ${this.moment(toDate(t.fecha_inicio))}`,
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
    Object.assign(this.state, { form, message: "", failed: false, confirmCancel: false, editing: true });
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
    }, "Asignación guardada.");
  }
  start() {
    const id = this.state.form.id;
    return this.run(() => this.call("fleet.recorrido", "action_iniciar", [[id]]), "Recorrido iniciado.");
  }
  cancelTrip() {
    const id = this.state.form.id;
    return this.run(() => this.call("fleet.recorrido", "action_cancelar", [[id]]), "Asignación anulada.");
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

TripAssignments.props = ["trips", "routes", "vehicles", "stops", "routeId", "reload"];

TripAssignments.template = xml/* xml */`
<div t-att-class="'th as' + (state.editing ? ' th_chosen' : '')">
  <div class="th_layout">
    <section class="th_list card" aria-label="Recorridos pendientes">
      <button type="button" class="btn p as_new" t-on-click="create"><i class="fa fa-plus" aria-hidden="true" /> Nueva asignación</button>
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
      <t t-foreach="groups" t-as="g" t-key="g.key">
        <h3>
          <t t-esc="g.name" /> <span class="lb">(<t t-esc="g.trips.length" />)</span></h3>
        <ul>
          <li t-foreach="g.trips" t-as="t" t-key="t.id">
            <button type="button" t-att-class="'th_item' + (state.form.id === t.id ? ' on' : '')"
                    t-att-aria-current="state.form.id === t.id ? 'true' : undefined" t-on-click="() => this.select(t)">
              <span class="th_line"><b t-esc="when(t.fecha_inicio)" />
                <span t-att-class="'pill ' + (g.key === 'expired' ? 'rd' : 'am')" t-esc="g.key === 'active' ? 'En curso' : g.key === 'next' ? 'Programada' : 'Vencida'" /></span>
              <span t-esc="label(t.ruta_id)" />
              <span class="th_line lb"><span><i class="fa fa-bus" aria-hidden="true" /> <t t-esc="plate(t.vehicle_id)" /></span>
                <span class="th_sim" t-if="t.simulado">Simulado</span></span>
            </button>
          </li>
        </ul>
        <p class="lb" t-if="!g.trips.length">Ninguna.</p>
      </t>
    </section>

    <section class="th_detail" aria-label="Formulario de asignación">
      <t t-set="d" t-value="view" />
      <button type="button" class="btn s th_back" t-on-click="back"><i class="fa fa-arrow-left" aria-hidden="true" /> Volver a la lista</button>
      <form class="card" t-on-submit.prevent="save">
        <h2 t-esc="readonly ? 'Recorrido en curso' : state.form.id ? 'Modificar asignación' : 'Nueva asignación'" />
        <p class="lb" t-if="readonly">Un recorrido iniciado no se puede modificar.</p>
        <fieldset class="as_fields" t-att-disabled="readonly or state.busy">
          <label>Ruta *<select name="ruta" t-on-change="(ev) => this.set('routeId', ev.target.value)">
            <option value="">Elegir ruta…</option>
            <option t-foreach="activeRoutes" t-as="r" t-key="r.id" t-att-value="r.id" t-att-selected="state.form.routeId == r.id" t-esc="r.name" />
          </select></label>
          <label>Vehículo *<select name="vehiculo" t-on-change="(ev) => this.set('vehicleId', ev.target.value)">
            <option value="">Elegir vehículo…</option>
            <option t-foreach="vehicles" t-as="v" t-key="v.id" t-att-value="v.id" t-att-selected="state.form.vehicleId == v.id" t-esc="vehicleName(v)" />
          </select></label>
          <label>Salida *<input name="salida" type="datetime-local" t-att-value="state.form.start" t-on-change="(ev) => this.set('start', ev.target.value)" /></label>
          <label>Conductor<select name="conductor" t-on-change="(ev) => this.set('driverId', ev.target.value)">
            <option value="">Sin conductor</option>
            <option t-foreach="state.drivers" t-as="u" t-key="u.id" t-att-value="u.id" t-att-selected="state.form.driverId == u.id" t-esc="u.name" />
          </select></label>
        </fieldset>
        <p class="lb" t-if="d.end">Llegada estimada <b t-esc="moment(d.end)" /> · <t t-esc="d.minutes" /> min · <t t-esc="(d.route.distancia_estimada_km || 0).toFixed(2)" /> km</p>
        <ul class="as_problems" role="status" t-if="d.problems.length">
          <li t-foreach="d.problems" t-as="p" t-key="p" t-esc="p" />
        </ul>
        <p t-if="state.message" t-att-class="state.failed ? 'as_message error' : 'as_message'" t-att-role="state.failed ? 'alert' : 'status'" t-esc="state.message" />
        <div class="th_actions">
          <button type="submit" class="btn p" t-if="!readonly" t-att-disabled="state.busy or d.problems.length > 0">Guardar asignación</button>
          <t t-if="trip and !readonly">
            <button type="button" class="btn s" t-att-disabled="state.busy" t-on-click="start">Iniciar ahora</button>
            <button type="button" class="btn s" t-if="!state.confirmCancel" t-att-disabled="state.busy" t-on-click="() => state.confirmCancel = true">Anular</button>
            <t t-else="">
              <button type="button" class="btn s as_danger" t-on-click="cancelTrip">Confirmar anulación</button>
              <button type="button" class="btn s" t-on-click="() => state.confirmCancel = false">Conservar</button>
            </t>
          </t>
          <button type="button" class="btn s" t-if="trip" t-on-click="openForm">Abrir ficha</button>
        </div>
      </form>

      <div class="card tw">
        <h3>Puntos de control</h3>
        <p t-if="!d.route">Elija una ruta para ver sus puntos de control y horas previstas.</p>
        <p t-elif="!d.points.length">La ruta no tiene paradas.</p>
        <table t-else="" class="uta-table th_compare">
          <thead><tr><th scope="col">#</th><th scope="col">Punto</th><th scope="col">Hora prevista</th><th scope="col">Tolerancia</th></tr></thead>
          <tbody>
            <tr t-foreach="d.points" t-as="p" t-key="p.id">
              <td t-esc="p.number" /><td t-esc="p.name" /><td t-esc="time(p.time)" /><td><t t-esc="p.tolerance" /> min</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</div>`;
