/* Traza bus: los datos llegan solo de los puntos de acceso autenticados de Odoo. */
(() => {
  'use strict';
  const L10 = window.AppLogic;
  const $ = id => document.getElementById(id);
  const VIEWS = ['account', 'shift', 'live', 'week', 'log', 'trip', 'home', 'explore', 'route', 'alerts', 'trips', 'reports'];
  const roles = new Set(document.querySelector('meta[name="roles"]').content.split(' '));
  const rider = roles.has('rider'), driver = roles.has('driver');
  const pending = document.querySelector('meta[name="password-pending"]').content === '1';
  const STATUS = { programado: 'Programada', en_curso: 'En recorrido', completado: 'Completada',
    con_incidencias: 'Con incidencias' };
  let state = null, view = 'home', previous = 'home', routeId = null, detail = null, track = null;
  let map = null, layers = null, fitted = false, filter = 'all', position = null;
  let installPrompt = null, sw = null, busy = false, historyBusy = false, historyOffset = 0;
  let seen = null;

  // Cualquier texto entra como nodo de texto.
  function node(tag, attrs, ...children) {
    const el = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([name, value]) => el.setAttribute(name, value));
    el.append(...children.filter(child => child !== null && child !== undefined && child !== false));
    return el;
  }
  const icon = name => node('i', { class: 'fa fa-' + name, 'aria-hidden': 'true' });
  const date = iso => (iso ? new Date(iso).toLocaleString('es-EC', { dateStyle: 'medium', timeStyle: 'short' }) : 'Sin registro');
  const now = () => Date.now();
  const message = text => { $('message').textContent = text; $('message').hidden = !text; };
  const csrf = () => document.querySelector('meta[name="csrf-token"]').content;

  async function api(path, options = {}) {
    const response = await fetch('/flota/api/' + path, { credentials: 'same-origin', cache: 'no-store', ...options });
    if (response.redirected || response.status === 401 || response.status === 403) {
      location.assign('/web/login?redirect=/flota/app');
      throw new Error('Vuelve a iniciar sesión para consultar tus rutas.');
    }
    if (!response.ok || !(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error('No pudimos completar la consulta. Inténtalo de nuevo.');
    }
    return response.json();
  }
  const post = (path, values) => api(path, { method: 'POST', body: new URLSearchParams({ csrf_token: csrf(), ...values }) });

  const route = id => state?.routes.find(r => r.id === id);
  const stopChoice = id => { const r = route(id); return r ? r.my_stop : undefined; };

  // ── Navegación ────────────────────────────────────────────────────────
  function show(name) {
    if (view === 'reports' && name !== 'reports') window.AppReports?.leave();
    if (name !== 'route') { routeId = null; detail = null; track = null; }
    view = name;
    VIEWS.forEach(v => { $(v).hidden = v !== name; });
    // El detalle de una ruta o de un recorrido deja marcada la pestaña desde la que se abrió.
    const tabs = { route: previous, trip: 'log' };
    const shown = tabs[name] || name;
    document.querySelectorAll('.bottom-nav button').forEach(b => {
      const active = b.dataset.view === shown;
      if (active) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
    message('');
    if (name === 'trips') loadHistory(true);
    if (name === 'shift' || name === 'live') { window.AppDriver.render(); refresh(); }
    if (name === 'log') window.AppHistory.load(true);
    if (name === 'week') window.AppWeek.load();
    if (name === 'reports') window.AppReports?.load();
    render();
    window.scrollTo(0, 0);
  }

  function openRoute(id) {
    if (view !== 'route') previous = view;
    routeId = id; detail = null; track = null; fitted = false;
    show('route');
    loadDetail();
  }

  // ── Tarjetas ──────────────────────────────────────────────────────────
  function routeBadge(r) {
    if (r.live) return node('span', { class: 'badge live' }, 'En recorrido');
    return r.followed ? node('span', { class: 'badge' }, 'Siguiendo') : null;
  }

  function routeCard(r, extra) {
    const card = node('button', { type: 'button', class: 'card', 'data-route': r.id },
      node('span', { class: 'card-head' }, node('strong', {}, r.name),
        routeBadge(r)),
      node('small', {}, r.origin + ' → ' + r.destination),
      extra || node('small', {}, r.live ? 'Bus en camino' : L10.departureText(r.next, now()) + ' · ' + r.stops.length + ' paradas'));
    card.addEventListener('click', () => openRoute(r.id));
    return card;
  }

  function summaryBox(summary) {
    return node('span', { class: 'summary ' + summary.tone }, node('b', {}, summary.title), node('span', {}, summary.detail));
  }

  function renderHome() {
    const followed = state.routes.filter(r => r.followed);
    if (!followed.length) {
      const go = node('button', { type: 'button' }, 'Explorar rutas');
      go.addEventListener('click', () => show('explore'));
      $('followed').replaceChildren(node('div', { class: 'empty' },
        node('p', {}, 'Aún no sigues ninguna ruta. Elige las que usas para ver cuándo llega tu bus.'), go));
      return;
    }
    $('followed').replaceChildren(...followed.map(r =>
      routeCard(r, summaryBox(L10.routeSummary(r, state.vehicles, now(), stopChoice(r.id))))));
  }

  function emptyNote() {
    if (!state.routes.length) return 'La universidad aún no ha publicado rutas.';
    return filter === 'live' ? 'No hay buses en recorrido ahora.' : 'Ninguna ruta coincide con la búsqueda.';
  }

  function renderExplore() {
    const query = $('search').value;
    let note = '', items;
    if (filter === 'near') {
      if (!position) {
        items = [];
        note = 'Buscando tu ubicación… Se usa solo en este teléfono; no se envía.';
      } else {
        items = L10.nearbyRoutes(L10.searchRoutes(state.routes, query), position).map(n =>
          routeCard(n.route, node('small', {}, 'Parada ' + n.stop.name + ' a ' + L10.metresText(n.metres) + ' en línea recta')));
        note = 'Ordenadas por la parada más cercana.';
      }
    } else {
      items = L10.searchRoutes(state.routes, query, filter === 'live').map(r => routeCard(r));
    }
    $('catalog').replaceChildren(...items);
    if (!items.length && !note) note = emptyNote();
    $('explore-note').textContent = note;
  }

  function renderAlerts() {
    const list = $('alerts-list');
    if (!state.incidents.length) {
      list.replaceChildren(node('p', { class: 'empty' }, state.routes.some(r => r.followed)
        ? 'Sin avisos vigentes en tus rutas.' : 'Sigue una ruta para recibir sus avisos.'));
      return;
    }
    list.replaceChildren(...state.incidents.map(i => {
      const card = node('button', { type: 'button', class: 'card alert ' + i.severity },
        node('span', { class: 'card-head' }, node('strong', {}, i.type), node('small', {}, L10.age(i.at, now()))),
        node('small', {}, i.route + (i.stop ? ' · Parada ' + i.stop : '')),
        node('small', {}, 'Salida de las ' + date(i.departure)));
      card.addEventListener('click', () => openRoute(i.route_id));
      return card;
    }));
  }

  // ── Detalle de ruta y mapa ────────────────────────────────────────────
  function initMap() {
    if (map) return true;
    if (!window.L) { $('map-note').textContent = 'No se pudo cargar el mapa. La información de la ruta sigue disponible.'; return false; }
    map = L.map('map').setView([-1.249, -78.617], 12);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    layers = L.layerGroup().addTo(map);
    return true;
  }

  function drawTrack() {
    const line = track.points.map(p => [p.lat, p.lng]);
    if (!line.length) return [];
    L.polyline(line, { color: '#0057ff', weight: 5 }).addTo(layers);
    L.circleMarker(line[0], { radius: 7, color: '#0e6027' }).bindPopup('Inicio').addTo(layers);
    L.circleMarker(line.at(-1), { radius: 7, color: '#385072' }).bindPopup('Último punto').addTo(layers);
    return line;
  }

  function drawBuses() {
    return (detail?.vehicles || []).filter(v => v.position).map(v => {
      L.marker([v.position.lat, v.position.lng], {
        icon: L.divIcon({ className: 'bus-marker', html: '', iconSize: [36, 36] }), zIndexOffset: 800, title: v.name,
      }).bindPopup(node('span', {}, v.name)).addTo(layers);
      return [v.position.lat, v.position.lng];
    });
  }

  function drawRoute(r) {
    const stops = r.stops.map(p => [p.lat, p.lng]);
    const path = detail && detail.path.length > 1 ? detail.path : stops;
    // Discontinua: la ruta aún no tiene trazado por calles.
    if (path.length > 1) L.polyline(path, { color: '#0057ff', weight: 4, dashArray: detail?.approximate ? '8 7' : null }).addTo(layers);
    r.stops.forEach((p, i) => L.marker([p.lat, p.lng], {
      icon: L.divIcon({ className: 'stop-marker', html: String(i + 1), iconSize: [26, 26] }), title: p.name,
    }).bindPopup(node('span', {}, p.name)).addTo(layers));
    return [...path, ...drawBuses()];
  }

  function drawMap(r) {
    if (!initMap()) return;
    map.invalidateSize();
    layers.clearLayers();
    let points = [];
    if (track) points = drawTrack();
    else if (r) points = drawRoute(r);
    if (!fitted && points.length) {
      map.fitBounds(L.latLngBounds(points), { padding: [30, 30], maxZoom: 16 });
      fitted = !!(detail || track);
    }
  }

  function stopRows(r, vehicle) {
    return r.stops.map((stop, i) => {
      const live = vehicle?.eta.stops.find(s => s.id === stop.id);
      let text = stop.offset ? 'A ' + stop.offset + ' min de la salida' : 'Salida', cls = '';
      if (live) {
        cls = live.state + (live.late ? ' late' : '');
        if (live.state === 'visitada') text = 'Pasó a las ' + L10.clock(live.arrived);
        else if (live.state === 'omitida') text = 'Sin registro de paso';
        else if (live.estimated) text = 'Llega ' + L10.minutesText(live.minutes) + ' · ' + L10.clock(live.estimated);
        else text = 'Programada ' + L10.clock(live.scheduled);
      }
      return node('li', { class: cls, 'data-stop': stop.id }, node('span', { class: 'number' }, String(i + 1)),
        node('span', {}, node('b', {}, stop.name), node('small', {}, text)), stopAction(r, stop));
    });
  }
  function stopAction(r, stop) {
    const mine = r.my_stop === stop.id;
    const button = node('button', { type: 'button', class: mine ? 'stop-pick mine' : 'stop-pick', 'aria-pressed': String(mine) },
      mine ? '★ Mi parada' : 'Elegir');
    button.setAttribute('aria-label', (mine ? 'Es mi parada: ' : 'Elegir como mi parada: ') + stop.name);
    button.addEventListener('click', () => { button.blur(); saveStop(r, mine ? null : stop.id); });
    return button;
  }

  async function saveStop(r, stopId) {
    const values = { route_id: r.id, stop_id: stopId || '', notify: $('notify').checked ? '1' : '0', minutes: $('minutes').value };
    if (stopId && !r.my_stop) Object.assign(values, { notify: '1', minutes: '5' });
    try {
      await post('stop', values);
      r.my_stop = stopId; r.notify = values.notify === '1'; r.notify_minutes = Number(values.minutes);
      if (stopId) r.followed = true;
      renderRoute();
      message(stopId ? 'Guardado. Verás en Inicio cuándo llega el bus a tu parada.' : 'Quitaste tu parada.');
      refresh();
    } catch (error) { message(error.message); }
  }

  function renderMyStop(r) {
    const stop = r.stops.find(s => s.id === r.my_stop);
    $('my-stop').hidden = !stop;
    if (!stop) return;
    $('my-stop-name').textContent = 'Tu parada: ' + stop.name;
    // No se pisa un control que la persona está usando.
    if (!$('my-stop').contains(document.activeElement)) {
      $('notify').checked = r.notify;
      $('minutes').value = String(r.notify_minutes);
    }
    $('notify-help').hidden = !r.notify || $('notifications').hidden;
  }

  function renderRoute() {
    if (track) {
      $('route-title').textContent = track.route;
      $('route-ends').textContent = track.points.length
        ? date(track.points[0].at) + ' a ' + L10.clock(track.points[track.points.length - 1].at) : 'Sin posiciones registradas';
      $('follow').hidden = true;
      $('route-extra').hidden = true;
      $('my-stop').hidden = true;
      $('route-live').replaceChildren();
      $('map-note').textContent = 'Trazado GPS de este viaje.';
      drawMap();
      return;
    }
    const r = route(routeId);
    if (!r) { show('explore'); message('La ruta ya no está disponible.'); return; }
    $('route-title').textContent = r.name;
    $('route-ends').textContent = r.origin + ' → ' + r.destination + ' · ' + r.duration + ' min';
    $('follow').hidden = false;
    $('follow').textContent = r.followed ? 'Siguiendo ✓' : 'Seguir';
    $('follow').setAttribute('aria-pressed', String(r.followed));
    $('route-extra').hidden = false;
    const vehicles = detail ? detail.vehicles : [];
    $('route-live').replaceChildren(...(vehicles.length ? vehicles : [null]).map(v => {
      const box = summaryBox(L10.routeSummary(r, v ? [v] : [], now(), r.my_stop));
      if (v) {
        box.append(node('span', {}, 'Bus ' + v.name + (v.simulated ? ' (datos simulados)' : '') +
          (v.position ? ' · señal ' + L10.age(v.position.at, now()) : '')));
      }
      return box;
    }));
    $('map-note').textContent = detail?.approximate ? 'Recorrido aproximado: líneas rectas entre paradas.' : '';
    $('schedule').replaceChildren(...(detail?.schedule.length ? detail.schedule.map(s => node('li', {},
      node('span', {}, node('b', {}, L10.clock(s.start)), ' · Bus ' + s.vehicle),
      node('span', { class: 'badge' + (s.status === 'en_curso' ? ' live' : '') }, STATUS[s.status] || s.status)))
      : [node('li', {}, detail ? 'No hay salidas programadas para hoy.' : 'Cargando salidas…')]));
    if (!$('stops').contains(document.activeElement)) $('stops').replaceChildren(...stopRows(r, vehicles[0]));
    renderMyStop(r);
    drawMap(r);
  }

  async function loadDetail() {
    const id = routeId;
    if (!id || track) return;
    try {
      const data = await api('route/' + id);
      if (id !== routeId) return;
      detail = data;
      if (view === 'route') renderRoute();
    } catch (error) { message(error.message); }
  }

  function render() {
    if (!state) return;
    $('alert-count').textContent = state.incidents.length;
    $('alert-count').hidden = !state.incidents.length;
    if (view === 'home') renderHome();
    if (view === 'explore') renderExplore();
    if (view === 'alerts') renderAlerts();
    if (view === 'route') renderRoute();
  }

  async function refresh() {
    // El historial del conductor se consulta al abrirlo: no se redibuja mientras escribe.
    if (pending || busy || document.hidden || view === 'week' || view === 'log' || view === 'trip') return;
    busy = true;
    try {
      if (view === 'reports') { await window.AppReports.load(); return; }
      if (view === 'shift' || view === 'live') {
        await window.AppDriver.load();
        $('connection').textContent = 'Actualizado ' + L10.clock(new Date().toISOString());
        $('connection').classList.remove('offline');
        return;
      }
      state = await api('state');
      $('greeting').textContent = 'Hola, ' + state.user;
      $('connection').textContent = 'Actualizado ' + L10.clock(state.server_time);
      $('connection').classList.remove('offline');
      const fresh = seen ? state.incidents.filter(i => !seen.has(i.id)) : [];
      seen = new Set(state.incidents.map(i => i.id));
      if (view === 'route') await loadDetail();
      render();
      if (fresh.length) message(fresh[0].type + ' en ' + fresh[0].route + '. Revisa Avisos.');
      if (!state.push_key) $('push-status').textContent = 'Los avisos aparecen aquí. La universidad aún no activó las notificaciones.';
    } catch {
      $('connection').textContent = 'Sin conexión. Los datos pueden estar desactualizados.';
      $('connection').classList.add('offline');
    } finally { busy = false; }
  }

  // ── Viajes recientes ──────────────────────────────────────────────────
  async function loadHistory(reset) {
    if (historyBusy) return;
    historyBusy = true; $('more').disabled = true;
    if (reset) { historyOffset = 0; $('history-list').replaceChildren(); }
    try {
      const result = await api('history?offset=' + historyOffset);
      if (!historyOffset && !result.items.length) {
        $('history-list').append(node('p', { class: 'empty' }, 'No hay viajes recientes en tus rutas.'));
      }
      result.items.forEach(trip => {
        const card = node('button', { type: 'button', class: 'card' },
          node('span', { class: 'card-head' }, node('strong', {}, trip.route),
            node('span', { class: 'badge' + (trip.status === 'en_curso' ? ' live' : '') }, STATUS[trip.status] || trip.status)),
          node('small', {}, date(trip.date)),
          node('small', {}, 'Bus ' + trip.vehicle + (trip.distance === null ? '' : ' · ' + trip.distance.toFixed(1) + ' km') +
            ' · ' + trip.incidents + (trip.incidents === 1 ? ' incidencia' : ' incidencias')));
        card.addEventListener('click', async () => {
          card.disabled = true;
          try {
            const data = await api('history/' + trip.id);
            previous = 'trips'; routeId = trip.route_id; track = data; detail = null; fitted = false;
            view = 'route';
            VIEWS.forEach(v => { $(v).hidden = v !== 'route'; });
            renderRoute();
          } catch (error) { message(error.message); } finally { card.disabled = false; }
        });
        $('history-list').append(card);
      });
      historyOffset += result.items.length; $('more').hidden = !result.more;
    } catch (error) { message(error.message); } finally { historyBusy = false; $('more').disabled = false; }
  }

  // ── Notificaciones ────────────────────────────────────────────────────
  function showSubscribed(active) {
    $('notifications').hidden = active;
    $('disable-notifications').hidden = !active;
    if (active) $('push-status').textContent = 'Notificaciones activadas en este dispositivo.';
  }
  const storeSubscription = (subscription, remove) => post('push', {
    subscription: JSON.stringify(subscription.toJSON()), ...(remove ? { remove: '1' } : {}),
  });
  function decodeKey(value) {
    const raw = atob(value.replaceAll('-', '+').replaceAll('_', '/') + '='.repeat((4 - value.length % 4) % 4));
    return Uint8Array.from(raw, char => char.codePointAt(0));
  }
  $('notifications').addEventListener('click', async () => {
    const button = $('notifications'); button.disabled = true;
    try {
      if (!window.isSecureContext || !('PushManager' in window) || !('Notification' in window)) {
        throw new Error('Este navegador necesita HTTPS y soporte de notificaciones. En iPhone instala primero la app.');
      }
      if (!state?.push_key) throw new Error('La universidad aún no activó las notificaciones.');
      if (await Notification.requestPermission() !== 'granted') throw new Error('Permiso no concedido. Puedes cambiarlo en los ajustes del navegador.');
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription() ||
        await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: decodeKey(state.push_key) });
      await storeSubscription(subscription);
      showSubscribed(true);
    } catch (error) { message(error.message); } finally { button.disabled = false; }
  });
  $('disable-notifications').addEventListener('click', async () => {
    try {
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription();
      if (subscription) { await storeSubscription(subscription, true); await subscription.unsubscribe(); }
      showSubscribed(false);
      $('push-status').textContent = 'Notificaciones desactivadas en este dispositivo.';
    } catch (error) { message(error.message); }
  });
  $('logout').addEventListener('click', async event => {
    event.preventDefault();
    try {
      if (sw) {
        const subscription = await sw.pushManager.getSubscription();
        if (subscription) { await storeSubscription(subscription, true); await subscription.unsubscribe(); }
      }
      location.assign('/web/session/logout?redirect=/web/login');
    } catch (_) { message('No se pudo desactivar este dispositivo. Reintenta salir cuando recuperes la conexión.'); }
  });

  // ── Eventos ───────────────────────────────────────────────────────────
  document.querySelectorAll('.bottom-nav button').forEach(b => b.addEventListener('click', () => show(b.dataset.view)));
  $('back').addEventListener('click', () => show(previous));
  $('follow').addEventListener('click', async () => {
    const r = route(routeId);
    if (!r) return;
    $('follow').disabled = true;
    try {
      const result = await post('follow', { route_id: r.id, follow: r.followed ? '0' : '1' });
      r.followed = result.followed;
      if (!result.followed) r.my_stop = null;
      renderRoute();
      message(result.followed ? 'Ahora sigues esta ruta: verás su bus en Inicio y sus avisos.' : 'Dejaste de seguir esta ruta.');
      refresh();
    } catch (error) { message(error.message); } finally { $('follow').disabled = false; }
  });
  ['notify', 'minutes'].forEach(id => $(id).addEventListener('change', () => {
    const r = route(routeId);
    if (r?.my_stop) saveStop(r, r.my_stop);
  }));
  $('clear-stop').addEventListener('click', () => { const r = route(routeId); if (r) saveStop(r, null); });
  $('my-stop').addEventListener('submit', event => event.preventDefault());
  $('search').addEventListener('input', () => state && renderExplore());
  document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => {
    filter = button.dataset.filter;
    document.querySelectorAll('[data-filter]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    if (filter === 'near' && !position) {
      if (!navigator.geolocation) { message('Este dispositivo no permite conocer tu ubicación.'); return; }
      navigator.geolocation.getCurrentPosition(
        result => { position = { lat: result.coords.latitude, lng: result.coords.longitude }; render(); },
        () => message('No se pudo obtener tu ubicación. Revisa el permiso o busca por nombre.'),
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    }
    if (state) renderExplore();
  }));
  $('more').addEventListener('click', () => loadHistory(false));
  window.addEventListener('beforeinstallprompt', event => { event.preventDefault(); installPrompt = event; $('install').hidden = false; });
  $('install').addEventListener('click', async () => {
    if (installPrompt) { await installPrompt.prompt(); installPrompt = null; $('install').hidden = true; }
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  window.addEventListener('online', refresh);
  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('/flota/sw.js', { scope: '/flota/' }).then(async registration => {
      sw = registration;
      if ('PushManager' in window) showSubscribed(!!(await registration.pushManager.getSubscription()));
    }).catch(() => message('No se pudo preparar la instalación. Las rutas siguen disponibles en el navegador.'));
  }
  window.AppShell = { $, node, icon, api, post, message, show, view: () => view };
  $('password-form').addEventListener('submit', async event => {
    event.preventDefault();
    if ($('new-password').value !== $('repeat-password').value) { message('Las contraseñas nuevas no coinciden.'); return; }
    $('save-password').disabled = true;
    try {
      const result = await post('password', { current: $('current-password').value, new: $('new-password').value });
      if (result.ok) location.replace('/flota/app'); else message(result.message);
    } catch (error) { message(error.message); } finally { $('save-password').disabled = false; }
  });
  document.querySelectorAll('[data-role]').forEach(b => { b.hidden = !roles.has(b.dataset.role); });
  // Los módulos del conductor se cargan después: la primera lectura espera a que estén.
  document.addEventListener('DOMContentLoaded', () => {
    if (pending) {
      document.querySelector('.bottom-nav').hidden = true;
      $('connection').hidden = true;
      view = 'account';
      VIEWS.forEach(v => { $(v).hidden = v !== 'account'; });
      return;
    }
    if (driver && location.hash === '#reports') show('reports');
    else if (driver && (!rider || location.hash !== '#alerts')) show('shift');
    else if (location.hash === '#alerts') show('alerts');
    refresh();
    setInterval(refresh, 5000);
  });
})();
