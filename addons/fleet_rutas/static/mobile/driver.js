/* Turno del conductor: estado del GPS, inicio, novedades y cierre. */
(() => {
  'use strict';
  const M = window.AppShell, L10 = window.AppLogic;
  const { node, $ } = M;
  const drafts = {};
  let data = null, busy = false, confirming = null, forcing = null;

  function gpsBox(gps) {
    const text = {
      ok: ['live', 'GPS enviando bien', 'Última posición hace ' + gps.age + ' s' + (gps.accuracy ? ' · precisión ' + gps.accuracy + ' m' : '')],
      lenta: ['late', 'El GPS envía poco', 'Una posición cada ' + gps.interval + ' s. Revisa ubicación y batería en Traccar Client.'],
      sin_senal: ['warn', 'Sin señal GPS', gps.age === null ? 'El vehículo nunca envió una posición.' : 'Última posición ' + L10.age(new Date(Date.now() - gps.age * 1000).toISOString(), Date.now()) + '. Abre Traccar Client.'],
    }[gps.state];
    return node('div', { class: 'summary ' + text[0] }, node('b', {}, text[1]), node('span', {}, text[2]));
  }

  function nextBox(next) {
    const late = next.delay > next.tolerance, early = next.delay < -next.tolerance;
    const pace = late ? 'Vas ' + Math.round(next.delay) + ' min tarde' : early ? 'Vas ' + Math.round(-next.delay) + ' min adelantado' : 'Vas a tiempo';
    return node('div', { class: 'summary ' + (late ? 'late' : 'live') }, node('b', {}, 'Siguiente: ' + next.name),
      node('span', {}, pace + ' · programada ' + L10.clock(next.scheduled) + (next.estimated ? ' · estimada ' + L10.clock(next.estimated) : '')));
  }

  function action(label, handler, cls) {
    const button = node('button', { type: 'button', class: cls || '' }, label);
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

  async function start(trip, force) {
    const result = await send('start', { trip_id: trip.id, force: force ? '1' : '0' });
    forcing = result && result.needs_confirm ? trip.id : null;
    render();
  }

  function reportForm(trip) {
    const draft = drafts[trip.id] || (drafts[trip.id] = { open: false, category: data.categories[0].id, note: '' });
    if (!draft.open) return action('Reportar novedad', () => { draft.open = true; render(); }, 'secondary');
    const select = node('select', { 'aria-label': 'Tipo de novedad' }, ...data.categories.map(c => node('option', { value: c.id }, c.name)));
    select.value = draft.category;
    select.addEventListener('change', () => { draft.category = select.value; });
    const note = node('input', { type: 'text', maxlength: '200', placeholder: 'Detalle (opcional)', 'aria-label': 'Detalle de la novedad' });
    note.value = draft.note;
    note.addEventListener('input', () => { draft.note = note.value; });
    return node('div', { class: 'report' }, select, note, node('div', { class: 'buttons' },
      action('Enviar', async () => {
        const result = await send('report', { trip_id: trip.id, category: draft.category, note: draft.note });
        if (result && result.ok) { delete drafts[trip.id]; render(); }
      }),
      action('Cancelar', () => { delete drafts[trip.id]; render(); }, 'secondary')));
  }

  function tripCard(trip) {
    const done = !['programado', 'en_curso'].includes(trip.status);
    const parts = [node('span', { class: 'card-head' }, node('strong', {}, L10.clock(trip.start) + ' · ' + trip.route),
      node('span', { class: 'badge' + (trip.status === 'en_curso' ? ' live' : '') },
        trip.status === 'programado' ? 'Programado' : trip.status === 'en_curso' ? 'En recorrido' : 'Terminado')),
      node('small', {}, 'Bus ' + trip.vehicle + ' · ' + trip.stops.length + ' paradas')];
    if (!done) parts.push(gpsBox(trip.gps));
    if (trip.next) parts.push(nextBox(trip.next));
    if (trip.status === 'programado') {
      if (!trip.can_start) parts.push(node('small', {}, 'Podrás iniciarlo cerca de la hora de salida.'));
      else if (forcing === trip.id) {
        parts.push(node('div', { class: 'buttons' }, action('Iniciar de todos modos', () => start(trip, true), 'danger'),
          action('Esperar al GPS', () => { forcing = null; M.message(''); render(); }, 'secondary')));
      } else parts.push(action('Iniciar recorrido', () => start(trip, false), 'big'));
    }
    if (trip.status === 'en_curso') {
      parts.push(reportForm(trip));
      if (confirming === trip.id) {
        parts.push(node('div', { class: 'buttons' },
          action('Confirmar: finalizar', async () => { confirming = null; await send('finish', { trip_id: trip.id }); }, 'danger'),
          action('Seguir en ruta', () => { confirming = null; render(); }, 'secondary')));
      } else parts.push(action('Finalizar recorrido', () => { confirming = trip.id; render(); }, 'secondary'));
    }
    if (!done) {
      const words = { visitada: 'registrada', omitida: 'sin registro', pendiente: 'pendiente' };
      parts.push(node('details', { 'data-trip': trip.id }, node('summary', {}, 'Paradas'),
        node('ol', {}, ...trip.stops.map(s => node('li', {}, s.name + ' · ' + L10.clock(s.scheduled) +
          (trip.status === 'en_curso' ? ' · ' + words[s.state] : ''))))));
    }
    return node('article', { class: 'card', 'data-shift': trip.id }, ...parts);
  }

  function render() {
    if (!data) return;
    const list = $('shift-list');
    // No se redibuja mientras la persona escribe o elige en el formulario.
    if (list.contains(document.activeElement) && document.activeElement.matches('input, select')) return;
    const open = new Set([...list.querySelectorAll('details[open]')].map(d => d.dataset.trip));
    list.replaceChildren(...(data.trips.length ? data.trips.map(tripCard)
      : [node('p', { class: 'empty' }, 'No tienes recorridos asignados para hoy.')]));
    list.querySelectorAll('details').forEach(d => { d.open = open.has(d.dataset.trip); });
  }

  async function load() {
    data = await M.api('driver');
    render();
  }

  window.AppDriver = { load };
})();
