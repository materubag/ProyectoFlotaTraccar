/** @odoo-module **/
/** Horario: varias salidas de una ruta en los días elegidos, revisadas antes de crearse. */
import { Component, useState, xml } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { WEEKDAYS, nextDeparture, timetableProblems, timetableSummary, toLocalInput, worthShowing } from "@fleet_rutas/js/assignment_logic";

const isoDay = (date) => toLocalInput(date).slice(0, 10);
const LIMIT = 40;

export class TripTimetable extends Component {
  setup() {
    this.rpc = useService("rpc");
    this.weekdays = WEEKDAYS;
    const today = new Date();
    this.key = 1;
    this.state = useState({
      routeId: this.props.routeId || "", from: isoDay(today),
      to: isoDay(new Date(today.getTime() + 27 * 86400000)),
      days: [0, 1, 2, 3, 4], excluded: [], holiday: "",
      rows: [{ key: 1, time: "07:00", vehicleId: "", driverId: "" }],
      plan: null, busy: false, message: "", failed: false,
    });
  }

  get activeRoutes() {
    return this.props.routes.filter((r) => r.estado === "activa");
  }
  get problems() {
    return timetableProblems(this.state);
  }
  get warnings() {
    return worthShowing(this.problems);
  }
  get summary() {
    return timetableSummary(this.state);
  }
  get busyRows() {
    return this.state.plan ? this.state.plan.omitidos.filter((o) => o.ocupado) : [];
  }
  get otherRows() {
    return this.state.plan ? this.state.plan.omitidos.filter((o) => !o.ocupado) : [];
  }
  /** Cualquier cambio invalida la revisión: se crea exactamente lo que se mostró. */
  changed() {
    Object.assign(this.state, { plan: null, message: "", failed: false });
  }
  set(name, value) {
    this.state[name] = value;
    this.changed();
  }
  setRow(row, name, value) {
    row[name] = value;
    this.changed();
  }
  toggleDay(day) {
    const days = this.state.days;
    this.set("days", days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort((a, b) => a - b));
  }
  addRow() {
    const last = this.state.rows[this.state.rows.length - 1];
    this.state.rows.push({ ...last, key: ++this.key, time: nextDeparture(last.time) });
    this.changed();
  }
  removeRow(row) {
    this.set("rows", this.state.rows.filter((r) => r.key !== row.key));
  }
  addHoliday() {
    const day = this.state.holiday;
    if (day && !this.state.excluded.includes(day)) this.set("excluded", [...this.state.excluded, day].sort((a, b) => a.localeCompare(b)));
    this.state.holiday = "";
  }
  removeHoliday(day) {
    this.set("excluded", this.state.excluded.filter((d) => d !== day));
  }

  payload() {
    const s = this.state;
    return {
      ruta_id: Number(s.routeId), desde: s.from, hasta: s.to, dias: [...s.days], excluir: [...s.excluded],
      salidas: s.rows.map((r) => ({
        hora: r.time, vehicle_id: Number(r.vehicleId), conductor_id: Number(r.driverId) || false,
      })),
    };
  }
  async run(simulate, onlyFree = false) {
    if (this.state.busy || this.problems.length) return;
    Object.assign(this.state, { busy: true, message: "", failed: false });
    try {
      const plan = await this.rpc("/web/dataset/call_kw", {
        model: "fleet.recorrido", method: "programar_horario", args: [{ ...this.payload(), solo_libres: onlyFree }, simulate], kwargs: {},
      });
      this.state.plan = plan;
      if (!simulate) {
        await this.props.reload();
        const n = plan.crear;
        this.state.message = n === 1 ? "Se creó 1 recorrido." : `Se crearon ${n} recorridos.`;
        this.state.plan = null;
      }
    } catch (e) {
      this.state.failed = true;
      this.state.message = e?.data?.message || "No se pudo completar la operación.";
    } finally {
      this.state.busy = false;
    }
  }

  vehicleName(v) {
    return v.license_plate || v.display_name;
  }
  day(value) {
    return new Date(value + "T12:00:00").toLocaleDateString("es-EC", { weekday: "short", day: "2-digit", month: "short" });
  }
  first(list) {
    return list.slice(0, LIMIT);
  }
}

