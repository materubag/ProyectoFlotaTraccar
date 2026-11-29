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
  "fleet_rutas.menu_fleet_analytics_dashboard": "fa-pie-chart",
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
  dashboard: "fleet_rutas.menu_fleet_analytics_dashboard",
  panel: "fleet_rutas.menu_fleet_rutas_dashboard",
  monitoreo: "fleet_rutas.menu_tb_monitoreo",
  recorridos: "fleet_rutas.menu_tb_historial",
  rutas: "fleet_rutas.menu_tb_rutas",
  asignaciones: "fleet_rutas.menu_fleet_recorridos_action",
  sync: "fleet_rutas.menu_tb_sync",
  grafana: "fleet_rutas.menu_tb_grafana",
};

export class FleetSidebar extends Component {
  setup() {
    this.menus = useService("menu");
    this.media = window.matchMedia('(max-width: 767.98px)');
    let collapsed=false;
    try { collapsed=localStorage.getItem('traza_menu')==='0'; } catch (_) {}
    this.state = useState({ version: 0, active: null, open: false, collapsed, mobile:this.media.matches, expanded: {} });
    useBus(this.env.bus, "MENUS:APP-CHANGED", () => { this.state.open=false; this.onAction(); });
    useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.onAction());
    this.onTab = (ev) => {
      const menu = this.find((m) => m.xmlid === TAB_MENUS[ev.detail]);
      if (menu) this.activate(menu);
    };
    onMounted(() => {
      window.addEventListener("fleet-tab-changed", this.onTab);
      this.onResize=()=>this.measureHeader();
      this.onMedia=ev=>{this.state.mobile=ev.matches;this.state.open=false;};
      this.media.addEventListener('change',this.onMedia);
      window.addEventListener('resize',this.onResize);
      this.onKey=ev=>this.handleKey(ev);
      document.addEventListener('keydown',this.onKey);
      const navbar=document.querySelector('.o_main_navbar');
      if(navbar&&window.ResizeObserver){this.observer=new ResizeObserver(this.onResize);this.observer.observe(navbar);}
      this.syncBody();
      this.onAction();
    });
    onPatched(() => this.syncBody());
    onWillUnmount(() => {
      window.removeEventListener("fleet-tab-changed", this.onTab);
      this.media.removeEventListener('change',this.onMedia);
      window.removeEventListener('resize',this.onResize);
      document.removeEventListener('keydown',this.onKey);
      this.observer?.disconnect();
      document.body.classList.remove('o_trazabus','tb_mini','tb_drawer');
      document.body.style.removeProperty('--tb-top');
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
    const tab=action?.context?.fleet_tab;
    const menu = action && this.find((m) => tab && TAB_MENUS[tab] ? m.xmlid===TAB_MENUS[tab] : Number(m.actionID)===Number(action.id));
    if (menu) this.activate(menu);
  }

  icon(menu) {
    return "fa " + (ICONS[menu.xmlid] || "fa-circle-o");
  }

  measureHeader() {
    const navbar=document.querySelector('.o_main_navbar');
    if(this.visible&&navbar)document.body.style.setProperty('--tb-top',Math.max(0,navbar.getBoundingClientRect().bottom)+'px');
  }

  syncBody() {
    document.body.classList.toggle('o_trazabus',this.visible);
    document.body.classList.toggle('tb_mini',this.visible&&!this.state.mobile&&this.state.collapsed);
    document.body.classList.toggle('tb_drawer',this.visible&&this.state.mobile&&this.state.open);
    this.measureHeader();
  }

  get isOpen() {return this.state.mobile?this.state.open:!this.state.collapsed;}
  remember() {try {localStorage.setItem('traza_menu',this.state.collapsed?'0':'1');} catch (_) {}}
  toggle() {
    if(this.state.mobile)this.state.open=!this.state.open;
    else {this.state.collapsed=!this.state.collapsed;this.remember();}
  }
  closeMenu() {this.state.open=false;document.querySelector('.tb_toggle')?.focus();}
  groupActive(section) {return this.leaves(section).some(menu=>menu.id===this.state.active);}
  groupVisible(section) {return (this.state.mobile||!this.state.collapsed)&&!!this.state.expanded[section.id];}
  toggleGroup(section) {
    if(!this.state.mobile&&this.state.collapsed){this.state.collapsed=false;this.remember();}
    this.state.expanded[section.id]=!this.state.expanded[section.id];
  }
  handleKey(ev) {
    if(!this.visible||!this.state.mobile||!this.state.open)return;
    if(ev.key==='Escape'){ev.preventDefault();this.closeMenu();}
    if(ev.key==='Tab') {
      const items=[...document.querySelectorAll('.tb_toggle, .tb_sidebar button')].filter(el=>el.getClientRects().length&&!el.closest('[inert]'));
      if(items.length){ev.preventDefault();const at=items.indexOf(document.activeElement);items[(at+(ev.shiftKey?-1:1)+items.length)%items.length].focus();}
    }
  }

  async select(menu) {
    this.state.open = false;
    this.activate(menu);
    await this.menus.selectMenu(menu);
  }
}

FleetSidebar.template = xml`
<t t-portal="'body'">
<div class="tb_root">
  <t t-if="visible">
    <button type="button" class="tb_toggle" t-att-aria-expanded="isOpen?'true':'false'" aria-controls="traza_sidebar"
            t-att-aria-label="isOpen?'Contraer menú lateral':'Expandir menú lateral'" t-att-title="isOpen?'Contraer menú lateral':'Expandir menú lateral'" t-on-click="toggle">
      <i class="fa fa-bars" aria-hidden="true" />
    </button>
    <button t-if="state.mobile &amp;&amp; state.open" class="tb_veil" type="button" tabindex="-1" aria-label="Cerrar menú lateral" t-on-click="closeMenu"/>
    <nav id="traza_sidebar" t-att-class="'tb_sidebar'+(state.open?' open':'')" aria-label="Navegación de Flota"
         t-att-inert="state.mobile &amp;&amp; !state.open?'':undefined">
      <t t-foreach="sections" t-as="section" t-key="section.id">
        <button t-if="!section.childrenTree.length" type="button"
                t-att-class="'tb_nav_item'+(state.active===section.id?' on':'')"
                t-att-aria-current="state.active===section.id?'page':undefined" t-att-aria-label="section.name" t-att-title="section.name"
                t-on-click="() => this.select(section)">
          <i t-att-class="icon(section)" aria-hidden="true"/><span t-esc="section.name"/>
        </button>
        <div t-else="" t-att-class="'tb_group_wrap'+(groupVisible(section)?' expanded':'')">
          <button type="button" t-att-class="'tb_nav_item tb_group'+(groupActive(section)?' on':'')" t-att-aria-expanded="groupVisible(section)?'true':'false'"
                  t-att-aria-controls="'tb_submenu_'+section.id" t-att-aria-label="section.name" t-att-title="section.name"
                  t-on-click="()=>this.toggleGroup(section)">
            <i t-att-class="icon(section)" aria-hidden="true"/><span t-esc="section.name"/>
            <i class="fa fa-angle-down tb_caret" aria-hidden="true"/>
          </button>
          <div class="tb_submenu" t-att-id="'tb_submenu_'+section.id" t-att-inert="!groupVisible(section)?'':undefined">
            <div>
              <button t-foreach="leaves(section)" t-as="menu" t-key="menu.id" type="button"
                      t-att-class="'tb_nav_item tb_child'+(state.active===menu.id?' on':'')"
                      t-att-aria-current="state.active===menu.id?'page':undefined"
                      t-att-tabindex="groupVisible(section)?0:-1" t-att-title="menu.name" t-on-click="()=>this.select(menu)">
                <span t-esc="menu.name"/>
              </button>
            </div>
          </div>
        </div>
      </t>
    </nav>
  </t>
</div>
</t>`;

registry.category("main_components").add("FleetSidebar", { Component: FleetSidebar });
