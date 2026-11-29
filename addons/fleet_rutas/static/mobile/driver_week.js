/* Horario semanal del conductor: lista por día y descarga en PDF. */
(() => {
  'use strict';
  const M = window.AppShell;
  const { node, icon, $ } = M;
  const STATUS = { programado: 'Programado', en_curso: 'En recorrido', completado: 'Terminado', con_incidencias: 'Con incidencias' };
  let offset = 0, request = 0;
  const local = day => new Date(day + 'T12:00:00');
  const short = day => local(day).toLocaleDateString('es-EC', { day: 'numeric', month: 'short' });

  function row(trip) {
    const past = !['programado', 'en_curso'].includes(trip.status);
    const content = [node('span', { class: 'hour' }, node('b', {}, trip.start), node('small', {}, trip.end)),
      node('span', { class: 'what' }, node('strong', {}, trip.route),
        node('small', {}, icon('bus'), trip.vehicle + (trip.origin ? ' · ' + trip.origin + ' → ' + trip.destination : '')),
        trip.status === 'programado' ? null : node('span', { class: 'badge' + (trip.status === 'en_curso' ? ' live' : ' muted-badge') }, STATUS[trip.status]))];
    if (trip.status === 'programado') return node('div', { class: 'slot', 'data-slot': trip.id }, ...content);
    const button = node('button', { type: 'button', class: 'slot' + (past ? ' past' : ''), 'data-slot': trip.id }, ...content);
    button.addEventListener('click', () => window.AppHistory.open(trip.id, 'week'));
    return button;
  }

  function render(week) {
    $('week-range').textContent = short(week.from) + ' – ' + short(week.to);
    $('week-total').textContent = week.total === 1 ? '1 recorrido' : week.total + ' recorridos';
    $('week-prev').disabled = week.offset <= week.min;
    $('week-next').disabled = week.offset >= week.max;
    $('week-pdf').href = '/flota/driver/horario.pdf?offset=' + week.offset;
    $('week-list').replaceChildren(...week.days.map(day => {
      const name = local(day.date).toLocaleDateString('es-EC', { weekday: 'long' });
      const today = day.date === week.today;
      return node('section', { class: 'day' + (today ? ' today' : '') + (day.trips.length ? '' : ' free') },
        node('h2', {}, name + ' ' + short(day.date), today ? node('span', { class: 'badge' }, 'Hoy') : null),
        ...(day.trips.length ? day.trips.map(row) : [node('small', {}, 'Sin recorridos')]));
    }));
  }

  async function load(next = offset) {
    const id = ++request;
    try {
      const week = await M.api('driver/week?offset=' + next);
      if (id !== request) return;
      offset = week.offset;
      render(week);
    } catch (error) { M.message(error.message); }
  }

  $('week-prev').addEventListener('click', () => load(offset - 1));
  $('week-next').addEventListener('click', () => load(offset + 1));

  window.AppWeek = { load };
})();