TripTimetable.props = ["routes", "vehicles", "drivers", "routeId", "reload", "setRepeat"];

TripTimetable.template = xml/* xml */`
<form class="card fleet_route_summary tt" t-on-submit.prevent="() => this.run(!state.plan)">
  <div class="fleet_route_summary_header">
    <h3>Nuevo recorrido</h3>
    <div class="tt_mode" role="group" aria-label="Tipo de programación">
      <button type="button" class="btn s" aria-pressed="false" t-on-click="() => props.setRepeat(false)">Una salida</button>
      <button type="button" class="btn s" aria-pressed="true">Horario</button>
    </div>
    <div class="fleet_route_summary_actions">
      <button type="submit" class="btn p" t-att-disabled="state.busy or problems.length > 0 or (state.plan and (!state.plan.crear or busyRows.length > 0))">
        <i t-att-class="'fa ' + (state.plan ? 'fa-check' : 'fa-search')" aria-hidden="true" />
        <t t-if="!state.plan"> Revisar horario</t>
        <t t-else=""> Crear <t t-esc="state.plan.crear" /> recorridos</t>
      </button>
      <button type="button" class="btn s tt_free" t-if="state.plan and busyRows.length and state.plan.crear" t-att-disabled="state.busy" t-on-click="() => this.run(false, true)">
        Crear solo los <t t-esc="state.plan.crear" /> libres
      </button>
    </div>
  </div>
  <fieldset class="as_fields" t-att-disabled="state.busy">
    <label><span>Ruta <span class="req" aria-hidden="true">*</span></span><select name="ruta" t-on-change="(ev) => this.set('routeId', ev.target.value)">
      <option value="">Elegir ruta…</option>
      <option t-foreach="activeRoutes" t-as="r" t-key="r.id" t-att-value="r.id" t-att-selected="state.routeId == r.id" t-esc="r.name" />
    </select></label>
    <label><span>Desde <span class="req" aria-hidden="true">*</span></span><input name="desde" type="date" t-att-value="state.from" t-on-change="(ev) => this.set('from', ev.target.value)" /></label>
    <label><span>Hasta <span class="req" aria-hidden="true">*</span></span><input name="hasta" type="date" t-att-value="state.to" t-on-change="(ev) => this.set('to', ev.target.value)" /></label>
  </fieldset>

  <h4>Días de servicio <span class="req" aria-hidden="true">*</span></h4>
  <div class="tt_days" role="group" aria-label="Días de servicio">
    <button t-foreach="weekdays" t-as="d" t-key="d_index" type="button" class="btn s"
            t-att-aria-pressed="state.days.includes(d_index) ? 'true' : 'false'" t-on-click="() => this.toggleDay(d_index)" t-esc="d" />
  </div>

  <h4>Salidas de cada día</h4>
  <p class="lb tt_note">La ruta, las fechas y los días de arriba valen para todas las salidas. Cada una tiene su hora, vehículo y conductor.</p>
  <div class="tt_row" t-foreach="state.rows" t-as="row" t-key="row.key">
    <label><span>Hora <span class="req" aria-hidden="true">*</span></span><input type="time" t-att-value="row.time" t-on-change="(ev) => this.setRow(row, 'time', ev.target.value)" /></label>
    <label><span>Vehículo <span class="req" aria-hidden="true">*</span></span><select t-on-change="(ev) => this.setRow(row, 'vehicleId', ev.target.value)">
      <option value="">Elegir vehículo…</option>
      <option t-foreach="props.vehicles" t-as="v" t-key="v.id" t-att-value="v.id" t-att-selected="row.vehicleId == v.id" t-esc="vehicleName(v)" />
    </select></label>
    <label><span>Conductor <span class="req" aria-hidden="true">*</span></span><select name="conductor" t-on-change="(ev) => this.setRow(row, 'driverId', ev.target.value)">
      <option value="">Elegir conductor…</option>
      <option t-foreach="props.drivers" t-as="u" t-key="u.id" t-att-value="u.id" t-att-selected="row.driverId == u.id" t-esc="u.name" />
    </select></label>
    <button type="button" class="btn s tt_remove" title="Quitar salida" aria-label="Quitar salida"
            t-att-disabled="state.rows.length === 1" t-on-click="() => this.removeRow(row)"><i class="fa fa-trash" aria-hidden="true" /></button>
  </div>
  <button type="button" class="btn s tt_add" t-on-click="addRow"><i class="fa fa-plus" aria-hidden="true" /> Añadir salida</button>

  <h4>Fechas sin servicio <span class="lb">(feriados, opcional)</span></h4>
  <div class="tt_holidays">
    <input type="date" aria-label="Fecha sin servicio" t-att-value="state.holiday" t-on-change="(ev) => state.holiday = ev.target.value" />
    <button type="button" class="btn s" t-on-click="addHoliday">Excluir</button>
    <button t-foreach="state.excluded" t-as="x" t-key="x" type="button" class="pill tt_chip" title="Volver a incluir" t-on-click="() => this.removeHoliday(x)">
      <t t-esc="day(x)" /> <i class="fa fa-times" aria-hidden="true" />
    </button>
  </div>

  <p class="tt_summary" role="status" t-if="!state.plan and summary">
    <b t-esc="summary.text" />
    <span class="lb" t-if="summary.trips">Al revisar se descartan las horas pasadas o con cruces.</span>
  </p>
  <div class="as_problems" role="status" t-if="warnings.length">
    <i class="fa fa-info-circle" aria-hidden="true" />
    <div>
        <ul>
        <li t-foreach="warnings" t-as="p" t-key="p" t-esc="p" />
      </ul>
    </div>
  </div>
  <p t-if="state.message" t-att-class="state.failed ? 'as_message error' : 'as_message'" t-att-role="state.failed ? 'alert' : 'status'" t-esc="state.message" />

  <div class="tt_plan" t-if="state.plan" role="status">
    <p><b><t t-esc="state.plan.crear" /> recorridos por crear</b>
      <t t-if="state.plan.omitidos.length"> · <t t-esc="state.plan.omitidos.length" /> no se crearán</t></p>
    <div class="as_conflict" role="alert" t-if="busyRows.length">
      <b><i class="fa fa-exclamation-circle" aria-hidden="true" /> <t t-esc="busyRows.length" /> salidas chocan con horarios ocupados</b>
      <p>Cambie la hora, el vehículo o el conductor, excluya la fecha, o cree solo las salidas libres.</p>
      <div class="tw">
        <table class="uta-table">
          <thead><tr><th scope="col">Salida pedida</th><th scope="col">Choca con</th></tr></thead>
          <tbody><tr t-foreach="first(busyRows)" t-as="o" t-key="o_index">
            <td><b><t t-esc="day(o.fecha)" />, <t t-esc="o.hora" /></b></td><td t-esc="o.motivo" />
          </tr></tbody>
        </table>
      </div>
    </div>
    <div class="tw" t-if="otherRows.length">
      <table class="uta-table">
        <thead><tr><th scope="col">No se creará</th><th scope="col">Hora</th><th scope="col">Motivo</th></tr></thead>
        <tbody><tr t-foreach="first(otherRows)" t-as="o" t-key="o_index">
          <td t-esc="day(o.fecha)" /><td t-esc="o.hora" /><td t-esc="o.motivo" />
        </tr></tbody>
      </table>
    </div>
    <div class="tw" t-if="state.plan.crear">
      <table class="uta-table">
        <thead><tr><th scope="col">Fecha</th><th scope="col">Hora</th><th scope="col">Vehículo</th><th scope="col">Conductor</th></tr></thead>
        <tbody><tr t-foreach="first(state.plan.recorridos)" t-as="r" t-key="r_index">
          <td t-esc="day(r.fecha)" /><td t-esc="r.hora" /><td t-esc="r.vehiculo" /><td t-esc="r.conductor || 'Sin conductor'" />
        </tr></tbody>
      </table>
      <p class="lb" t-if="state.plan.crear > first(state.plan.recorridos).length">Se muestran los primeros <t t-esc="first(state.plan.recorridos).length" />.</p>
    </div>
  </div>
</form>`;
