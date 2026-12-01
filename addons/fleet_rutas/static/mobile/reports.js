/* Personal statistics. No Grafana credentials, raw SQL or private reports are cached. */
(() => {
  'use strict';
  const M = window.AppShell, { $, node } = M;
  const STATUS = { en_curso: 'En recorrido', completado: 'Completado', con_incidencias: 'Con incidencias' };
  let data = null, loading = false, grafanaBusy = false, grafanaAt = 0;
  let map = null, layers = null, own = null, watch = null, fitKey = '';
  let tripId = null, tripData = null, tripRequest = 0, tripError = '', mapOptionsKey = '';
  let chartKey = '', historyKey = '';
  const date = value => new Date(value).toLocaleString('es-EC', { dateStyle: 'short', timeStyle: 'short' });
  const value = (n, unit = '') => n === null || n === undefined ? 'Sin muestra' :
    Number(n).toLocaleString('es-EC', { maximumFractionDigits: 1 }) + unit;

  function kpis(target, pairs) {
    $(target).replaceChildren(...pairs.map(([label, text]) => node('div', { class: 'report-kpi' },
      node('small', {}, label), node('strong', {}, String(text)))));
  }

  function chart(title, items, note) {
    const card = node('article', { class: 'notice-card report-chart' }, node('h3', {}, title));
    const max = Math.max(1, ...items.map(i => i[1]));
    if (!items.length) card.append(node('p', { class: 'muted' }, 'Sin datos en el período.'));
    items.forEach(([label, count]) => {
      const meter = node('meter', { min: '0', max: String(max), value: String(count),
        'aria-label': label + ': ' + count });
      card.append(node('div', { class: 'report-bar' }, node('span', {}, label), meter, node('b', {}, String(count))));
    });
    if (note) card.append(node('p', { class: 'muted' }, note));
    return card;
  }

  function punctuality(k) {
    const items = [['Dentro de tolerancia', k.on_time, '#0057ff'],
      ['Fuera de tolerancia', k.stops_visited - k.on_time, '#c65d09'],
      ['Sin visita registrada', k.stops_total - k.stops_visited, '#8793a5']];
    const first = k.stops_total ? 100 * k.on_time / k.stops_total : 0;
    const second = k.stops_total ? 100 * k.stops_visited / k.stops_total : 0;
    const description = items.map(([label, n]) => label + ': ' + n).join('. ');
    const ring = node('div', { class: 'report-donut', role: 'img', 'aria-label': 'Puntualidad. ' + description,
      style: 'background:conic-gradient(#0057ff 0% ' + first + '%,#c65d09 ' + first + '% ' + second + '%,#8793a5 ' + second + '% 100%)' },
    node('div', { class: 'report-donut-hole' }, node('strong', {}, value(k.punctuality_pct, '%')),
      node('small', {}, k.stops_total ? 'puntuales' : 'Sin paradas registradas')));
    const legend = node('ul', { class: 'report-legend' }, ...items.map(([label, n, color]) =>
      node('li', {}, node('span', { class: 'report-key', style: 'background:' + color }),
        node('span', {}, label), node('b', {}, n + (k.stops_total ? ' · ' + value(100*n/k.stops_total, '%') : '')))));
    return node('article', { class: 'notice-card report-chart', 'data-chart': 'punctuality' },
      node('h3', {}, 'Puntualidad de paradas'), ring, legend,
      node('p', { class: 'muted' }, 'Sobre todas las paradas registradas de recorridos completados, incluidas las omisiones.'));
  }

  function completion(k) {
    const card = node('article', { class: 'notice-card report-chart', 'data-chart': 'completion' },
      node('h3', {}, 'Cumplimiento de paradas'), node('strong', { class: 'report-percentage' }, value(k.stops_pct, '%')));
    if (k.stops_total) {
      card.append(node('progress', { class: 'report-progress', max: '100', value: String(k.stops_pct),
        'aria-label': 'Paradas cumplidas: ' + value(k.stops_pct, '%') }),
      node('p', {}, k.stops_visited + ' de ' + k.stops_total + ' paradas visitadas'),
      node('p', { class: 'muted' }, (k.stops_total-k.stops_visited) + ' sin visita registrada. Solo recorridos completados.'));
    } else card.append(node('p', { class: 'muted' }, 'Sin paradas registradas en recorridos completados.'));
    return card;
  }

  function svg(tag, attrs, text) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(attrs || {}).forEach(([key, v]) => el.setAttribute(key, v));
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function durationChart() {
    const rows = (data.durations || []).filter(t => Number.isFinite(t.duration) && t.duration >= 0)
      .sort((a, b) => Date.parse(a.date) - Date.parse(b.date) || a.id-b.id);
    const card = node('article', { class: 'notice-card report-chart report-chart-wide', 'data-chart': 'duration' },
      node('h3', {}, 'Duración de viajes · línea temporal'));
    if (!rows.length) {
      card.append(node('p', { class: 'muted' }, 'Sin viajes completados con horas de inicio y fin registradas.'));
      return card;
    }
    const graph = svg('svg', { viewBox: '0 0 480 240', class: 'report-timeline', role: 'img',
      'aria-label': 'Duración en minutos por fecha de inicio real. ' + rows.length + ' viajes completados.' });
    const start = Date.parse(rows[0].date), end = Date.parse(rows[rows.length-1].date);
    const maximum = Math.max(1, Math.ceil(Math.max(...rows.map(t => t.duration))*1.15));
    const x = t => end === start ? 259 : 48 + 422*(Date.parse(t.date)-start)/(end-start);
    const y = t => 198 - 162*t.duration/maximum;
    [0, maximum/2, maximum].forEach(n => {
      const yy = 198 - 162*n/maximum;
      graph.append(svg('line', { x1: 48, x2: 470, y1: yy, y2: yy, stroke: '#d9e0ea' }),
        svg('text', { x: 40, y: yy+4, 'text-anchor': 'end', class: 'report-axis' }, value(n)));
    });
    graph.append(svg('text', { x: 48, y: 18, class: 'report-axis' }, 'Minutos'));
    if (rows.length > 1) graph.append(svg('polyline', { points: rows.map(t => x(t)+','+y(t)).join(' '),
      fill: 'none', stroke: '#0057ff', 'stroke-width': '2.5', 'stroke-linejoin': 'round' }));
    rows.forEach(t => {
      const point = svg('circle', { cx: x(t), cy: y(t), r: 4, fill: '#0057ff' });
      point.append(svg('title', {}, t.route + ' · ' + date(t.date) + ' · ' + value(t.duration, ' min')));
      graph.append(point);
    });
    const shortDate = v => new Date(v).toLocaleDateString('es-EC', { day: '2-digit', month: '2-digit' });
    graph.append(svg('text', { x: 48, y: 222, class: 'report-axis' }, shortDate(rows[0].date)),
      svg('text', { x: 470, y: 222, 'text-anchor': 'end', class: 'report-axis' }, shortDate(rows[rows.length-1].date)));
    const table = node('table', { class: 'report-values' }, node('thead', {}, node('tr', {},
      node('th', { scope: 'col' }, 'Fecha / ruta'), node('th', { scope: 'col' }, 'Minutos'))),
    node('tbody', {}, ...rows.map(t => node('tr', {}, node('td', {}, date(t.date) + ' · ' + t.route), node('td', {}, value(t.duration))))));
    card.append(graph, node('p', { class: 'muted' }, 'Hasta 60 viajes completados más recientes, ordenados por inicio real. Cada punto corresponde a un viaje.'),
      node('details', {}, node('summary', {}, 'Ver valores de la línea temporal'), table));
    return card;
  }

  async function openTrip(id, refresh = false) {
    const request = ++tripRequest;
    tripId = id ? Number(id) : null;
    if (!refresh) { tripData = null; tripError = ''; fitKey = ''; }
    $('reports-map-trip').value = tripId ? String(tripId) : '';
    $('reports-pdf').href = '/flota/reportes.pdf' + (tripId ? '?trip_id=' + tripId : '');
    drawMap();
    if (!tripId) return;
    try {
      const result = await M.api('reports/trip/' + tripId);
      if (request !== tripRequest || M.view() !== 'reports') return;
      tripData = result; tripError = '';
    } catch {
      if (request !== tripRequest || M.view() !== 'reports') return;
      tripData = null;
      tripError = 'El trazado no está disponible o ya no tienes acceso a este viaje. Puedes seleccionar otro o volver a las ubicaciones actuales.';
    }
    drawMap();
  }

  function tripNote() {
    if (tripError) return tripError;
    if (!tripData) return 'Cargando trazado GPS…';
    const detail = tripData.points.length ? 'Trazado GPS muestreado. Inicio en verde, último punto en azul.'
      : 'Sin posiciones GPS registradas para este viaje.';
    return 'Historial · ' + tripData.route + ' · ' + date(tripData.date) + ' · ' + detail;
  }

  function mapNote() {
    if (!tripId) return 'Ubicaciones actuales. Los buses con señal antigua aparecen atenuados.';
    let note = tripNote();
    if (tripData?.points.length) {
      const first = tripData.points[0], last = tripData.points.at(-1);
      note += ' Desde ' + first.lat.toFixed(5) + ', ' + first.lng.toFixed(5) +
        ' hasta ' + last.lat.toFixed(5) + ', ' + last.lng.toFixed(5) + '.';
    }
    return note;
  }

  function createMap() {
    map = L.map('reports-map').setView([-1.249, -78.617], 12);
    const tiles = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    tiles.on('tileerror', () => { $('reports-map-note').textContent = 'No se pudo cargar el mapa de fondo. Las coordenadas siguen disponibles.'; });
    layers = L.layerGroup().addTo(map);
  }

  function drawOwn() {
    const xy = [own.lat, own.lng];
    L.circleMarker(xy, { radius: 9, color: '#0057ff', fillOpacity: .8 })
      .bindPopup(node('span', {}, 'Tu teléfono · precisión ±' + Math.round(own.accuracy) + ' m')).addTo(layers);
    L.circle(xy, { radius: own.accuracy, weight: 1, fillOpacity: .08 }).addTo(layers);
    return [xy];
  }

  function drawTrack(points) {
    if (!points.length) return [];
    const line = points.map(p => [p.lat, p.lng]);
    if (line.length > 1) L.polyline(line, { color: '#0057ff', weight: 4 }).addTo(layers);
    L.circleMarker(line[0], { radius: 7, color: '#166534', fillOpacity: .9 })
      .bindPopup(node('span', {}, 'Inicio registrado · ' + date(points[0].at))).addTo(layers);
    L.circleMarker(line.at(-1), { radius: 7, color: '#0057ff', fillOpacity: .9 })
      .bindPopup(node('span', {}, 'Último punto · ' + date(points.at(-1).at))).addTo(layers);
    return line;
  }

  function drawBuses() {
    return (data?.positions || []).filter(bus => bus.position).map(bus => {
      const p = bus.position, xy = [p.lat, p.lng];
      L.marker(xy, { title: bus.vehicle, icon: L.divIcon({
        className: 'bus-marker' + (p.stale ? ' stale' : ''), html: '', iconSize: [36, 36],
      }) }).bindPopup(node('span', {}, bus.route + ' · ' + bus.vehicle + (p.stale ? ' · Señal antigua' : ''))).addTo(layers);
      return xy;
    });
  }

  /** Identifica lo dibujado: el mapa solo se reencuadra cuando cambia. */
  function boundsKey(points) {
    if (tripId) return 'trip:' + tripId + ':' + Boolean(points.length);
    const buses = (data?.positions || []).filter(b => b.position).map(b => b.trip_id).join(',');
    return (own ? 'own:' : '') + buses;
  }

  function drawMap() {
    if (M.view() !== 'reports') return;
    $('reports-buses').hidden = Boolean(tripId);
    $('reports-map-note').textContent = mapNote();
    if (!window.L) {
      $('reports-map').hidden = true;
      $('reports-map-note').textContent += ' El mapa no está disponible. Las coordenadas y estadísticas siguen visibles.';
      return;
    }
    $('reports-map').hidden = false;
    if (!map) createMap();
    map.invalidateSize(); layers.clearLayers();
    const points = tripData?.points || [];
    let bounds;
    if (tripId) bounds = drawTrack(points);
    else bounds = [...(own ? drawOwn() : []), ...drawBuses()];
    const key = boundsKey(points);
    if (bounds.length && key !== fitKey) { map.fitBounds(bounds, { padding: [25, 25], maxZoom: 16 }); fitKey = key; }
  }

  function renderCharts() {
    const k = data.kpis;
    const nextChartKey = JSON.stringify([k, data.durations, data.incident_types, data.daily]);
    if (chartKey === nextChartKey) return;
    const valuesOpen = $('reports-charts').querySelector('[data-chart=duration] details')?.open;
    $('reports-charts').replaceChildren(
      punctuality(k), completion(k), durationChart(),
      chart('Incidencias por tipo', data.incident_types.map(i => [i.name, i.count]), 'No incluye incidencias marcadas como falsas.'),
      chart('Actividad de los últimos 7 días', data.daily.map(d => [d.date.slice(8,10)+'/'+d.date.slice(5,7), d.count]), 'Recorridos iniciados por día.'));
    const details = $('reports-charts').querySelector('[data-chart=duration] details');
    if (valuesOpen && details) details.open = true;
    chartKey = nextChartKey;
  }

  function busCard(bus) {
    const p = bus.position;
    let signal = 'Sin posición GPS registrada';
    if (p) {
      const label = p.stale ? 'Señal antigua · ' : 'Última señal · ';
      signal = label + date(p.at) + ' · ' + value(p.speed, ' km/h') + ' · ' + p.lat.toFixed(5) + ', ' + p.lng.toFixed(5);
    }
    return node('div', { class: 'card' }, node('b', {}, bus.route + ' · ' + bus.vehicle), node('small', {}, signal));
  }

  function renderBuses() {
    $('reports-buses').replaceChildren(...data.positions.map(busCard));
    if (!data.positions.length) $('reports-buses').append(node('p', { class: 'muted' }, 'No hay buses en curso en tu alcance.'));
  }

  function renderSelection() {
    const optionsKey = data.history.map(t => [t.id, t.route, t.date].join(':')).join('|');
    if (optionsKey !== mapOptionsKey) {
      mapOptionsKey = optionsKey;
      $('reports-map-trip').replaceChildren(node('option', { value: '' }, 'Ubicaciones actuales'),
        ...data.history.map(t => node('option', { value: String(t.id) }, t.route + ' · ' + date(t.date))));
    }
    if (tripId && !data.history.some(t => t.id === tripId)) {
      ++tripRequest; tripId = null; tripData = null; tripError = ''; fitKey = '';
    }
    $('reports-map-trip').value = tripId ? String(tripId) : '';
    $('reports-pdf').href = '/flota/reportes.pdf' + (tripId ? '?trip_id=' + tripId : '');
  }

  function historyCard(trip) {
    const card = node('button', { class: 'card', type: 'button', 'data-report-trip': String(trip.id) },
      node('b', {}, trip.route), node('small', {}, date(trip.date) + ' · ' + (STATUS[trip.status] || trip.status)),
      node('small', {}, trip.vehicle + ' · ' + value(trip.distance, ' km') + ' · ' + value(trip.duration, ' min')),
      node('small', {}, 'Ver trazado GPS en el mapa'));
    card.addEventListener('click', () => { openTrip(trip.id); $('reports-map-trip').scrollIntoView({ block: 'center', behavior: 'smooth' }); });
    return card;
  }

  function renderHistory() {
    const nextHistoryKey = JSON.stringify(data.history);
    if (historyKey === nextHistoryKey) return;
    $('reports-history').replaceChildren(...data.history.map(historyCard));
    if (!data.history.length) $('reports-history').append(node('p', { class: 'empty' }, 'Aún no hay recorridos reales en este período.'));
    historyKey = nextHistoryKey;
  }

  function scopeText() {
    const scope = data.scope === 'driver' ? 'Tus recorridos asignados.'
      : 'Recorridos de las rutas que sigues; no acredita que hayas viajado en el bus.';
    return 'Últimos 30 días · Solo datos reales. ' + scope +
      (data.truncated ? ' Se incluyen los 1000 recorridos más recientes.' : '');
  }

  function render() {
    const k = data.kpis;
    $('reports-scope').textContent = scopeText();
    kpis('reports-kpis', [['Completados', k.completed], ['En curso', k.live],
      ['Distancia en completados', value(k.distance_km, ' km')], ['Duración media', value(k.duration_min, ' min')],
      ['Puntualidad', value(k.punctuality_pct, '%')], ['Paradas cumplidas', value(k.stops_pct, '%')],
      ['Incidencias', k.incidents]]);
    renderCharts();
    renderBuses();
    renderSelection();
    renderHistory();
    drawMap();
  }

  async function grafana() {
    if (grafanaBusy || Date.now() - grafanaAt < 30000) return;
    grafanaBusy = true; grafanaAt = Date.now();
    try {
      const result = await M.api('reports/grafana');
      if (!result.available) {
        $('reports-grafana-status').textContent = result.reason === 'empty' ? 'Sin recorridos reales para consultar.' :
          'Grafana no está disponible. Los gráficos y KPIs de Odoo siguen actualizándose.';
        $('reports-grafana-kpis').replaceChildren();
      } else {
        $('reports-grafana-status').textContent = 'Grafana · actualizado ' + date(result.at) + ' · cada 30 s';
        kpis('reports-grafana-kpis', [['Completados', result.kpis.completed],
          ['Distancia', value(result.kpis.distance_km, ' km')], ['Duración media', value(result.kpis.duration_min, ' min')]]);
      }
    } catch {
      $('reports-grafana-status').textContent = 'Sin conexión con Grafana. Las cifras anteriores pueden estar desactualizadas.';
      $('reports-grafana-kpis').replaceChildren();
    } finally { grafanaBusy = false; }
  }

  async function load() {
    if (loading || document.hidden || M.view() !== 'reports') return;
    loading = true;
    try {
      const result = await M.api('reports');
      if (M.view() !== 'reports') return;
      data = result; render();
      if (tripId && tripData?.status === 'en_curso') openTrip(tripId, true);
      $('reports-status').textContent = 'Actualizado ' + date(data.at) + ' · actualización cada 5 s';
      $('connection').textContent = 'Reportes actualizados ' + date(data.at);
      $('connection').classList.remove('offline');
      grafana();
    } catch {
      $('reports-status').textContent = 'Sin conexión. Las cifras visibles pueden estar desactualizadas. Reintenta actualizar.';
      $('connection').textContent = 'Reportes sin conexión'; $('connection').classList.add('offline');
    } finally { loading = false; }
  }

  function leave() {
    if (watch !== null) navigator.geolocation.clearWatch(watch);
    watch = null; own = null; fitKey = '';
    ++tripRequest; tripId = null; tripData = null; tripError = '';
    $('reports-map-trip').value = ''; $('reports-pdf').href = '/flota/reportes.pdf';
    if (layers) layers.clearLayers();
    $('reports-stop-location').hidden = true;
    $('reports-location-note').textContent = 'Puedes consultar los reportes sin activar tu ubicación.';
  }
  $('reports-locate').addEventListener('click', () => {
    if (!window.isSecureContext || !navigator.geolocation) {
      $('reports-location-note').textContent = 'Tu ubicación requiere HTTPS o localhost y permiso del navegador.'; return;
    }
    leave();
    $('reports-location-note').textContent = 'Buscando tu ubicación…';
    watch = navigator.geolocation.watchPosition(result => {
      if (M.view() !== 'reports') return;
      own = { lat: result.coords.latitude, lng: result.coords.longitude, accuracy: result.coords.accuracy };
      $('reports-location-note').textContent = 'Tu teléfono · ' + own.lat.toFixed(5) + ', ' + own.lng.toFixed(5) +
        ' · precisión ±' + Math.round(own.accuracy) + ' m · ' + date(result.timestamp);
      $('reports-stop-location').hidden = false; drawMap();
    }, error => {
      leave(); drawMap();
      $('reports-location-note').textContent = error.code === 1 ? 'Permiso de ubicación denegado. Los reportes siguen disponibles.' :
        'No se pudo obtener tu ubicación. Puedes volver a intentarlo.';
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 10000 });
  });
  $('reports-stop-location').addEventListener('click', () => { leave(); drawMap(); });
  $('reports-map-trip').addEventListener('change', event => openTrip(event.target.value));
  $('reports-refresh').addEventListener('click', () => { grafanaAt = 0; load(); });
  $('reports-all-history').addEventListener('click', () => M.show(data?.scope === 'driver' ? 'log' : 'trips'));
  document.addEventListener('visibilitychange', () => { if (document.hidden) { leave(); } else if (M.view() === 'reports') load(); });
  window.addEventListener('pagehide', leave);
  window.AppReports = { load, leave };
})();
