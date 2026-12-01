/** @odoo-module **/
/** Cuentas de la aplicación: estudiantes y conductores en una sola pantalla. */
import { Component, onWillStart, useState, xml } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

const ROLES = { rider: "Estudiante", driver: "Conductor" };
const plain = (text) => String(text || "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

export class AppAccounts extends Component {
  setup() {
    this.rpc = useService("rpc");
    this.actions = useService("action");
    this.roles = ROLES;
    this.state = useState({
      accounts: [], loading: true, search: "", filter: "", creating: false,
      form: { name: "", login: "", role: "rider" }, secret: null, confirm: null,
      busy: false, message: "", failed: false,
    });
    onWillStart(() => { this.load(); });
  }

  call(method, args = []) {
    return this.rpc("/web/dataset/call_kw", { model: "fleet.mobile.accounts", method, args, kwargs: {} });
  }
  async load() {
    try {
      this.state.accounts = await this.call("listar");
    } catch (e) {
      this.fail(e, "No se pudieron cargar las cuentas.");
    }
    this.state.loading = false;
  }
  fail(error, fallback) {
    Object.assign(this.state, { failed: true, message: error?.data?.message || fallback });
  }

  get visible() {
    const query = plain(this.state.search).trim();
    const role = this.state.filter;
    return this.state.accounts.filter((a) => (!role || a.role === role || a.role === "both")
      && plain(`${a.name} ${a.login}`).includes(query));
  }

  async run(work, done) {
    if (this.state.busy) return;
    Object.assign(this.state, { busy: true, message: "", failed: false, confirm: null });
    try {
      await work();
      this.state.message = done;
    } catch (e) {
      this.fail(e, "No se pudo completar la operación.");
    }
    await this.load();
    this.state.busy = false;
  }
  create() {
    const f = this.state.form;
    return this.run(async () => {
      this.state.secret = await this.call("crear", [f.name, f.login, f.role]);
      this.state.form = { name: "", login: "", role: f.role };
      this.state.creating = false;
    }, "Cuenta creada.");
  }
  reset(account) {
    return this.run(async () => {
      this.state.secret = await this.call("restablecer_clave", [account.id]);
    }, "Contraseña restablecida.");
  }
  setRole(account, role) {
    return this.run(() => this.call("cambiar_rol", [account.id, role]), "Rol actualizado.");
  }
  setActive(account, active) {
    return this.run(() => this.call("activar", [account.id, active]), active ? "Cuenta activada." : "Cuenta desactivada.");
  }
  importCsv() {
    this.actions.doAction("fleet_rutas.action_mobile_import", { onClose: () => this.load() });
  }
}

AppAccounts.template = xml/* xml */`
<div class="ac">
  <div class="card ac_toolbar">
    <input type="search" placeholder="Buscar por nombre o correo" aria-label="Buscar cuentas" t-model="state.search" />
    <select aria-label="Filtrar por rol" t-model="state.filter">
      <option value="">Todos los roles</option>
      <option value="rider">Estudiantes</option>
      <option value="driver">Conductores</option>
    </select>
    <button type="button" class="btn s" t-on-click="importCsv"><i class="fa fa-upload" aria-hidden="true" /> Importar CSV</button>
    <button type="button" class="btn p ac_new" t-on-click="() => state.creating = !state.creating"><i class="fa fa-user-plus" aria-hidden="true" /> Nueva cuenta</button>
  </div>

  <form class="card ac_form" t-if="state.creating" t-on-submit.prevent="create">
    <label><span>Nombre <span class="req" aria-hidden="true">*</span></span><input name="nombre" required="required" maxlength="120" t-model="state.form.name" /></label>
    <label><span>Correo <span class="req" aria-hidden="true">*</span></span><input name="correo" type="email" required="required" t-model="state.form.login" /></label>
    <label>Rol<select name="rol" t-model="state.form.role">
      <option t-foreach="Object.keys(roles)" t-as="k" t-key="k" t-att-value="k" t-esc="roles[k]" />
    </select></label>
    <button type="submit" class="btn p" t-att-disabled="state.busy">Crear cuenta</button>
  </form>

  <div class="card ac_secret" t-if="state.secret" role="status">
    <p><b>Contraseña temporal de <t t-esc="state.secret.login" />:</b> <code t-esc="state.secret.password" /></p>
    <p>Entréguela a su titular. No se puede volver a consultar y la app pedirá cambiarla al entrar en
      <code>/flota/app</code>.</p>
    <button type="button" class="btn s" t-on-click="() => state.secret = null">Ya la anoté</button>
  </div>
  <p t-if="state.message" t-att-class="state.failed ? 'ac_message error' : 'ac_message'" t-att-role="state.failed ? 'alert' : 'status'" t-esc="state.message" />

  <div class="card tw">
    <p t-if="state.loading" role="status">Cargando cuentas…</p>
    <p t-elif="!state.accounts.length">Todavía no hay cuentas. Cree una o impórtelas desde un archivo CSV.</p>
    <p t-elif="!visible.length">Ninguna cuenta coincide.</p>
    <table t-else="" class="uta-table">
      <thead><tr><th>Nombre</th><th>Correo</th><th>Rol</th><th>Estado</th><th>Rutas que sigue</th><th>Acciones</th></tr></thead>
      <tbody>
        <tr t-foreach="visible" t-as="a" t-key="a.id">
          <td t-esc="a.name" />
          <td t-esc="a.login" />
          <td><select t-att-aria-label="'Rol de ' + a.name" t-att-disabled="state.busy" t-on-change="(ev) => this.setRole(a, ev.target.value)">
            <option t-if="a.role === 'both'" value="both" selected="selected" disabled="disabled">Estudiante y conductor (actual)</option>
            <option t-foreach="Object.keys(roles)" t-as="k" t-key="k" t-att-value="k" t-att-selected="a.role === k" t-esc="roles[k]" />
          </select></td>
          <td>
            <span t-if="!a.active" class="pill rd">Desactivada</span>
            <span t-elif="a.pending" class="pill am" title="Aún no cambió su contraseña">Contraseña temporal</span>
            <span t-else="" class="pill gn">Activa</span>
          </td>
          <td t-att-title="a.routes.join(', ')" t-esc="a.routes.length" />
          <td><div class="ac_actions">
            <t t-if="state.confirm and state.confirm.id === a.id">
              <button type="button" class="btn p" t-on-click="() => state.confirm.kind === 'reset' ? this.reset(a) : this.setActive(a, false)">
                <t t-esc="state.confirm.kind === 'reset' ? 'Cambiar clave' : 'Desactivar'" /></button>
              <button type="button" class="btn s ac_icon" title="Cancelar" aria-label="Cancelar" t-on-click="() => state.confirm = null">
                <i class="fa fa-times" aria-hidden="true" /></button>
            </t>
            <t t-else="">
              <button type="button" class="btn s ac_icon" title="Restablecer contraseña" t-att-aria-label="'Restablecer contraseña de ' + a.name"
                      t-att-disabled="state.busy or !a.active" t-on-click="() => state.confirm = { id: a.id, kind: 'reset' }">
                <i class="fa fa-key" aria-hidden="true" /></button>
              <button type="button" class="btn s ac_icon" t-if="a.active" title="Desactivar cuenta" t-att-aria-label="'Desactivar cuenta de ' + a.name"
                      t-att-disabled="state.busy" t-on-click="() => state.confirm = { id: a.id, kind: 'off' }">
                <i class="fa fa-ban" aria-hidden="true" /></button>
              <button type="button" class="btn s ac_icon" t-else="" title="Activar cuenta" t-att-aria-label="'Activar cuenta de ' + a.name"
                      t-att-disabled="state.busy" t-on-click="() => this.setActive(a, true)">
                <i class="fa fa-check" aria-hidden="true" /></button>
            </t>
          </div></td>
        </tr>
      </tbody>
    </table>
  </div>
</div>`;
