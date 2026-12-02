/* Monitoreo en vivo: lista filtrable, mapa y detalle del vehículo seleccionado. */
(function () {
  'use strict';
  const L10N = 'es-EC';
  const Logic = window.MonitorLogic;
  const $ = id => document.getElementById(id);
  const panel = new URLSearchParams(location.search).has('panel');
  document.body.classList.toggle('panel', panel);

  // Todo texto llega a la página como nodo de texto: nombres y descripciones los escriben usuarios.
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([name, value]) => node.setAttribute(name, value));
    node.append(...children.filter(child => child !== null && child !== undefined));
    return node;
  }
  const escapeHtml = value => el('div', {}, String(value == null ? '' : value)).innerHTML;
  const primary = getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() || '#714b67';
  const colorOf = v => (/^#[0-9a-f]{6}$/i.test(v.marker_color || '') ? v.marker_color : primary);

  const map = L.map('map').setView([-1.249, -78.617], 13);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map);
  const tripLayers = L.layerGroup().addTo(map);
  const previewLayer = L.layerGroup().addTo(map);
  const markers = {};
  let vehicles = [];
  let selected = null;
  let filter = 'todos';
  let fitted = false;

  const current = () => vehicles.find(v => v.id === selected);

  function renderList() {
    const now = Date.now();
    const totals = Logic.counts(vehicles, now);
    document.querySelectorAll('#filters button').forEach(button => {
      button.querySelector('b').textContent = totals[button.dataset.filter];
      button.setAttribute('aria-pressed', String(button.dataset.filter === filter));
    });
    const items = Logic.visibleVehicles(vehicles, $('search').value, filter, now);
    const focused = document.activeElement && document.activeElement.dataset.vehicle;
    $('vehicles').replaceChildren(...items.map(({ vehicle, state }) => {
      const button = el('button', { type: 'button', 'data-vehicle': vehicle.id, 'aria-current': String(vehicle.id === selected) },
        el('span', { class: 'row' }, el('b', {}, vehicle.plate || vehicle.name),
          el('span', { class: 'badge ' + state.tone }, state.label)),
        el('span', {}, vehicle.active_trip ? vehicle.active_trip.ruta_name : 'Sin recorrido activo'),
        el('span', { class: 'muted' }, 'Señal ' + Logic.ago(vehicle.last_update, now) + ' · ' + Number(vehicle.speed).toFixed(1) + ' km/h'));
      button.addEventListener('click', () => select(vehicle.id, true));
      return el('li', {}, button);
    }));
    if (focused) {
      const again = $('vehicles').querySelector('[data-vehicle="' + focused + '"]');
      if (again) again.focus({ preventScroll: true });
    }
    $('empty').hidden = items.length > 0;
    $('empty').textContent = vehicles.length ? 'Ningún vehículo coincide con el filtro.' : 'No hay vehículos con seguimiento GPS activado.';
  }

  function renderDetail() {
    const vehicle = current();
    $('detail').hidden = !vehicle || panel;
    if (!vehicle) return;
    const now = Date.now();
    const state = Logic.vehicleState(vehicle, now);
    const trip = vehicle.active_trip;
    const when = vehicle.last_update
      ? new Date(vehicle.last_update.replace(' ', 'T') + 'Z').toLocaleString(L10N) : 'Sin posiciones';
    const pairs = [['Matrícula', vehicle.plate || '—'], ['Última señal', Logic.ago(vehicle.last_update, now)],
      ['Fecha', when], ['Velocidad', Number(vehicle.speed).toFixed(1) + ' km/h'], ['Dispositivo', vehicle.unique_id || '—']];
    const parts = [el('h2', {}, vehicle.name), el('span', { class: 'badge ' + state.tone }, state.label),
      el('dl', {}, ...pairs.flatMap(([name, value]) => [el('dt', {}, name), el('dd', {}, value)]))];
    if (trip) {
      const rate = Logic.sendingRate(trip.samples);
      if (rate && rate.slow) {
        parts.push(el('p', { class: 'warning', role: 'status' }, 'El teléfono envía una posición cada ' + rate.seconds +
          ' s. Pueden faltar detalles del recorrido: revise la ubicación y el ahorro de batería en Traccar Client.'));
      }
      const control = Logic.checkpoints(trip);
      const words = { visited: 'visitado', next: 'siguiente', missed: 'sin visitar', pending: 'pendiente' };
      parts.push(el('h3', {}, trip.ruta_name + (trip.simulated ? ' (simulado)' : '')),
        el('p', { class: 'muted' }, 'Puntos de control: ' + control.visited + ' de ' + control.total + ' visitados'),
        el('ol', { class: 'controls' }, ...control.items.map(item => el('li', { class: item.state, title: item.name },
          (item.state === 'visited' ? '✓ ' : '') + item.number + '. ' + item.name + ' · ' + words[item.state]))),
        el('h3', {}, 'Incidencias pendientes: ' + trip.pending_incidents));
      if (trip.incidents.length) {
        parts.push(el('ul', { class: 'incidents' },
          ...trip.incidents.slice(0, 4).map(i => el('li', {}, el('b', {}, i.type), ' ' + i.text))));
      }
      parts.push(el('a', { class: 'link', target: '_top', href: '/web#model=fleet.recorrido&view_type=form&id=' + trip.id }, 'Abrir ficha del recorrido'));
    } else {
      parts.push(el('p', { class: 'muted' }, 'Sin recorrido activo'));
    }
    $('info').replaceChildren(...parts);
    // Con un recorrido en curso no se puede cambiar la ruta.
    $('assign').hidden = !!trip;
  }

  function busIcon(vehicle) {
    const state = Logic.vehicleState(vehicle, Date.now());
    const classes = 'bus' + (state.signal ? '' : ' stale') + (vehicle.id === selected ? ' selected' : '');
    return L.divIcon({ className: '', iconSize: [30, 30], iconAnchor: [15, 15],
      html: '<div class="' + classes + '" style="background:' + colorOf(vehicle) + '"></div>' });
  }

  function renderMap() {
    tripLayers.clearLayers();
    const chosen = current();
    // La selección limita las capas de recorridos, aunque el vehículo esté disponible.
    const shown = (chosen ? [chosen] : vehicles).filter(v => v.active_trip);
    shown.forEach(({ active_trip: trip }) => {
      if (trip.trail.length > 1) L.polyline(trip.trail, { color: primary, weight: 6 }).addTo(tripLayers);
      if (trip.path.length > 1) L.polyline(trip.path, { color: '#303030', weight: 2.5, dashArray: '10 8' }).addTo(tripLayers);
      trip.stops.forEach((s, i) => L.circleMarker([s.lat, s.lng],
        { radius: 7, weight: 2, color: s.visited ? '#0e6027' : '#303030', fillColor: s.visited ? '#8fd3a8' : '#fff', fillOpacity: 1 })
        .bindTooltip(escapeHtml((i + 1) + '. ' + s.name + (s.visited ? ' (visitado)' : ''))).addTo(tripLayers));
      trip.incidents.forEach(inc => L.marker([inc.lat, inc.lng],
        { icon: L.divIcon({ className: '', iconSize: [18, 18], iconAnchor: [9, 9], html: '<span class="incident-marker">!</span>' }) })
        .bindPopup('<b>' + escapeHtml(inc.type) + '</b><br>' + escapeHtml(inc.text)).addTo(tripLayers));
    });
    const seen = new Set();
    vehicles.forEach(vehicle => {
      const point = [Number(vehicle.latitude), Number(vehicle.longitude)];
      if (!point[0] || !point[1]) return;
      seen.add(vehicle.id);
      if (!markers[vehicle.id]) {
        markers[vehicle.id] = L.marker(point, { zIndexOffset: 500, title: vehicle.name }).addTo(map);
        markers[vehicle.id].on('click', () => select(vehicle.id, false));
        if (panel) markers[vehicle.id].bindPopup(escapeHtml(vehicle.name));
      }
      markers[vehicle.id].setLatLng(point).setIcon(busIcon(vehicle));
    });
    Object.keys(markers).filter(id => !seen.has(Number(id))).forEach(id => { markers[id].remove(); delete markers[id]; });
  }

  function fitAll() {
    const points = vehicles.flatMap(v => (v.active_trip ? [...v.active_trip.path, ...v.active_trip.trail] : []));
    if (!points.length) {
      vehicles.forEach(v => { if (v.latitude && v.longitude) points.push([v.latitude, v.longitude]); });
    }
    if (points.length && map.getContainer().clientWidth) {
      map.fitBounds(L.latLngBounds(points).pad(0.15), { maxZoom: 16 });
      fitted = true;
    }
  }

  function clearPreview() {
    previewLayer.clearLayers();
    $('preview').replaceChildren();
    $('route').value = '';
  }

  function say(text, isError) {
    $('message').textContent = text;
    $('message').classList.toggle('error', !!isError);
  }

  function select(id, move) {
    if (id !== selected) { clearPreview(); say(''); }
    selected = id;
    const vehicle = current();
    renderList();
    renderDetail();
    renderMap();
    if (!move || !vehicle) return;
    frame(vehicle.active_trip ? [...vehicle.active_trip.path, ...vehicle.active_trip.trail] : [], vehicle);
  }

  // Vista previa de la ruta elegida, antes de asignarla. No se guarda nada.
  function previewRoute() {
    previewLayer.clearLayers();
    $('preview').replaceChildren();
    const vehicle = current();
    const route = DATOS.rutas.find(r => r.id === Number($('route').value));
    if (!route || !vehicle) return;
    if (route.path.length > 1) {
      L.polyline(route.path, { color: '#7c3aed', weight: 6, opacity: .75, dashArray: route.approximate ? '10 8' : null }).addTo(previewLayer);
    }
    route.stops.forEach((s, i) => L.circleMarker([s.lat, s.lng], { radius: 7, color: '#5b21b6', fillColor: '#fff', fillOpacity: 1 })
      .bindTooltip(escapeHtml((i + 1) + '. ' + s.name)).addTo(previewLayer));
    const lines = [route.distance.toFixed(2) + ' km · ' + route.stops.length + ' paradas'];
    if (vehicle.latitude && vehicle.longitude && route.stops.length) {
      const metres = map.distance([vehicle.latitude, vehicle.longitude], [route.stops[0].lat, route.stops[0].lng]);
      lines.push('Vehículo a ' + (metres < 1000 ? Math.round(metres) + ' m' : (metres / 1000).toFixed(1) + ' km') + ' en línea recta del inicio');
    }
    if (!route.stops.length) lines.push('Esta ruta no tiene paradas.');
    $('preview').replaceChildren(...lines.map(line => el('div', {}, line)));
    if (route.approximate) {
      $('preview').append(el('div', {}, 'Trazado aproximado (rectas entre paradas). ',
        el('a', { href: '/fleet_rutas/trazado/' + route.id, target: '_top' }, 'Crear trazado')));
    }
    frame(route.path.length ? route.path : route.stops.map(s => [s.lat, s.lng]), vehicle);
  }

  // Se encuadra la ruta; el vehículo solo si está cerca, para que la ruta no quede diminuta.
  function frame(points, vehicle) {
    const position = vehicle.latitude && vehicle.longitude ? [vehicle.latitude, vehicle.longitude] : null;
    if (!points.length && !position) return;
    const bounds = L.latLngBounds(points.length ? points : [position]);
    if (position && map.distance(position, bounds.getCenter()) < 5000) bounds.extend(position);
    fit(bounds);
  }

  // En pantallas anchas el detalle tapa la parte derecha del mapa.
  function fit(bounds) {
    const covered = window.innerWidth > 760 ? 320 : 20;
    map.fitBounds(bounds, { maxZoom: 16, paddingTopLeft: [20, 20], paddingBottomRight: [covered, 40] });
  }

  let assigning = false;
  async function assignRoute(start) {
    const vehicle = current();
    const routeId = Number($('route').value);
    if (assigning || !vehicle) return;
    if (!routeId) { say('Elija una ruta.', true); $('route').focus(); return; }
    assigning = true;
    document.querySelectorAll('#assign button').forEach(b => { b.disabled = true; });
    try {
      const response = await fetch('/fleet_rutas/asignar_ruta?csrf_token=' + encodeURIComponent(DATOS.csrf), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ vehicle_id: vehicle.id, route_id: routeId, start }),
      });
      const data = await response.json();
      if (!response.ok) { say(data.message || 'No se pudo asignar la ruta.', true); return; }
      clearPreview();
      say(start ? 'Ruta asignada e iniciada.' : 'Ruta asignada. Quedó programada.');
      await refresh();
    } catch (e) {
      say('No se pudo asignar la ruta.', true);
    } finally {
      assigning = false;
      document.querySelectorAll('#assign button').forEach(b => { b.disabled = false; });
    }
  }

  async function refresh() {
    try {
      const response = await fetch('/fleet_rutas/vehiculos_vivos');
      if (!response.ok) throw new Error(response.status);
      vehicles = (await response.json()).vehicles;
      $('offline').hidden = true;
    } catch (e) {
      $('offline').hidden = false;
      return;
    }
    if (selected && !current()) {
      selected = null;
      clearPreview();
    } else if (current()?.active_trip && $('route').value) {
      clearPreview();
    }
    renderList();
    renderDetail();
    renderMap();
    if (!fitted) fitAll();
  }

  $('route').append(el('option', { value: '' }, 'Elegir ruta…'),
    ...DATOS.rutas.map(r => el('option', { value: r.id }, r.name)));
  $('route').addEventListener('change', previewRoute);
  $('assign').addEventListener('submit', event => event.preventDefault());
  document.querySelectorAll('#assign button').forEach(button =>
    button.addEventListener('click', () => assignRoute(button.dataset.start === 'true')));
  document.querySelectorAll('#filters button').forEach(button =>
    button.addEventListener('click', () => { filter = button.dataset.filter; renderList(); }));
  $('search').addEventListener('input', renderList);
  function closeDetail() { selected = null; clearPreview(); say(''); renderList(); renderDetail(); renderMap(); }
  $('close').addEventListener('click', closeDetail);
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && selected) closeDetail(); });
  // Un marco cargado oculto no tiene tamaño: se encuadra cuando aparece.
  new ResizeObserver(() => { map.invalidateSize(); if (!fitted) fitAll(); }).observe(map.getContainer());

  refresh();
  setInterval(refresh, 5000);
})();
