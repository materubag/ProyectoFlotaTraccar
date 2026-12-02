/* Reglas del monitoreo en vivo. Sin dependencias del navegador, para poder probarlas. */
(function (root) {
  'use strict';
  const STALE_MS = 120000;

  const toTime = value => (value ? Date.parse(String(value).replace(' ', 'T') + 'Z') : null);

  function ago(update, now) {
    const time = toTime(update);
    if (time === null) return 'sin posiciones';
    const seconds = Math.max(0, Math.round((now - time) / 1000));
    if (seconds < 60) return 'hace ' + seconds + ' s';
    if (seconds < 3600) return 'hace ' + Math.floor(seconds / 60) + ' min';
    if (seconds < 86400) return 'hace ' + Math.floor(seconds / 3600) + ' h';
    const days = Math.floor(seconds / 86400);
    return 'hace ' + days + (days === 1 ? ' día' : ' días');
  }

  /** La falta de señal pesa más que estar en un recorrido: es lo que hay que atender. */
  function vehicleState(vehicle, now) {
    const time = toTime(vehicle.last_update);
    const signal = time !== null && now - time <= STALE_MS;
    const trip = !!vehicle.active_trip;
    if (!signal) return { signal, trip, key: 'sin_senal', label: trip ? 'En recorrido, sin señal' : 'Sin señal', tone: trip ? 'bad' : 'warn' };
    if (trip) return { signal, trip, key: 'ruta', label: 'En recorrido', tone: 'good' };
    return { signal, trip, key: 'disponible', label: 'Disponible', tone: 'info' };
  }

  const FILTERS = {
    todos: () => true,
    ruta: s => s.trip,
    senal: s => s.signal,
    sin_senal: s => !s.signal,
  };

  function counts(vehicles, now) {
    const states = vehicles.map(v => vehicleState(v, now));
    return Object.fromEntries(Object.entries(FILTERS).map(([key, test]) => [key, states.filter(test).length]));
  }

  /** Primero los que están en recorrido sin señal, luego en recorrido, con señal y el resto. */
  function visibleVehicles(vehicles, query, filter, now) {
    const text = (query || '').trim().toLocaleLowerCase('es');
    const rank = s => (s.trip ? (s.signal ? 1 : 0) : (s.signal ? 2 : 3));
    return vehicles
      .map(vehicle => ({ vehicle, state: vehicleState(vehicle, now) }))
      .filter(({ vehicle, state }) => (FILTERS[filter] || FILTERS.todos)(state) &&
        [vehicle.name, vehicle.plate, vehicle.active_trip && vehicle.active_trip.ruta_name]
          .join(' ').toLocaleLowerCase('es').includes(text))
      .sort((a, b) => rank(a.state) - rank(b.state) || a.vehicle.name.localeCompare(b.vehicle.name, 'es'));
  }

  /** Puntos de control en orden: visitados, el siguiente y los pendientes. */
  function checkpoints(trip) {
    const stops = (trip && trip.stops) || [];
    const last = stops.reduce((found, stop, i) => (stop.visited ? i : found), -1);
    const items = stops.map((stop, i) => {
      let state = 'pending';
      if (stop.visited) state = 'visited';
      else if (i < last) state = 'missed';
      else if (i === last + 1) state = 'next';
      return { number: i + 1, name: stop.name, state };
    });
    return { items, visited: items.filter(i => i.state === 'visited').length, total: items.length };
  }

  // Con el bus en marcha, huecos mayores dejan tramos largos sin observar.
  const SLOW_SECONDS = 20;

  /**
   * Segundos típicos (mediana) entre lecturas distintas mientras se movía, a partir de
   * pares [hora, km/h] de la más nueva a la más antigua. null: sin muestra suficiente.
   */
  function sendingRate(samples) {
    const gaps = [];
    for (let i = 0; i + 1 < (samples || []).length; i++) {
      const seconds = (toTime(samples[i][0]) - toTime(samples[i + 1][0])) / 1000;
      if (seconds > 0 && Number(samples[i][1]) > 5) gaps.push(seconds);
    }
    if (gaps.length < 3) return null;
    gaps.sort((a, b) => a - b);
    const middle = Math.floor(gaps.length / 2);
    const seconds = Math.round(gaps.length % 2 ? gaps[middle] : (gaps[middle - 1] + gaps[middle]) / 2);
    return { seconds, slow: seconds > SLOW_SECONDS };
  }

  const api = { STALE_MS, ago, vehicleState, counts, visibleVehicles, checkpoints, sendingRate };
  root.MonitorLogic = api;
})(typeof window === 'undefined' ? globalThis : window);
