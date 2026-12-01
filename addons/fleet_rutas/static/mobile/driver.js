/* Conductor. «Mi turno» es la agenda del día; «Seguimiento», lo que se usa mientras se conduce. */
(() => {
  'use strict';
  const M = window.AppShell, L10 = window.AppLogic;
  const { node, $ } = M;
  const drafts = {}, paths = {};
  const CATEGORY = { trafico: 'car', averia: 'wrench', desvio: 'random', otro: 'ellipsis-h' };
  const map = window.AppMap.create('shift-map', 'shift-map-note');
  let data = null, busy = false, confirming = null, forcing = null, first = true;

  const ongoing = () => data.trips.find(t => t.status === 'en_curso');
  const upcoming = () => data.trips.filter(t => t.status === 'programado');

  function gpsBox(gps) {
    const text = {
      ok: ['live', 'GPS enviando bien', 'Última posición hace ' + gps.age + ' s' + (gps.accuracy ? ' · precisión ' + gps.accuracy + ' m' : '')],
      lenta: ['late', 'El GPS envía poco', 'Una posición cada ' + gps.interval + ' s. Revisa ubicación y batería en Traccar Client.'],
      sin_senal: ['warn', 'Sin señal GPS', gps.age === null ? 'El vehículo nunca envió una posición.' : 'Última posición ' + L10.age(new Date(Date.now() - gps.age * 1000).toISOString(), Date.now()) + '. Abre Traccar Client.'],
    }[gps.state];
    return node('div', { class: 'summary ' + text[0] }, node('b', {}, M.icon(gps.state === 'ok' ? 'signal' : 'exclamation-circle'), text[1]), node('span', {}, text[2]));
  }

  /** Lo primero que mira quien conduce: a dónde va, cuánto falta y cómo va de hora. */
  function nextPanel(trip) {
    const progress = L10.progress(trip.stops);
    if (trip.status === 'programado') {
      return node('div', { class: 'next-panel' }, node('small', {}, 'Próxima salida · ' + L10.clock(trip.start)),
        node('b', {}, trip.route), node('span', {}, trip.stops.length ? 'Primera parada: ' + trip.stops[0].name : 'Sin paradas'));
    }
    const next = trip.next;
    const bar = node('progress', { max: String(progress.total), value: String(progress.passed), 'aria-label': progress.text });
    if (!next) {
      return node('div', { class: 'next-panel' }, node('b', {}, 'No quedan paradas pendientes'),
        node('span', {}, 'Cuando llegues al destino, finaliza el recorrido.'), bar, node('small', {}, progress.text));
    }
    const pace = L10.pace(next.delay, next.tolerance);
    const distance = next.metres === null ? null : 'a ' + L10.metresText(next.metres);
    const arrival = next.minutes === null ? null : L10.minutesText(next.minutes);
    return node('div', { class: 'next-panel ' + pace.tone },
      node('small', {}, 'Siguiente parada'), node('b', {}, next.name),
      node('strong', {}, [arrival, distance].filter(Boolean).join(' · ') || trip.reason || 'Esperando señal'),
      node('span', {}, pace.text + ' · programada ' + L10.clock(next.scheduled) +
        (next.estimated ? ' · estimada ' + L10.clock(next.estimated) : '')),
      bar, node('small', {}, progress.text));
  }

  async function loadPath(id) {
    if (paths[id] === null) return;
    paths[id] = null;
    try {
      const detail = await M.api('driver/trip/' + id);
      paths[id] = { path: detail.path, approximate: detail.approximate };
      render();
    } catch {
      // El trazado es opcional: se vuelve a pedir en la siguiente lectura.
      delete paths[id];
    }
  }

  function action(label, handler, cls, symbol) {
    const button = node('button', { type: 'button', class: cls || '' }, symbol ? M.icon(symbol) : null, label);
    button.addEventListener('click', () => { button.blur(); handler(); });
    return button;
  }

  async function send(path, values) {
    if (busy) return null;
    busy = true;
    try {
      const result = await M.post('driver/' + path, values);
      M.message(result.message || '');
      return result;
    } catch (error) {
      M.message(error.message);
      return null;
    } finally { busy = false; await load(); }
  }

  /** Cambia de pantalla sin perder el aviso de la acción que se acaba de hacer. */
  function go(view, result) {
    M.show(view);
    M.message(result.message || '');
  }

  async function start(trip, force) {
    const result = await send('start', { trip_id: trip.id, force: force ? '1' : '0' });
    forcing = result?.needs_confirm ? trip.id : null;
    if (result?.ok) go('live', result);
    else render();
  }

  async function finish(trip) {
    confirming = null;
    const result = await send('finish', { trip_id: trip.id });
    if (result?.ok) go('shift', result);
  }

  // La novedad se reporta en el seguimiento: pertenece al recorrido en curso.
  function reportForm(trip) {
    const draft = drafts[trip.id] || (drafts[trip.id] = { open: false, category: data.categories[0].id, note: '' });
    if (!draft.open) return action('Reportar novedad', () => { draft.open = true; render(); }, 'secondary', 'exclamation-triangle');
    const options = data.categories.map(c => {
      const button = action(c.name, () => { draft.category = c.id; render(); }, 'secondary', CATEGORY[c.id]);
      button.setAttribute('aria-pressed', String(draft.category === c.id));
      return button;
    });
    const note = node('input', { type: 'text', maxlength: '200', placeholder: 'Detalle (opcional)', 'aria-label': 'Detalle de la novedad' });
    note.value = draft.note;
    note.addEventListener('input', () => { draft.note = note.value; });
    return node('div', { class: 'report' },
      node('div', { class: 'choices', role: 'group', 'aria-label': 'Tipo de novedad' }, ...options), note,
      node('div', { class: 'buttons' },
        action('Enviar', async () => {
          const result = await send('report', { trip_id: trip.id, category: draft.category, note: draft.note });
          if (result?.ok) { delete drafts[trip.id]; render(); }
        }, '', 'paper-plane'),
        action('Cancelar', () => { delete drafts[trip.id]; render(); }, 'secondary')));
  }

  function stopList(trip) {
    const words = { visitada: 'registrada', omitida: 'sin registro', pendiente: 'pendiente' };
    return node('details', { 'data-key': 'stops-' + trip.id }, node('summary', {}, 'Paradas'),
      node('ol', {}, ...trip.stops.map(s => node('li', {}, s.name + ' · ' + L10.clock(s.scheduled) +
        (trip.status === 'en_curso' ? ' · ' + words[s.state] : '')))));
  }

  const detailLink = trip => action('Ver detalle e incidencias', () => window.AppHistory.open(trip.id, M.view()), 'link-button', 'list-alt');

  function tripCard(trip) {
    const running = trip.status === 'en_curso';
    const parts = [node('span', { class: 'card-head' }, node('strong', {}, L10.clock(trip.start) + ' · ' + trip.route),
      node('span', { class: 'badge' + (running ? ' live' : '') }, running ? 'En recorrido' : 'Programado')),
      node('small', {}, M.icon('bus'), 'Bus ' + trip.vehicle + ' · ' + trip.stops.length + ' paradas')];
    if (running) {
      parts.push(node('small', {}, L10.progress(trip.stops).text),
        action('Abrir seguimiento', () => M.show('live'), 'big', 'location-arrow'));
    } else {
      if (!trip.can_start) parts.push(node('small', {}, 'Podrás iniciarlo cerca de la hora de salida.'));
      else {
        parts.push(gpsBox(trip.gps));
        if (ongoing()) parts.push(node('small', {}, 'Finaliza el recorrido en curso antes de iniciar este.'));
        else if (forcing === trip.id) {
          parts.push(node('div', { class: 'buttons' }, action('Iniciar de todos modos', () => start(trip, true), 'danger'),
            action('Esperar al GPS', () => { forcing = null; M.message(''); render(); }, 'secondary')));
        } else parts.push(action('Iniciar recorrido', () => start(trip, false), 'big', 'play'));
      }
      parts.push(stopList(trip));
    }
    return node('article', { class: 'card' + (running ? ' current' : ''), 'data-shift': trip.id }, ...parts);
  }

  function doneRow(trip) {
    const row = node('button', { type: 'button', class: 'card done', 'data-done': trip.id },
      node('span', { class: 'card-head' }, node('strong', {}, L10.clock(trip.start) + ' · ' + trip.route),
        node('span', { class: 'badge muted-badge' }, trip.status === 'con_incidencias' ? 'Con incidencias' : 'Terminado')),
      node('small', {}, L10.progress(trip.stops).text));
    row.addEventListener('click', () => window.AppHistory.open(trip.id, 'shift'));
    return row;
  }

  /** Sustituye el contenido conservando los desplegables abiertos. */
  function replace(container, children) {
    const open = new Set([...container.querySelectorAll('details[open]')].map(d => d.dataset.key));
    container.replaceChildren(...children.filter(Boolean));
    container.querySelectorAll('details').forEach(d => { d.open = open.has(d.dataset.key); });
  }

  function renderShift() {
    const current = ongoing(), next = upcoming();
    const done = data.trips.filter(t => !['programado', 'en_curso'].includes(t.status));
    const group = (title, trips) => trips.length && node('section', { class: 'group' },
      node('h2', {}, title), ...trips.map(tripCard));
    replace($('shift-list'), [
      group('Ahora', current ? [current] : []),
      group('Por salir', next),
      !current && !next.length && node('p', { class: 'empty' },
        done.length ? 'No te quedan recorridos para hoy.' : 'No tienes recorridos asignados para hoy.'),
      done.length && node('details', { class: 'group finished', 'data-key': 'finished' },
        node('summary', {}, 'Terminados hoy (' + done.length + ')'), ...done.map(doneRow)),
    ].map(item => item || null));
  }

  function finishButtons(current) {
    if (confirming !== current.id) {
      return action('Finalizar recorrido', () => { confirming = current.id; render(); }, 'secondary', 'flag-checkered');
    }
    return node('div', { class: 'buttons' }, action('Confirmar: finalizar', () => finish(current), 'danger'),
      action('Seguir en ruta', () => { confirming = null; render(); }, 'secondary'));
  }

  function renderActions(current, trip) {
    const actions = $('live-actions');
    // No se redibuja el formulario mientras la persona escribe.
    if (actions.contains(document.activeElement) && document.activeElement.matches('input')) return;
    const children = current
      ? [gpsBox(current.gps), reportForm(current), finishButtons(current), stopList(current), detailLink(current)]
      : [node('p', { class: 'empty' }, trip ? 'Aún no has iniciado este recorrido.' : 'No hay un recorrido que seguir.'),
        action('Ir a Mi turno', () => M.show('shift'), trip ? '' : 'secondary')];
    replace(actions, children);
  }

  function mapNote(trip, route) {
    if (!route) return 'Cargando el trazado…';
    if (route.approximate) return 'Recorrido aproximado: líneas rectas entre paradas.';
    return trip.position ? '' : 'El bus aparecerá cuando llegue su señal GPS.';
  }

  function nextStopId(trip) {
    if (trip.next) return trip.next.id;
    return trip.status === 'programado' && trip.stops[0] ? trip.stops[0].id : null;
  }

  function renderLive() {
    const current = ongoing(), trip = current || upcoming()[0];
    $('shift-next').replaceChildren(...(trip ? [nextPanel(trip)] : []));
    $('shift-map-box').hidden = !trip;
    renderActions(current, trip);
    if (!trip) return;
    const route = paths[trip.id];
    $('shift-map-note').textContent = mapNote(trip, route);
    map.draw({ id: trip.id + (route ? ':ruta' : ''), stops: trip.stops, position: trip.position,
      path: route?.path, approximate: route?.approximate, nextId: nextStopId(trip) });
    if (!route) loadPath(trip.id);
  }

  function render() {
    if (!data) return;
    if (M.view() === 'shift') renderShift();
    if (M.view() === 'live') renderLive();
  }

  async function load() {
    data = await M.api('driver');
    // Al abrir la app con un recorrido en marcha se va directo a su seguimiento.
    const resume = first && M.view() === 'shift' && ongoing();
    first = false;
    if (resume) M.show('live');
    else render();
  }

  $('shift-center').addEventListener('click', () => {
    if (!map.center()) M.message('Todavía no hay una posición del bus.');
  });
  $('shift-overview').addEventListener('click', () => map.overview());

  window.AppDriver = { load, render, action };
})();
