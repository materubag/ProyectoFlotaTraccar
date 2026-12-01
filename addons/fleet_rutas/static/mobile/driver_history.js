/* Historial del conductor: recorridos propios, su mapa y la justificación de incidencias. */
(() => {
  'use strict';
  const M = window.AppShell, L10 = window.AppLogic;
  const { node, $ } = M;
  const { action } = window.AppDriver;
  const map = window.AppMap.create('trip-map', 'trip-map-note');
  const drafts = {};
  const STATUS = { en_curso: 'En recorrido', completado: 'Completado', con_incidencias: 'Con incidencias' };
  const SEVERITY = { baja: 'Baja', media: 'Media', alta: 'Alta', critica: 'Crítica' };
  let offset = 0, loading = false, detail = null, tripId = null, from = 'log', sending = false;

  const day = iso => new Date(iso).toLocaleString('es-EC', { dateStyle: 'medium', timeStyle: 'short' });
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);

  function historyCard(trip) {
    const card = node('button', { type: 'button', class: 'card', 'data-log': trip.id },
      node('span', { class: 'card-head' }, node('strong', {}, trip.route),
        node('span', { class: 'badge' + (trip.status === 'en_curso' ? ' live' : '') }, STATUS[trip.status] || trip.status)),
      node('small', {}, M.icon('bus'), day(trip.date) + ' · Bus ' + trip.vehicle),
      node('small', {}, trip.stops_done + ' de ' + trip.stops_total + ' paradas · ' +
        plural(trip.incidents, 'incidencia', 'incidencias')),
      trip.pending ? node('span', { class: 'badge pending' }, plural(trip.pending, 'por justificar', 'por justificar')) : null);
    card.addEventListener('click', () => open(trip.id, 'log'));
    return card;
  }

  async function load(reset) {
    if (loading) return;
    loading = true; $('log-more').disabled = true;
    if (reset) { offset = 0; $('log-list').replaceChildren(); }
    try {
      const result = await M.api('driver/history?offset=' + offset);
      if (!offset && !result.items.length) {
        $('log-list').replaceChildren(node('p', { class: 'empty' }, 'Aún no tienes recorridos en los últimos 30 días.'));
      }
      $('log-list').append(...result.items.map(historyCard));
      offset += result.items.length; $('log-more').hidden = !result.more;
    } catch (error) { M.message(error.message); } finally { loading = false; $('log-more').disabled = false; }
  }

  async function justify(incident) {
    if (sending) return;
    sending = true;
    try {
      const result = await M.post('driver/justify', { incident_id: incident.id, text: drafts[incident.id] });
      if (result.ok) { delete drafts[incident.id]; await refresh(); }
      M.message(result.message);
    } catch (error) { M.message(error.message); } finally { sending = false; }
  }

  function justification(incident) {
    const editing = drafts[incident.id] !== undefined;
    if (incident.own) return [node('small', {}, 'La reportaste tú.')];
    const parts = [];
    if (incident.justification && !editing) {
      parts.push(node('div', { class: 'justification' }, node('b', {}, 'Tu justificación'),
        node('span', {}, incident.justification), node('small', {}, 'Enviada el ' + day(incident.justified_at))));
    }
    if (!incident.can_justify) return parts;
    if (!editing) {
      parts.push(action(incident.justification ? 'Editar justificación' : 'Justificar', () => {
        drafts[incident.id] = incident.justification; renderIncidents();
        const field = document.querySelector('[data-incident="' + incident.id + '"] textarea');
        if (field) field.focus();
      }, incident.justification ? 'secondary' : '', 'pencil'));
      return parts;
    }
    const { min, max } = detail.limits;
    const field = node('textarea', { rows: '3', maxlength: String(max), 'aria-label': 'Justificación de ' + incident.type,
      placeholder: 'Explica qué ocurrió (mínimo ' + min + ' caracteres)' });
    field.value = drafts[incident.id];
    const send = action('Enviar justificación', () => justify(incident), '', 'paper-plane');
    const count = node('small', {});
    const update = () => {
      drafts[incident.id] = field.value;
      send.disabled = field.value.trim().length < min;
      count.textContent = field.value.length + ' de ' + max;
    };
    field.addEventListener('input', update);
    update();
    parts.push(node('div', { class: 'report' }, field, count, node('div', { class: 'buttons' }, send,
      action('Cancelar', () => { delete drafts[incident.id]; renderIncidents(); }, 'secondary'))));
    return parts;
  }

  function incidentState(incident) {
    if (incident.resolved) return 'Resuelta';
    return incident.discarded ? 'Descartada' : SEVERITY[incident.severity];
  }

  function renderIncidents() {
    $('trip-incidents').replaceChildren(...(detail.incidents.length ? detail.incidents.map(i =>
      node('article', { class: 'card alert ' + i.severity, 'data-incident': i.id },
        node('span', { class: 'card-head' }, node('strong', {}, i.type),
          node('span', { class: 'badge' }, incidentState(i))),
        node('small', {}, L10.clock(i.at) + (i.stop ? ' · Parada ' + i.stop : '')),
        node('span', {}, i.description), ...justification(i)))
      : [node('p', { class: 'empty' }, 'Este recorrido no tiene incidencias.')]));
  }

  function render() {
    $('trip-title').textContent = detail.route;
    $('trip-subtitle').textContent = day(detail.start) + ' · Bus ' + detail.vehicle + ' · ' + (STATUS[detail.status] || detail.status);
    const progress = L10.progress(detail.stops);
    const values = [
      ['Salida', detail.started ? L10.clock(detail.started) : '—'],
      ['Llegada', detail.finished ? L10.clock(detail.finished) : '—'],
      ['Paradas', progress.visited + ' de ' + progress.total],
      ['Distancia', detail.distance === null ? '—' : detail.distance.toFixed(1) + ' km'],
    ];
    $('trip-summary').replaceChildren(...values.map(([label, value]) =>
      node('div', {}, node('small', {}, label), node('b', {}, value))));
    $('trip-map-note').textContent = detail.track.length ? 'Azul: ruta prevista. Gris: por donde pasó el bus. Rojo: incidencias.'
      : 'Este recorrido no tiene posiciones GPS.';
    map.draw({ id: detail.id, path: detail.path, approximate: detail.approximate, stops: detail.stops,
      track: detail.track, incidents: detail.incidents, position: detail.position });
    renderIncidents();
    const words = { visitada: 'Pasaste a las ', omitida: 'Sin registro de paso', pendiente: 'Pendiente' };
    $('trip-stops').replaceChildren(...detail.stops.map((s, i) => node('li', { class: s.state },
      node('span', { class: 'number' }, String(i + 1)), node('span', {}, node('b', {}, s.name), node('small', {},
        'Programada ' + L10.clock(s.scheduled) + ' · ' + words[s.state] + (s.arrived ? L10.clock(s.arrived) : ''))))));
  }

  async function refresh() {
    const id = tripId;
    const result = await M.api('driver/trip/' + id);
    if (id !== tripId) return;
    detail = result;
    render();
  }

  async function open(id, origin) {
    tripId = id; from = origin; detail = null;
    M.show('trip');
    $('trip-title').textContent = 'Cargando…';
    ['trip-subtitle', 'trip-map-note'].forEach(e => { $(e).textContent = ''; });
    ['trip-summary', 'trip-incidents', 'trip-stops'].forEach(e => $(e).replaceChildren());
    try { await refresh(); } catch (error) { M.message(error.message); }
  }

  $('log-more').addEventListener('click', () => load(false));
  $('trip-back').addEventListener('click', () => M.show(from));

  window.AppHistory = { load, open };
})();
