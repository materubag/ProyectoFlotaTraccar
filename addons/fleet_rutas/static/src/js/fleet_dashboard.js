/** @odoo-module **/
/** Vistas de lectura: solo consulta registros y métricas existentes mediante el ORM. */
import { Component, useState, onMounted, onWillUnmount, useRef, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
  SERIES, byRoute, compare, dailyTrend, formatValue, incidentsByType, periodRange, resolveOrigin,
  routeChart, selectTrips, summarize, summaryReport,
} from "@fleet_rutas/js/dashboard_metrics";
import { STATES, TYPES } from "@fleet_rutas/js/history_logic";
import { TripHistory } from "@fleet_rutas/js/trip_history";
import { TripAssignments } from "@fleet_rutas/js/trip_assignments";
import { AppAccounts } from "@fleet_rutas/js/app_accounts";
import { FleetAnalytics } from "@fleet_rutas/js/fleet_analytics";
const TABS = [
  { id: "panel", label: "Indicadores", icon: "fa-dashboard" },
  { id: "monitoreo", label: "Monitoreo GPS", icon: "fa-map-marker" },
  { id: "asignaciones", label: "Programar recorridos", icon: "fa-calendar-check-o" },
  { id: "recorridos", label: "Historial", icon: "fa-road" },
  { id: "rutas", label: "Rutas y paradas", icon: "fa-calendar" },
  { id: "cuentas", label: "Cuentas", icon: "fa-users" },
  { id: "sync", label: "Conexión GPS", icon: "fa-signal" },
  { id: "grafana", label: "Reportes en Grafana", icon: "fa-line-chart" },
];
/** Secciones de Indicadores: el resumen y los tableros de análisis. */
const SECTIONS = [
  { id: "resumen", label: "Resumen" },
  { id: "rutas", label: "Operación" },
  { id: "incidencias", label: "Incidencias" },
  { id: "paradas", label: "Rutas y paradas" },
  { id: "calidad", label: "Calidad e integración" },
];
/** El historial para análisis es voluminoso: se relee cada minuto, no cada cinco segundos. */
const ANALYSIS_REFRESH = 60000;
const METRICS = [
  [
    "Cumplimiento de rutas",
    "Media de recorridos que cumplen × 100",
    "pct_cumplimiento_ruta",
    "%",
    "Cumplimiento del trazado y puntos de control",
  ],
  [
    "Puntualidad",
    "Paradas dentro de tolerancia / programadas × 100",
    "pct_puntualidad",
    "%",
    "Incluye las omisiones en el total programado",
  ],
  [
    "Retraso promedio",
    "Σ retrasos positivos / paradas visitadas",
    "retraso_promedio_min",
    "min",
    "Los adelantos no compensan los retrasos",
  ],
  [
    "Paradas cumplidas",
    "Visitadas / programadas × 100",
    "pct_paradas_cumplidas",
    "%",
    "Puntos alcanzados dentro de su radio",
  ],
  [
    "Desviación de ruta",
    "Posiciones fuera del corredor / posiciones × 100",
    "pct_desviacion_ruta",
    "%",
    "Depende del trazado de referencia",
  ],
  [
    "Diferencia de distancia",
    "Distancia GPS − distancia estimada",
    "diferencia_distancia_km",
    "km",
    "Positivo: mayor distancia recorrida",
  ],
  [
    "Tiempo de recorrido",
    "Fin real − inicio real",
    "duracion_real_min",
    "min",
    "Duración de los recorridos evaluados",
  ],
  [
    "Frecuencia de incidencias",
    "Incidencias de recorridos medidos / horas de operación",
    "frecuencia_incidencias",
    "inc/h",
    "Frecuencia de eventos detectados",
  ],
  [
    "Integridad GPS",
    "(1 − segundos sin señal / duración) × 100",
    "integridad_gps_pct",
    "%",
    "Continuidad de la telemetría en la ventana evaluada",
  ],
  [
    "Exactitud Traccar–Odoo",
    "Posiciones coincidentes / comparadas × 100",
    "exactitud_sincronizacion_pct",
    "%",
    "Comparación con el JSON recibido; requiere muestra",
  ],
  [
    "Tiempo del cálculo",
    "Fin de evaluación − comienzo",
    "tiempo_respuesta_ms",
    "ms",
    "Tiempo parcial: excluye red e interfaz",
  ],
  [
    "Precisión de incidencias",
    "Verdaderos positivos / eventos validados × 100",
    "tasa_verdaderos_positivos_pct",
    "%",
    "Requiere validación humana; no mide falsos negativos",
  ],
];
class FleetRutasDashboard extends Component {
  static components = { TripHistory, TripAssignments, AppAccounts, FleetAnalytics };
  setup() {
    this.rpc = useService("rpc");
    this.actionService = useService("action");
    this.user = useService("user");
    this.routeImportInput = useRef("routeImportInput");
    this.tabs = TABS;
    this.sections = SECTIONS;
    let saved = {};
    try {
      saved = JSON.parse(
        sessionStorage.getItem("fleet_dashboard_navigation") || "{}",
      );
    } catch (e) {}
    const old = sessionStorage.getItem("fleet_dashboard_tab");
    // Cada entrada del menú lateral indica su pestaña en el contexto de la acción.
    const requested = this.props.action?.context?.fleet_tab;
    // Al volver desde una tabla o ficha, Odoo reutiliza la acción: se recupera la pestaña.
    const nav = this.props.action?.fleetNav;
    this.state = useState({
      tab: [nav?.tab, requested, saved.tab, old].find((id) => TABS.some((t) => t.id === id)) || "panel",
      section: [nav?.section, saved.section].find((id) => SECTIONS.some((s) => s.id === id)) || "resumen",
      analysis: null,
      // Pestañas anteriores a las que se llegó desde dentro del panel.
      back: nav ? [...nav.back] : [],
      assignRouteId: null,
      tripId: saved.tripId || null,
      activeId: null,
      routeId: null,
      routeSearch: "",
      routeBusy: false,
      routeMessage: "",
      exporting: false,
      exportError: "",
      routeError: false,
      routeFilter: "",
      period: "",
      origin: "auto",
      trips: [],
      routes: [],
      stops: [],
      vehicles: [],
      metrics: [],
      incidents: [],
      syncs: [],
      activeChecks: [],
      loading: true,
      error: "",
      syncBusy: false,
      syncMessage: "",
      traccarUrl: "",
      traccarError: "",
      connection: null,
      connectionError: "",
      updated: "",
    });
    this.disposed = false;
    this.inFlight = false;
    onMounted(() => {
      this.announceTab();
      if (this.state.tab === "sync") this.loadTraccarUrl();
      this.loadData();
      this.timer = setInterval(() => this.loadData(), 5000);
    });
    onWillUnmount(() => {
      this.disposed = true;
      this.save();
      clearInterval(this.timer);
    });
  }
  save() {
    if (this.props.action) {
      this.props.action.fleetNav = { tab: this.state.tab, section: this.state.section, back: [...this.state.back] };
    }
    try {
      sessionStorage.setItem("fleet_dashboard_tab", this.state.tab);
      sessionStorage.setItem(
        "fleet_dashboard_navigation",
        JSON.stringify({
          tab: this.state.tab,
          tripId: this.state.tripId,
          section: this.state.section,
        }),
      );
    } catch (e) {}
  }
  announceTab() {
    window.dispatchEvent(new CustomEvent("fleet-tab-changed", { detail: this.state.tab }));
  }
  /** Recuerda la pantalla actual antes de pasar a otra. */
  remember(next) {
    if (next !== this.state.tab) this.state.back.push(this.state.tab);
  }
  goBack() {
    const tab = this.state.back.pop();
    if (tab) this.showTab(tab);
  }
  get backLabel() {
    const tab = this.state.back[this.state.back.length - 1];
    return this.tabs.find((t) => t.id === tab)?.label;
  }
  get grafanaProps() {
    return this.backLabel ? { onBack: () => this.goBack(), backTitle: "Volver a " + this.backLabel } : {};
  }
  setTab(id) {
    this.remember(id);
    this.showTab(id);
  }
  showTab(id) {
    if (id !== "asignaciones") this.state.assignRouteId = null;
    this.state.tab = id;
    this.save();
    this.announceTab();
    if (id === "sync") {
      this.loadTraccarUrl();
      this.loadData();
    }
  }
  async loadTraccarUrl() {
    this.state.traccarError = "";
    try {
      this.state.traccarUrl = await this.call("fleet.traccar.sync", "get_traccar_web_url");
    } catch (e) {
      this.state.traccarError =
        e?.data?.message || "No se pudo obtener la dirección de Traccar.";
    }
  }
  get traccarBlocked() {
    return window.location.protocol === "https:" && this.state.traccarUrl.startsWith("http:");
  }
  openNewRoute() {
    window.location.assign("/fleet_rutas/rutas/nueva");
  }
  openEditRoute() {
    if (!this.selectedRoute) return;
    window.location.assign("/fleet_rutas/rutas/nueva?route_id=" + this.selectedRoute.id);
  }
  openRoutePath() {
    if (!this.selectedRoute) return;
    window.location.assign("/fleet_rutas/trazado/" + this.selectedRoute.id);
  }
  async exportRoute() {
    if (!this.selectedRoute) return;
    const response = await fetch(
      "/fleet_rutas/rutas/" + this.selectedRoute.id + "/exportar",
    );
    if (!response.ok) {
      alert("No se pudo exportar la ruta.");
      return;
    }
    const blob = await response.blob();
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match?.[1] || "ruta.json";
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }
  async importRouteFile(event) {
    const input = event.target;
    const file = input.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const response = await fetch("/fleet_rutas/rutas/importar?csrf_token=" + encodeURIComponent(odoo.csrf_token), {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: text,
      });
      let result = {};
      try {
        result = await response.json();
      } catch (e) {
        alert("Odoo no pudo procesar la importación. Actualiza la página e intenta nuevamente.");
        return;
      }
      if (!response.ok) {
        alert(result.message || "No se pudo importar la ruta.");
        return;
      }
      const skipped = result.schedules_skipped?.length
        ? "\nVehículos no encontrados: " + result.schedules_skipped.join(", ")
        : "";
      alert(
        "Ruta importada como " + result.route_code +
        ". Programaciones creadas: " + result.schedules_created + "." +
        skipped,
      );
      await this.loadData();
    } catch (e) {
      alert("No se pudo leer el archivo de ruta.");
    } finally {
      input.value = "";
    }
  }
  openRouteImport() {
    this.routeImportInput.el?.click();
  }
  async call(model, method, args = [], kwargs = {}) {
    return this.rpc("/web/dataset/call_kw", { model, method, args, kwargs });
  }
  async rows(model, fields, domain = [], order = "id desc") {
    const result = [];
    let batch;
    do {
      batch = await this.call(model, "search_read", [], {
        domain,
        fields,
        order,
        offset: result.length,
        limit: 200,
      });
      result.push(...batch);
    } while (batch.length === 200);
    return result;
  }
  async loadConnection() {
    try {
      this.state.connection = await this.call("fleet.traccar.sync", "estado_conexion");
      this.state.connectionError = "";
    } catch (e) {
      this.state.connectionError = e?.data?.message || "No se pudo consultar la conexión GPS.";
    }
  }
  gpsProblem(vehicle) {
    return {
      sin_senal: "Sin señal reciente",
      lenta: `Envía cada ${vehicle.interval} s`,
      eliminado: "No existe en Traccar",
    }[vehicle.state] || vehicle.state;
  }
  /** Lectura completa después de guardar, esperando la que esté en marcha. */
  async reload() {
    while (this.inFlight && !this.disposed) await new Promise((done) => setTimeout(done, 100));
    await this.loadData();
  }
  /** Datos completos de los tableros; solo se piden cuando uno está a la vista. */
  async loadAnalysis() {
    if (this.state.tab !== "panel" || this.state.section === "resumen") return;
    if (this.state.analysis && Date.now() - this.analysisAt < ANALYSIS_REFRESH) return;
    const grouped = (domain) => this.call("fleet.posicion.gps", "read_group", [], {
      domain, fields: ["recorrido_id"], groupby: ["recorrido_id"], lazy: false,
    });
    const [syncs, gpsGroups, originalGroups, checks] = await Promise.all([
      this.rows("fleet.traccar.sync", ["fecha_inicio", "fecha_fin", "estado", "duracion_segundos",
        "registros_nuevos", "registros_duplicados", "registros_error"]),
      grouped([["recorrido_id", "!=", false]]),
      grouped([["recorrido_id", "!=", false], ["payload_origen", "!=", false], ["payload_origen", "!=", ""]]),
      this.rows("fleet.cumplimiento.parada", ["recorrido_id", "parada_id", "cumplida", "retraso_min", "puntual"]),
    ]);
    if (this.disposed) return;
    const { trips, routes, vehicles, metrics, incidents, updated } = this.state;
    this.analysisAt = Date.now();
    this.state.analysis = { trips, routes, vehicles, metrics, incidents, syncs, gpsGroups, originalGroups, checks, updated };
  }
  setSection(id) {
    this.state.section = id;
    this.save();
    return this.reload();
  }
  refreshAnalysis() {
    this.analysisAt = 0;
    return this.reload();
  }
  async loadData() {
    if (this.inFlight || this.disposed) return;
    this.inFlight = true;
    try {
      const [trips, routes, stops, vehicles, metrics, incidents, syncs] =
        await Promise.all([
          this.rows(
            "fleet.recorrido",
            [
              "name",
              "ruta_id",
              "vehicle_id",
              "conductor_id",
              "fecha_inicio",
              "fecha_fin_estimada",
              "fecha_inicio_real",
              "fecha_fin_real",
              "estado",
              "simulado",
              "distancia_real_km",
              "porcentaje_paradas_cumplidas",
              "tiene_desviacion",
              "serie",
            ],
            [],
            "fecha_inicio desc, id desc",
          ),
          this.rows("fleet.ruta", [
            "name",
            "code",
            "estado",
            "origen",
            "destino",
            "distancia_estimada_km",
            "duracion_estimada_min",
            "publicada_app",
          ]),
          this.rows(
            "fleet.parada",
            [
              "name",
              "ruta_id",
              "secuencia",
              "minutos_desde_salida",
              "tolerancia_min",
              "radio_proximidad_m",
              "latitud",
              "longitud",
              "active",
            ],
            // Incluye las archivadas: el detalle de recorridos antiguos las necesita.
            [["active", "in", [true, false]]],
            "secuencia,id",
          ),
          this.rows("fleet.vehicle", [
            "display_name",
            "license_plate",
            "traccar_tracking_enabled",
            "traccar_device_id",
            "traccar_unique_id",
            "traccar_device_status",
            "traccar_last_update",
            "traccar_last_latitude",
            "traccar_last_longitude",
            "traccar_last_speed",
          ]),
          this.rows("fleet.metricas.recorrido", [
            "recorrido_id",
            "ruta_id",
            "fecha_recorrido",
            "calidad_sync_disponible",
            "deteccion_validada",
            "distancia_real_km",
            ...METRICS.map((m) => m[2]),
          ]),
          this.rows(
            "fleet.incidencia",
            ["recorrido_id", "tipo", "timestamp", "descripcion", "resuelta", "validacion", "severidad", "justificacion"],
            [],
            "timestamp desc,id desc",
          ),
          this.call("fleet.traccar.sync", "search_read", [], {
            domain: [],
            fields: [
              "fecha_inicio",
              "estado",
              "registros_procesados",
              "registros_nuevos",
              "registros_duplicados",
              "registros_error",
              "error_mensaje",
            ],
            limit: 1,
            order: "id desc",
          }),
        ]);
      if (this.disposed) return;
      Object.assign(this.state, {
        trips,
        routes,
        stops,
        vehicles,
        metrics,
        incidents,
        syncs,
        loading: false,
        error: "",
        updated: new Date().toLocaleTimeString("es-EC"),
      });
      if (this.state.tab === "sync") await this.loadConnection();
      await this.loadAnalysis();
      if (this.state.tripId && !trips.some((t) => t.id === this.state.tripId))
        this.state.tripId = null;
      const activeIds = trips
        .filter((t) => t.estado === "en_curso")
        .map((t) => t.id);
      this.state.activeChecks = activeIds.length
        ? await this.rows(
            "fleet.cumplimiento.parada",
            ["recorrido_id", "parada_id", "cumplida", "timestamp_llegada"],
            [["recorrido_id", "in", activeIds]],
            "secuencia_parada,id",
          )
        : [];
    } catch (e) {
      if (!this.disposed) {
        this.state.loading = false;
        this.state.error =
          "No se pudieron actualizar los registros. Se conserva la última lectura.";
      }
    } finally {
      this.inFlight = false;
    }
  }
  label(pair) {
    return pair ? (pair[1] || "—") : "—";
  }
  vehicleLabel(pair) {
    const vehicle = this.state.vehicles.find(v => v.id === pair?.[0]);
    return vehicle?.display_name || vehicle?.license_plate || this.label(pair);
  }
  stamp(value) {
    return value
      ? new Date(value.replace(" ", "T") + "Z").toLocaleString("es-EC")
      : "—";
  }
  status(value) {
    return STATES[value] || value;
  }
  type(value) {
    return TYPES[value] || value;
  }
  origin(trip) {
    return trip.simulado ? "Simulado" : "Real";
  }
  badge(value) {
    return ["completado", "online"].includes(value)
      ? "pill gn"
      : ["con_incidencias", "offline", "cancelado", "error"].includes(value)
        ? "pill rd"
        : "pill am";
  }
  stale(v) {
    return (
      !v.traccar_last_update ||
      Date.now() -
        new Date(v.traccar_last_update.replace(" ", "T") + "Z").getTime() >
        120000
    );
  }
  show(value) {
    return formatValue(value);
  }
  async exportSummary() {
    if (this.state.exporting) return;
    this.state.exporting = true;
    this.state.exportError = "";
    try {
      const board = this.board, s = this.state;
      const route = s.routes.find((r) => r.id === Number(s.routeFilter))?.name || "Todas las rutas";
      const period = s.period ? `Últimos ${s.period} días` : "Todo el historial";
      const origin = { real: "Reales", simulado: "Simulados" }[board.origin] || "Reales y simulados mezclados";
      const payload = summaryReport(board, {
        filters: [route, period, "Datos: " + origin], updated: s.updated || "",
        text: {
          type: (v) => this.type(v), status: (v) => this.status(v), stamp: (v) => this.stamp(v),
          vehicle: (v) => this.vehicleLabel(v), origin: (t) => this.origin(t),
        },
      });
      const form = new FormData();
      form.append("csrf_token", odoo.csrf_token);
      form.append("payload", JSON.stringify(payload));
      const response = await fetch("/fleet_rutas/analisis/pdf", { method: "POST", body: form, credentials: "same-origin" });
      if (!response.ok || !(response.headers.get("content-type") || "").includes("application/pdf")) throw new Error();
      const url = URL.createObjectURL(await response.blob()), link = document.createElement("a");
      link.href = url;
      link.download = "dashboard-resumen.pdf";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (_) {
      this.state.exportError = "No se pudo descargar el PDF. Reintente con la sesión activa.";
    } finally {
      this.state.exporting = false;
    }
  }
  /** Todo lo que muestra el panel, calculado una vez por dibujo con los mismos filtros. */
  get board() {
    const s = this.state;
    const origin = resolveOrigin(s.origin, s.trips, s.metrics);
    const range = periodRange(s.period);
    const pick = (window) => selectTrips(s.trips, { routeId: s.routeFilter, origin, range: window });
    const trips = pick(range.current);
    const summary = summarize(trips, s.metrics, s.incidents);
    const before = range.previous ? summarize(pick(range.previous), s.metrics, s.incidents) : null;
    const goals = { 1: "Mejor si sube", [-1]: "Mejor si baja" };
    const card = (icon, name, field, unit, better, detail = "") => ({
      icon, name, unit, detail: detail || goals[better] || "",
      value: formatValue(summary[field]),
      change: before ? compare(summary[field], before[field], better) : null,
    });
    const frequency = summary.frecuencia_incidencias;
    const incidentsCard = {
      icon: "fa-exclamation-triangle", name: "Incidencias", unit: "eventos", value: String(summary.incidents),
      detail: frequency === null ? "Frecuencia sin muestra" : `${frequency.toFixed(2)} por hora de operación`,
      change: before ? compare(summary.incidents, before.incidents, -1) : null,
    };
    const ids = new Set(trips.map((t) => t.id));
    const pending = s.incidents.filter((i) => ids.has(i.recorrido_id[0]) && !i.resuelta);
    const synced = s.metrics.filter((m) => ids.has(m.recorrido_id[0]) && m.calidad_sync_disponible).length;
    const validated = s.metrics.filter((m) => ids.has(m.recorrido_id[0]) && m.deteccion_validada).length;
    const quality = (icon, name, field, unit, detail) => ({ icon, name, unit, detail, value: formatValue(summary[field]) });
    const routes = s.routes.filter((r) => !s.routeFilter || r.id === Number(s.routeFilter));
    return {
      origin,
      summary,
      cards: [
        card("fa-check-circle", "Cumplimiento de rutas", "pct_cumplimiento_ruta", "%", 1),
        card("fa-clock-o", "Puntualidad", "pct_puntualidad", "%", 1),
        card("fa-hourglass-half", "Retraso promedio", "retraso_promedio_min", "min", -1),
        card("fa-map-marker", "Paradas cumplidas", "pct_paradas_cumplidas", "%", 1),
        card("fa-random", "Desviación de ruta", "pct_desviacion_ruta", "%", -1),
        card("fa-arrows-h", "Diferencia de distancia", "diferencia_distancia_km", "km", 0, "Recorrida menos estimada"),
        card("fa-road", "Tiempo de recorrido", "duracion_real_min", "min", 0, "Promedio"),
        incidentsCard,
      ],
      quality: [
        quality("fa-signal", "Integridad GPS", "integridad_gps_pct", "%", `${summary.measured} recorridos medidos`),
        quality("fa-exchange", "Exactitud Traccar–Odoo", "exactitud_sincronizacion_pct", "%",
          synced ? `${synced} con datos originales de Traccar` : "Requiere posiciones recibidas de Traccar"),
        quality("fa-tachometer", "Tiempo del cálculo", "tiempo_respuesta_ms", "ms", "Solo el cálculo; excluye red e interfaz"),
        quality("fa-bullseye", "Precisión de incidencias", "tasa_verdaderos_positivos_pct", "%",
          validated ? `${validated} recorridos con eventos validados` : "Requiere validar incidencias"),
      ],
      routes: byRoute(routes, trips, s.metrics, s.incidents),
      chart: routeChart(byRoute(routes, trips, s.metrics, s.incidents)),
      series: SERIES,
      trend: dailyTrend(trips, s.metrics, s.incidents),
      incidentBars: incidentsByType(TYPES, trips, s.incidents).filter((i) => i.count),
      pending: pending.slice(0, 5),
      pendingTotal: pending.length,
      recent: trips.filter((t) => t.estado !== "programado").slice(0, 5),
      rows: METRICS.map(([name, formula, field, unit, interpretation]) => ({
        name, formula, field, unit, interpretation,
        result: formatValue(summary[field]),
        source: `Métricas de recorrido (${field})`,
      })),
    };
  }
  get selectedRoute() {
    return (
      this.state.routes.find((r) => r.id === this.state.routeId) ||
      this.listedRoutes[0]
    );
  }
  get listedRoutes() {
    const plain = (text) => String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const query = plain(this.state.routeSearch).trim();
    return this.state.routes.filter((r) => plain(`${r.name} ${r.code} ${r.origen} ${r.destino}`).includes(query));
  }
  routeState(value) {
    return { activa: "Activa", mantenimiento: "En mantenimiento", suspendida: "Suspendida" }[value] || value;
  }
  selectRoute(id) {
    this.state.routeId = id;
    this.state.routeMessage = "";
  }
  /** Cambia la visibilidad en la app o el estado desde el propio panel. */
  async updateRoute(values, done) {
    const route = this.selectedRoute;
    if (!route || this.state.routeBusy) return;
    Object.assign(this.state, { routeId: route.id, routeBusy: true, routeMessage: "", routeError: false });
    try {
      await this.call("fleet.ruta", "write", [[route.id], values]);
      await this.reload();
      this.state.routeMessage = done;
    } catch (e) {
      this.state.routeError = true;
      this.state.routeMessage = e?.data?.message || "No se pudo guardar el cambio.";
      await this.reload();
    } finally {
      this.state.routeBusy = false;
    }
  }
  openRouteForm() {
    this.save();
    this.actionService.doAction({
      type: "ir.actions.act_window", res_model: "fleet.ruta", res_id: this.selectedRoute.id, views: [[false, "form"]],
    });
  }
  get routeStops() {
    return this.selectedRoute
      ? this.state.stops.filter((p) => p.active && p.ruta_id[0] === this.selectedRoute.id)
      : [];
  }
  get activeTrips() {
    return this.state.trips.filter((t) => t.estado === "en_curso");
  }
  get activeTrip() {
    return (
      this.activeTrips.find((t) => t.id === this.state.activeId) ||
      this.activeTrips[0]
    );
  }
  get activeControls() {
    const trip = this.activeTrip;
    return trip
      ? this.state.activeChecks.filter((c) => c.recorrido_id[0] === trip.id)
      : [];
  }
  get latestSync() {
    return this.state.syncs[0];
  }
  get programming() {
    return this.state.trips.filter((t) =>
      ["programado", "en_curso"].includes(t.estado),
    );
  }
  programmingForRoute(routeId) {
    return this.programming.filter((trip) => trip.ruta_id?.[0] === routeId);
  }
  /** Abre un recorrido en el historial (id nulo: volver a la lista). */
  selectTrip(id) {
    this.remember("recorridos");
    this.state.tripId = id;
    this.state.tab = "recorridos";
    this.save();
    this.announceTab();
  }
  /** Abre un recorrido nuevo con la ruta ya elegida. */
  assignRoute(routeId) {
    this.state.assignRouteId = routeId;
    this.setTab("asignaciones");
  }
  get GrafanaDashboard() {
    const actions = registry.category("actions");
    return actions.contains("fleet_reports.grafana_dashboard")
      ? actions.get("fleet_reports.grafana_dashboard") : null;
  }
  get analysisOpen() {
    return this.state.tab === "panel" && this.state.section !== "resumen";
  }
  get recordsLabel() {
    return {
      panel: "Tabla de métricas",
      monitoreo: "Posiciones GPS",
      asignaciones: "Tabla de recorridos",
      rutas: "Tabla de rutas",
      sync: "Historial de sincronización",
    }[this.state.tab];
  }
  openRecords(section) {
    this.save();
    const actions = {
      panel: "fleet_rutas.action_fleet_metricas",
      monitoreo: "fleet_rutas.action_fleet_posicion_gps",
      recorridos: "fleet_rutas.action_fleet_recorrido",
      rutas: "fleet_rutas.action_fleet_ruta",
      asignaciones: "fleet_rutas.action_fleet_recorrido",
      sync: "fleet_rutas.action_fleet_traccar_sync",
    };
    const sections = {
      rutas: "fleet_rutas.action_fleet_metricas",
      incidencias: "fleet_rutas.action_fleet_incidencia",
      paradas: "fleet_rutas.action_fleet_ruta",
      calidad: "fleet_rutas.action_fleet_metricas",
    };
    // El botón de la cabecera pasa el evento; los tableros pasan el nombre de su sección.
    this.actionService.doAction(typeof section === "string" ? sections[section] : actions[this.state.tab]);
  }
  async triggerSync() {
    if (this.state.syncBusy) return;
    this.state.syncBusy = true;
    this.state.syncMessage = "";
    try {
      const devices = await this.call(
        "fleet.traccar.sync",
        "sincronizar_dispositivos",
      );
      const result = await this.call(
        "fleet.traccar.sync",
        "sincronizar_ultima_posicion",
      );
      this.state.syncMessage =
        result.errores || devices.errores
          ? "Sincronización con errores. Consulta el registro."
          : "Sincronización terminada.";
      await this.loadData();
    } catch (e) {
      this.state.syncMessage =
        "No se pudo sincronizar. Revisa la conexión y los permisos.";
    } finally {
      this.state.syncBusy = false;
    }
  }
}
FleetRutasDashboard.template = xml/* xml */`
<div class="o_fleet_rutas_dashboard o_uta">
  <main t-att-class="'fleet_main' + (state.tab === 'grafana' ? ' fleet_main_grafana' : '')">
    <div class="hd" t-if="state.tab !== 'grafana'">
      <div class="tb_title">
        <button type="button" class="tb_back_icon" t-if="backLabel" t-on-click="goBack"
                t-att-title="'Volver a ' + backLabel" t-att-aria-label="'Volver a ' + backLabel"><i class="fa fa-arrow-left" aria-hidden="true" /></button>
        <h2 t-esc="tabs.find(t=&gt;t.id===state.tab).label" />
      </div>
      <div class="fleet_toolbar">
        <span class="lb" t-if="state.updated &amp;&amp; state.tab !== 'monitoreo' &amp;&amp; state.tab !== 'cuentas' &amp;&amp; !analysisOpen">Lectura: <t t-esc="state.updated" />
        </span>
        <span class="lb" t-if="state.tab === 'monitoreo'">Se actualiza cada 5 segundos</span>
        <button class="btn s" t-if="state.tab !== 'monitoreo' &amp;&amp; state.tab !== 'cuentas' &amp;&amp; !analysisOpen" t-on-click="loadData" t-att-disabled="inFlight">Actualizar</button>
        <button class="btn s" t-if="recordsLabel &amp;&amp; !analysisOpen" t-on-click="openRecords" t-esc="recordsLabel" />
        <button class="btn p fleet_summary_pdf" t-if="state.tab === 'panel' &amp;&amp; state.section === 'resumen'"
                t-on-click="exportSummary" t-att-disabled="state.exporting or state.loading" title="Descargar el resumen en PDF">
          <i class="fa fa-download" aria-hidden="true" /> <t t-esc="state.exporting ? 'Generando…' : 'Exportar PDF'" /></button>
        <button class="btn s fleet_to_grafana" t-if="state.tab === 'panel' &amp;&amp; user.isSystem &amp;&amp; GrafanaDashboard"
                t-on-click="() => this.setTab('grafana')"><i class="fa fa-line-chart" aria-hidden="true" /> Reportes en Grafana</button>
      </div>
    </div>
    <p t-if="state.loading &amp;&amp; state.tab !== 'grafana'" role="status">Cargando registros…</p>
    <div t-if="state.error &amp;&amp; state.tab !== 'grafana'" class="fleet_notice is_error" role="alert">
      <span t-esc="state.error" />
      <button class="btn s" t-on-click="loadData">Reintentar</button>
    </div>
    <p t-if="state.exportError &amp;&amp; state.tab === 'panel'" class="fleet_notice is_error" role="alert" t-esc="state.exportError" />
    <div class="fleet_sections" role="tablist" aria-label="Secciones de indicadores" t-if="state.tab === 'panel'">
      <button t-foreach="sections" t-as="s" t-key="s.id" type="button" role="tab" t-att-data-section="s.id"
              t-att-aria-selected="state.section === s.id ? 'true' : 'false'" t-att-class="state.section === s.id ? 'active' : ''"
              t-on-click="() => this.setSection(s.id)" t-esc="s.label" />
    </div>
    <t t-if="analysisOpen">
      <FleetAnalytics t-if="state.analysis" data="state.analysis" section="state.section"
                      onRefresh.bind="refreshAnalysis" onRecords.bind="openRecords" />
      <p t-elif="!state.error" role="status">Preparando el análisis…</p>
    </t>
    <t t-if="state.tab==='panel' &amp;&amp; state.section === 'resumen'">
      <t t-set="d" t-value="board" />
      <div class="fleet_filters">
        <label>Ruta <select t-model="state.routeFilter">
            <option value="">Todas las rutas</option>
            <option t-foreach="state.routes" t-as="r" t-key="r.id" t-att-value="r.id" t-esc="r.name" />
          </select>
        </label>
        <label>Período <select t-model="state.period">
            <option value="">Todo el historial</option>
            <option value="7">Últimos 7 días</option>
            <option value="30">Últimos 30 días</option>
            <option value="90">Últimos 90 días</option>
          </select>
        </label>
        <label>Datos <select t-on-change="(ev) =&gt; state.origin = ev.target.value">
            <option value="real" t-att-selected="d.origin==='real'">Reales</option>
            <option value="simulado" t-att-selected="d.origin==='simulado'">Simulados</option>
            <option value="todos" t-att-selected="d.origin==='todos'">Todos (mezclados)</option>
          </select>
        </label>
        <span class="lb"><t t-esc="d.summary.trips" /> recorridos · <t t-esc="d.summary.measured" /> medidos</span>
      </div>
      <p t-if="d.origin!=='real'" class="fleet_notice is_warning" role="status">
        <t t-if="d.origin==='simulado'">Mostrando datos SIMULADOS: no son resultados de la operación.</t>
        <t t-else="">Datos reales y simulados mezclados: no usar como resultados de la operación.</t>
      </p>

      <h3 class="fleet_section_title">Operación del transporte</h3>
      <div class="g g4">
        <div class="card fleet_kpi" t-foreach="d.cards" t-as="m" t-key="m.name">
          <span class="fleet_kpi_icon" aria-hidden="true"><i t-att-class="'fa ' + m.icon" /></span>
          <div>
            <div class="lb" t-esc="m.name" />
            <div t-att-class="'big' + (m.value==='Sin muestra' ? ' empty' : '')">
              <t t-esc="m.value" /> <small t-if="m.value!=='Sin muestra'" t-esc="m.unit" />
            </div>
            <div class="lb" t-if="m.detail" t-esc="m.detail" />
            <div t-if="m.change" t-att-class="'fleet_change ' + m.change.tone" t-esc="m.change.text" />
          </div>
        </div>
      </div>

      <div class="g fleet_charts">
        <section class="card">
          <h3>Resultados por ruta</h3>
          <ul class="fleet_legend">
            <li t-foreach="d.series" t-as="s" t-key="s.key"><i t-att-class="'serie_' + s.key" /><t t-esc="s.name" /></li>
          </ul>
          <div class="fleet_chart_group" t-foreach="d.chart.groups" t-as="g" t-key="g.id">
            <button type="button" class="btn btn-link p-0 text-start" title="Filtrar por esta ruta" t-on-click="()=&gt;state.routeFilter=String(g.id)">
              <b t-esc="g.name" /></button>
            <span class="lb"> · <t t-esc="g.measured" /> <t t-esc="g.measured === 1 ? 'recorrido medido' : 'recorridos medidos'" /></span>
            <div class="fleet_chart_row" t-foreach="g.bars" t-as="b" t-key="b.key" t-att-title="g.name + ' · ' + b.name + ': ' + b.label">
              <span class="fleet_sr" t-esc="b.name + ': '" />
              <u><i t-att-class="'serie_' + b.key" t-att-style="'width:' + b.width + '%'" /></u>
              <span t-esc="b.label" />
            </div>
          </div>
          <p t-if="!d.chart.groups.length">Sin recorridos medidos en la selección.</p>
          <p class="lb" t-if="d.chart.without.length">Sin mediciones: <t t-esc="d.chart.without.join(', ')" />.</p>
        </section>
        <section class="card">
          <h3>Incidencias más frecuentes (<t t-esc="d.summary.incidents" />)</h3>
          <div class="hb" t-foreach="d.incidentBars" t-as="i" t-key="i.type">
            <p><span t-esc="i.name" /><b><t t-esc="i.count" /> · <t t-esc="Math.round(i.share)" /> %</b></p>
            <u><i t-att-style="'width:'+i.width+'%;'" /></u>
          </div>
          <p t-if="!d.incidentBars.length">Sin incidencias en la selección.</p>
        </section>
      </div>

      <details class="card fleet_formulas">
        <summary>Tabla comparativa entre rutas</summary>
        <div class="tw">
          <table class="uta-table">
            <thead><tr><th>Ruta</th><th>Distancia (km)</th><th>Recorridos</th><th>Cumplimiento %</th><th>Puntualidad %</th><th>Retraso (min)</th><th>Desviación %</th><th>Distancia GPS (km)</th><th>Tiempo (min)</th><th>Incidencias</th></tr></thead>
            <tbody>
              <tr t-foreach="d.routes" t-as="r" t-key="r.id">
                <td><button class="btn btn-link p-0 text-start" t-on-click="()=&gt;state.routeFilter=String(r.id)" t-esc="r.name" /></td>
                <td t-esc="(r.distance || 0).toFixed(2)" />
                <td t-esc="r.trips" />
                <td><t t-esc="show(r.pct_cumplimiento_ruta)" /></td>
                <td>
                  <t t-esc="show(r.pct_puntualidad)" />
                  <u class="fleet_mini_bar" t-if="r.pct_puntualidad !== null"><i t-att-style="'width:'+r.pct_puntualidad+'%'" /></u>
                </td>
                <td t-esc="show(r.retraso_promedio_min)" />
                <td t-esc="show(r.pct_desviacion_ruta)" />
                <td t-esc="show(r.distancia_real_km)" />
                <td t-esc="show(r.duracion_real_min)" />
                <td t-esc="r.incidents" />
              </tr>
            </tbody>
          </table>
        </div>
      </details>

      <h3 class="fleet_section_title">Calidad del software</h3>
      <div class="g g4">
        <div class="card fleet_kpi" t-foreach="d.quality" t-as="m" t-key="m.name">
          <span class="fleet_kpi_icon" aria-hidden="true"><i t-att-class="'fa ' + m.icon" /></span>
          <div>
            <div class="lb" t-esc="m.name" />
            <div t-att-class="'big' + (m.value==='Sin muestra' ? ' empty' : '')">
              <t t-esc="m.value" /> <small t-if="m.value!=='Sin muestra'" t-esc="m.unit" />
            </div>
            <div class="lb" t-if="m.detail" t-esc="m.detail" />
            <div t-if="m.change" t-att-class="'fleet_change ' + m.change.tone" t-esc="m.change.text" />
          </div>
        </div>
      </div>
      <details class="card fleet_formulas">
        <summary>Fórmula, fuente, unidad, resultado e interpretación de cada indicador</summary>
        <div class="tw">
          <table class="uta-table fleet_metrics_table">
            <thead><tr><th>Indicador</th><th>Fórmula</th><th>Fuente</th><th>Unidad</th><th>Resultado</th><th>Interpretación</th></tr></thead>
            <tbody>
              <tr t-foreach="d.rows" t-as="m" t-key="m.field">
                <td t-esc="m.name" /><td t-esc="m.formula" /><td t-esc="m.source" /><td t-esc="m.unit" /><td t-esc="m.result" /><td t-esc="m.interpretation" />
              </tr>
            </tbody>
          </table>
        </div>
      </details>

      <h3 class="fleet_section_title">Seguimiento</h3>
      <div class="g fleet_charts">
        <section class="card">
          <h3>Evolución por día</h3>
          <ul class="fleet_legend">
            <li t-foreach="d.series.slice(0, 2)" t-as="s" t-key="s.key"><i t-att-class="'serie_' + s.key" /><t t-esc="s.name" /> (%)</li>
          </ul>
          <div class="fleet_trend" t-if="d.trend.length">
            <div class="fleet_trend_day" t-foreach="d.trend" t-as="day" t-key="day.key"
                 t-att-title="day.label+': puntualidad '+show(day.pct_puntualidad)+' %, cumplimiento '+show(day.pct_cumplimiento_ruta)+' %, '+day.measured+' recorridos'">
              <div class="fleet_trend_bars">
                <i class="serie_cumplimiento" t-att-style="'height:'+(day.pct_cumplimiento_ruta || 0)+'%'" />
                <i class="serie_puntualidad" t-att-style="'height:'+(day.pct_puntualidad || 0)+'%'" />
              </div>
              <small t-esc="day.label" />
              <small><t t-esc="Math.round(day.pct_cumplimiento_ruta || 0)" /> / <t t-esc="Math.round(day.pct_puntualidad || 0)" /></small>
            </div>
          </div>
          <p t-else="">Sin recorridos medidos en la selección.</p>
        </section>
        <section class="card">
          <h3>Incidencias pendientes (<t t-esc="d.pendingTotal" />)</h3>
          <div class="fleet_list" t-foreach="d.pending" t-as="i" t-key="i.id">
            <button class="btn btn-link p-0 text-start" t-on-click="()=&gt;this.selectTrip(i.recorrido_id[0])">
              <b t-esc="type(i.tipo)" /> · <t t-esc="stamp(i.timestamp)" />
            </button>
            <div class="lb" t-esc="i.descripcion" />
          </div>
          <p t-if="!d.pending.length">No hay incidencias pendientes.</p>
        </section>
      </div>
      <div class="g g2">
        <section class="card">
          <h3>Últimos recorridos</h3>
          <div class="fleet_list" t-foreach="d.recent" t-as="t" t-key="t.id">
            <button class="btn btn-link p-0 text-start" t-on-click="()=&gt;this.selectTrip(t.id)">
              <b t-esc="label(t.ruta_id)" /> · <t t-esc="stamp(t.fecha_inicio)" />
            </button>
            <div class="lb"><t t-esc="vehicleLabel(t.vehicle_id)" /> · <span t-att-class="badge(t.estado)" t-esc="status(t.estado)" /> · <t t-esc="origin(t)" /></div>
          </div>
          <p t-if="!d.recent.length">Sin recorridos en la selección.</p>
        </section>
      <section class="card">
        <div class="fleet_card_head"><h3>Mapa en vivo</h3><button type="button" class="btn s" t-on-click="()=&gt;this.setTab('monitoreo')">Abrir monitoreo</button></div>
        <iframe class="fleet_map_frame fleet_panel_map" title="Mapa en vivo del panel" src="/fleet_rutas/mapa/vivo?panel=1" />
      </section>

      </div>
    </t>
    <t t-if="state.tab==='monitoreo'">
      <div class="card fleet_monitor_card">
        <iframe class="fleet_monitor_frame" title="Monitoreo de vehículos en vivo" src="/fleet_rutas/mapa/vivo" />
      </div>
    </t>
    <t t-if="state.tab==='asignaciones' &amp;&amp; !state.loading">
      <TripAssignments trips="state.trips" routes="state.routes" vehicles="state.vehicles" stops="state.stops"
                       routeId="state.assignRouteId" reload.bind="reload" />
    </t>
    <t t-if="state.tab==='recorridos' &amp;&amp; !state.loading">
      <TripHistory trips="state.trips" routes="state.routes" vehicles="state.vehicles" stops="state.stops"
                   incidents="state.incidents" metrics="state.metrics" tripId="state.tripId" updated="state.updated"
                   onSelect.bind="selectTrip" reload.bind="reload" />
    </t>
    <t t-if="state.tab==='rutas'">
        <div class="fleet_routes_layout">
          <aside class="card fleet_routes_list">
            <h3>Rutas registradas</h3>
            <div class="fleet_route_actions">
              <button type="button" class="btn p uta-btn-primary fleet_route_new" t-on-click="openNewRoute">
                <i class="fa fa-plus" aria-hidden="true" /> Nueva
              </button>
              <button type="button" class="btn s" title="Importar ruta" aria-label="Importar ruta" t-on-click="openRouteImport">
                <i class="fa fa-upload" aria-hidden="true" />
              </button>
              <button type="button" class="btn s" title="Exportar la ruta seleccionada" aria-label="Exportar la ruta seleccionada"
                      t-att-disabled="!selectedRoute" t-on-click="exportRoute">
                <i class="fa fa-download" aria-hidden="true" />
              </button>
              <input t-ref="routeImportInput" class="fleet_route_import_input" type="file" accept=".json,application/json"
                     t-on-change="importRouteFile" />
            </div>
            <input type="search" class="fleet_route_search" placeholder="Buscar por nombre, origen o destino"
                   aria-label="Buscar rutas" t-model="state.routeSearch" />
            <div class="fleet_route_cards">
              <button t-foreach="listedRoutes" t-as="r" t-key="r.id"
                      t-att-class="'fleet_route_item'+(selectedRoute&amp;&amp;selectedRoute.id===r.id?' selected':'')"
                      t-on-click="()=&gt;this.selectRoute(r.id)">
                <b t-esc="r.name" />
                <span t-esc="(r.origen || '')+' - '+(r.destino || '')" />
                <span t-esc="(r.distancia_estimada_km || 0).toFixed(1)+' km'" />
                <span class="fleet_route_tags">
                  <span t-if="r.estado !== 'activa'" class="pill am" t-esc="routeState(r.estado)" />
                  <span t-att-class="r.publicada_app ? 'pill gn' : 'pill'" t-esc="r.publicada_app ? 'En la app' : 'No visible'" />
                </span>
              </button>
              <p t-if="!state.routes.length">Aún no hay rutas registradas.</p>
              <p t-elif="!listedRoutes.length">Ninguna ruta coincide.</p>
            </div>
          </aside>
          <section t-if="selectedRoute" class="fleet_routes_detail">
            <div class="card fleet_route_summary">
              <div class="fleet_route_summary_header">
                <h3 t-esc="selectedRoute.name" />
                <div class="fleet_route_summary_actions">
                  <button class="btn p fleet_route_program" t-on-click="()=&gt;this.assignRoute(selectedRoute.id)"
                          t-att-disabled="selectedRoute.estado !== 'activa'"
                          t-att-title="selectedRoute.estado === 'activa' ? 'Programar un recorrido de esta ruta' : 'Active la ruta para programar recorridos'">
                    <i class="fa fa-calendar-plus-o" /> Programar recorrido
                  </button>
                  <button class="btn s" t-on-click="openRoutePath">
                    <i class="fa fa-road" /> Trazado
                  </button>
                  <button class="btn s" t-on-click="openEditRoute">
                    <i class="fa fa-pencil" /> Editar ruta
                  </button>
                  <button class="btn s" t-on-click="openRouteForm" title="Datos generales, notas, seguidores y archivo">
                    <i class="fa fa-external-link" /> Abrir ficha
                  </button>
                </div>
              </div>
              <div class="fleet_route_settings">
                <label class="fleet_switch">
                  <input type="checkbox" role="switch" name="publicada" t-att-checked="selectedRoute.publicada_app" t-att-disabled="state.routeBusy"
                         t-on-change="(ev) =&gt; this.updateRoute({ publicada_app: ev.target.checked }, ev.target.checked ? 'La ruta ya se ve en la app.' : 'La ruta dejó de verse en la app.')" />
                  Visible en la app
                </label>
                <label>Estado
                  <select name="estado" t-att-disabled="state.routeBusy" t-on-change="(ev) =&gt; this.updateRoute({ estado: ev.target.value }, 'Estado actualizado.')">
                    <option t-foreach="['activa', 'mantenimiento', 'suspendida']" t-as="e" t-key="e" t-att-value="e" t-att-selected="selectedRoute.estado === e" t-esc="routeState(e)" />
                  </select>
                </label>
                <span t-if="state.routeMessage" t-att-class="state.routeError ? 'fleet_route_error' : 'lb'" t-att-role="state.routeError ? 'alert' : 'status'" t-esc="state.routeMessage" />
              </div>
              <div class="g g4">
                <div><span class="lb">Origen</span><b t-esc="selectedRoute.origen" /></div>
                <div><span class="lb">Destino</span><b t-esc="selectedRoute.destino" /></div>
                <div><span class="lb">Distancia estimada</span><b t-esc="(selectedRoute.distancia_estimada_km || 0).toFixed(1)+' km'" /></div>
                <div><span class="lb">Duración estimada</span><b t-esc="selectedRoute.duracion_estimada_min ? selectedRoute.duracion_estimada_min+' min' : 'Por configurar'" /></div>
              </div>
            </div>
            <div class="card">
              <h3>Puntos de control</h3>
              <div class="tw">
                <table class="uta-table">
                  <thead><tr><th>N.º</th><th>Nombre</th><th>Coordenadas</th><th>Desde la salida</th><th>Tolerancia</th><th>Radio</th></tr></thead>
                  <tbody>
                    <tr t-foreach="routeStops" t-as="p" t-key="p.id">
                      <td t-esc="p.secuencia" />
                      <td t-esc="p.name" />
                      <td t-esc="p.latitud.toFixed(6)+', '+p.longitud.toFixed(6)" />
                      <td t-esc="p.minutos_desde_salida ? '+'+p.minutos_desde_salida+' min' : 'Salida'" />
                      <td t-esc="p.tolerancia_min+' min'" />
                      <td t-esc="p.radio_proximidad_m+' m'" />
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
            <div class="card fleet_route_assignment">
              <h3>Recorridos programados</h3>
              <p t-if="!programmingForRoute(selectedRoute.id).length">Esta ruta aún no tiene recorridos programados.</p>
              <div t-foreach="programmingForRoute(selectedRoute.id)" t-as="t" t-key="t.id" class="g g3">
                <div><span class="lb">Vehículo</span><b t-esc="vehicleLabel(t.vehicle_id)" /></div>
                <div><span class="lb">Fecha</span><b t-esc="stamp(t.fecha_inicio)" /></div>
                <div><span class="lb">Estado</span><b t-esc="status(t.estado)" /></div>
              </div>
            </div>
          </section>
        </div>
    </t>
    <t t-if="state.tab==='cuentas'">
      <AppAccounts />
    </t>
    <t t-if="state.tab==='sync'">
      <p t-if="state.connectionError" class="fleet_notice is_error" role="alert" t-esc="state.connectionError" />
      <t t-if="state.connection">
        <t t-set="c" t-value="state.connection" />
        <div t-att-class="'fleet_connection ' + c.tone" role="status">
          <i t-att-class="'fa ' + (c.tone === 'bueno' ? 'fa-check-circle' : 'fa-exclamation-triangle')" aria-hidden="true" />
          <span t-esc="c.text" />
        </div>
        <div class="g g4">
          <div class="card">
            <div class="lb">Última posición por reenvío inmediato</div>
            <b t-esc="c.paths.reenvio.last ? stamp(c.paths.reenvio.last) : 'Sin registros'" />
            <div class="lb"><t t-esc="c.paths.reenvio.hour" /> en la última hora</div>
          </div>
          <div class="card">
            <div class="lb">Última por consulta cada minuto (respaldo)</div>
            <b t-esc="c.paths.consulta.last ? stamp(c.paths.consulta.last) : 'Sin registros'" />
            <div class="lb"><t t-esc="c.paths.consulta.hour" /> en la última hora</div>
          </div>
          <div class="card">
            <div class="lb">Vehículos que requieren atención</div>
            <b><t t-esc="c.attention.length" /> de <t t-esc="c.devices" /></b>
          </div>
          <div class="card">
            <div class="lb">Última sincronización</div>
            <b t-esc="latestSync?stamp(latestSync.fecha_inicio):'Sin registros'" />
            <div class="lb" t-if="latestSync" t-esc="latestSync.estado==='completado'?'Completada':latestSync.estado==='error'?'Con error':'Pendiente'" />
          </div>
        </div>
      </t>
      <p t-if="latestSync &amp;&amp; latestSync.error_mensaje" class="fleet_notice is_error" role="alert" t-esc="latestSync.error_mensaje" />
      <div class="card" t-if="state.connection">
        <div class="fleet_card_head">
          <h3>Vehículos que requieren atención</h3>
          <button class="btn p" t-att-disabled="state.syncBusy" t-on-click="triggerSync" t-esc="state.syncBusy?'Sincronizando…':'Sincronizar ahora'" />
        </div>
        <p t-if="state.syncMessage" role="status" t-esc="state.syncMessage" />
        <p t-if="!state.connection.attention.length">Todos los vehículos con seguimiento envían correctamente.</p>
        <div t-else="" class="tw">
          <table class="uta-table">
            <thead><tr><th>Vehículo</th><th>Identificador</th><th>Problema</th><th>Última posición</th><th>Precisión</th></tr></thead>
            <tbody>
              <tr t-foreach="state.connection.attention" t-as="v" t-key="v.id">
                <td t-esc="v.name" />
                <td t-esc="v.device || '—'" />
                <td><span class="pill am" t-esc="gpsProblem(v)" /></td>
                <td t-esc="v.last ? stamp(v.last) : 'Nunca'" />
                <td t-esc="v.accuracy ? v.accuracy + ' m' : '—'" />
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <div class="fleet_card_head">
          <h3>Traccar</h3>
          <a t-if="state.traccarUrl" class="btn s" t-att-href="state.traccarUrl" target="_blank" rel="noopener noreferrer">Abrir en otra pestaña</a>
        </div>
        <p class="lb">Inicie sesión con su cuenta de Traccar. Los dispositivos nuevos aparecen en Odoo al sincronizar, al llegar su primera posición o en un máximo de 5 minutos.</p>
        <p t-if="state.traccarError" class="fleet_notice is_error" role="alert" t-esc="state.traccarError" />
        <p t-elif="traccarBlocked" class="fleet_notice is_error" role="alert">El navegador bloquea Traccar por HTTP dentro de Odoo por HTTPS. Configure una URL HTTPS de Traccar en Ajustes.</p>
        <iframe t-elif="state.traccarUrl" class="fleet_map_frame fleet_traccar_frame" title="Traccar" t-att-src="state.traccarUrl" />
      </div>
    </t>
    <t t-if="state.tab === 'grafana'">
      <t t-if="GrafanaDashboard"><t t-component="GrafanaDashboard" t-props="grafanaProps" /></t>
      <p t-else="" role="alert">El módulo de reportes de Grafana no está disponible.</p>
    </t>
  </main>
</div>
`;
registry.category("actions").add("fleet_rutas.dashboard", FleetRutasDashboard);
