/** @odoo-module **/
/**
 * Menú lateral de la aplicación Flota. Lee los menús de Odoo (respeta permisos) y
 * deja la barra superior como cabecera. En otras aplicaciones no se muestra.
 */
import { Component, onMounted, onPatched, onWillUnmount, useState, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";

const APP = "fleet.menu_root";
const ICONS = {
  "fleet_rutas.menu_fleet_rutas_dashboard": "fa-bar-chart",
  "fleet_rutas.menu_tb_monitoreo": "fa-map-marker",
  "fleet.fleet_vehicle_menu": "fa-bus",
  "fleet_rutas.menu_tb_rutas": "fa-code-fork",
  "fleet_rutas.menu_fleet_recorridos_action": "fa-calendar",
  "fleet_rutas.menu_tb_historial": "fa-history",
  "fleet_rutas.menu_fleet_incidencias_action": "fa-exclamation-triangle",
  "fleet_rutas.menu_fleet_rutas_operaciones": "fa-database",
  "fleet.fleet_configuration": "fa-cog",
};
/** Pestañas internas del dashboard y el menú que les corresponde. */
const TAB_MENUS = {
  panel: "fleet_rutas.menu_fleet_rutas_dashboard",
  monitoreo: "fleet_rutas.menu_tb_monitoreo",
  recorridos: "fleet_rutas.menu_tb_historial",
  rutas: "fleet_rutas.menu_tb_rutas",
  asignaciones: "fleet_rutas.menu_fleet_recorridos_action",
  sync: "fleet_rutas.menu_tb_sync",
  grafana: "fleet_rutas.menu_tb_grafana",
  traccar: "fleet_rutas.menu_tb_traccar",
};

export class FleetSidebar extends Component {
  setup() {
    this.menus = useService("menu");
    this.state = useState({ version: 0, active: null, open: false, expanded: {} });
    useBus(this.env.bus, "MENUS:APP-CHANGED", () => this.state.version++);
    useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.onAction());
    this.onTab = (ev) => {
      const menu = this.find((m) => m.xmlid === TAB_MENUS[ev.detail]);
      if (menu) this.activate(menu);
    };
    onMounted(() => {
      window.addEventListener("fleet-tab-changed", this.onTab);
      this.syncBody();
    });
    onPatched(() => this.syncBody());
    onWillUnmount(() => {
      window.removeEventListener("fleet-tab-changed", this.onTab);
      document.body.classList.remove("o_trazabus");
    });
  }

  get visible() {
    return this.state.version >= 0 && this.menus.getCurrentApp()?.xmlid === APP;
  }

  get sections() {
    const app = this.menus.getCurrentApp();
    return app ? this.menus.getMenuAsTree(app.id).childrenTree : [];
  }

  /** Entradas de un grupo, incluyendo las de sus subgrupos. */
  leaves(menu) {
    return menu.childrenTree.flatMap((child) =>
      child.childrenTree.length ? this.leaves(child) : [child]);
  }

  find(test) {
    return this.visible
      ? this.sections.flatMap((s) => (s.childrenTree.length ? this.leaves(s) : [s])).find(test)
      : undefined;
  }

  activate(menu) {
    this.state.active = menu.id;
    const group = this.sections.find((s) =>
      s.childrenTree.length && this.leaves(s).some((m) => m.id === menu.id));
    if (group) this.state.expanded[group.id] = true;
  }

  onAction() {
    this.state.version++;
    const action = this.env.services.action.currentController?.action;
    const menu = action && this.find((m) => m.actionID === action.id);
    if (menu) this.activate(menu);
  }

  icon(menu) {
    return "fa " + (ICONS[menu.xmlid] || "fa-circle-o");
  }

  syncBody() {
    document.body.classList.toggle("o_trazabus", this.visible);
  }

  async select(menu) {
    this.state.open = false;
    this.activate(menu);
    await this.menus.selectMenu(menu);
  }
}

FleetSidebar.template = xml`
<div class="tb_root">
  <t t-if="visible">
    <button type="button" class="tb_toggle" t-att-aria-expanded="state.open ? 'true' : 'false'" aria-label="Abrir menú de Flota" t-on-click="() => state.open = !state.open">
      <i class="fa fa-bars" aria-hidden="true" />
    </button>
    <nav t-att-class="'tb_sidebar' + (state.open ? ' open' : '')" aria-label="Navegación de Flota">
      <t t-foreach="sections" t-as="section" t-key="section.id">
        <button t-if="!section.childrenTree.length" type="button"
                t-att-class="'tb_nav_item' + (state.active === section.id ? ' on' : '')"
                t-att-aria-current="state.active === section.id ? 'page' : undefined"
                t-on-click="() => this.select(section)">
          <i t-att-class="icon(section)" aria-hidden="true" /><span t-esc="section.name" />
        </button>
        <t t-else="">
          <button type="button" class="tb_nav_item tb_group" t-att-aria-expanded="state.expanded[section.id] ? 'true' : 'false'"
                  t-on-click="() => state.expanded[section.id] = !state.expanded[section.id]">
            <i t-att-class="icon(section)" aria-hidden="true" /><span t-esc="section.name" />
            <i t-att-class="'fa tb_caret ' + (state.expanded[section.id] ? 'fa-angle-up' : 'fa-angle-down')" aria-hidden="true" />
          </button>
          <t t-if="state.expanded[section.id]">
            <button t-foreach="leaves(section)" t-as="menu" t-key="menu.id" type="button"
                    t-att-class="'tb_nav_item tb_child' + (state.active === menu.id ? ' on' : '')"
                    t-att-aria-current="state.active === menu.id ? 'page' : undefined"
                    t-on-click="() => this.select(menu)">
              <span t-esc="menu.name" />
            </button>
          </t>
        </t>
      </t>
    </nav>
  </t>
</div>`;

registry.category("main_components").add("FleetSidebar", { Component: FleetSidebar });
