/* Reglas de la aplicación móvil. Sin dependencias del navegador, para poder probarlas. */
(function (root) {
  'use strict';

  const normalize = text => String(text || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();

  function distance(a, b) {
    const rad = Math.PI / 180;
    const x = (b.lng - a.lng) * rad * Math.cos((a.lat + b.lat) / 2 * rad);
    const y = (b.lat - a.lat) * rad;
    return Math.hypot(x, y) * 6371000;
  }

  const metresText = m => (m < 1000 ? Math.round(m / 10) * 10 + ' m' : (m / 1000).toFixed(1) + ' km');

  function minutesText(minutes) {
    if (minutes <= 0) return 'llegando';
    if (minutes < 60) return 'en ' + minutes + ' min';
    const rest = minutes % 60;
    return 'en ' + Math.floor(minutes / 60) + ' h' + (rest ? ' ' + rest + ' min' : '');
  }

  function age(iso, now) {
    const seconds = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
    if (seconds < 60) return 'hace ' + seconds + ' s';
    if (seconds < 3600) return 'hace ' + Math.floor(seconds / 60) + ' min';
    if (seconds < 86400) return 'hace ' + Math.floor(seconds / 3600) + ' h';
    return 'hace ' + Math.floor(seconds / 86400) + ' d';
  }

  const clock = iso => new Date(iso).toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit' });

  function departureText(iso, now) {
    if (!iso) return 'Sin salidas programadas';
    const minutes = Math.round((Date.parse(iso) - now) / 60000);
    if (minutes < 60) return 'Sale ' + minutesText(minutes).replace('llegando', 'ahora');
    const sameDay = new Date(iso).toDateString() === new Date(now).toDateString();
    return sameDay ? 'Sale a las ' + clock(iso)
      : 'Sale el ' + new Date(iso).toLocaleDateString('es-EC', { day: '2-digit', month: 'short' }) + ', ' + clock(iso);
  }

  /** Busca en nombre, código, origen, destino y paradas; lo seguido y en recorrido va primero. */
  function searchRoutes(routes, query, liveOnly) {
    const words = normalize(query).split(/\s+/).filter(Boolean);
    const rank = r => (r.followed ? 0 : 2) + (r.live ? 0 : 1);
    return routes
      .filter(r => !liveOnly || r.live)
      .filter(r => {
        const text = normalize([r.name, r.code, r.origin, r.destination, ...r.stops.map(s => s.name)].join(' '));
        return words.every(word => text.includes(word));
      })
      .sort((a, b) => rank(a) - rank(b) || String(a.next || '9').localeCompare(String(b.next || '9'))
        || a.name.localeCompare(b.name, 'es'));
  }

  /** La parada más cercana de cada ruta, de la más próxima a la más lejana. */
  function nearbyRoutes(routes, position) {
    return routes
      .filter(r => r.stops.length)
      .map(route => {
        const best = route.stops.map(stop => ({ stop, metres: distance(position, stop) }))
          .sort((a, b) => a.metres - b.metres)[0];
        return { route, stop: best.stop, metres: best.metres };
      })
      .sort((a, b) => a.metres - b.metres);
  }

  /** La parada que interesa al usuario en un vehículo: la elegida o la próxima. */
  function stopOfInterest(vehicle, stopId) {
    const stops = (vehicle.eta && vehicle.eta.stops) || [];
    const chosen = stops.find(s => s.id === stopId);
    return chosen || stops.find(s => s.state === 'pendiente' && s.estimated) || null;
  }

  /** Resumen de una ruta seguida: lo que el usuario necesita saber primero. */
  function routeSummary(route, vehicles, now, stopId) {
    const own = vehicles.filter(v => v.route_id === route.id);
    // Si hay varios buses, primero el que todavía no pasó por la parada elegida.
    const vehicle = own.find(v => {
      const s = stopOfInterest(v, stopId);
      return s && s.state === 'pendiente';
    }) || own[0];
    if (vehicle) {
      const stop = stopOfInterest(vehicle, stopId);
      if (vehicle.position && vehicle.position.stale) {
        return { tone: 'warn', title: 'Bus sin señal', detail: 'Última posición ' + age(vehicle.position.at, now) };
      }
      if (stop && stop.state === 'visitada') {
        return { tone: 'info', title: 'El bus ya pasó por ' + stop.name, detail: 'A las ' + clock(stop.arrived) };
      }
      if (stop && stop.state === 'omitida') {
        return { tone: 'warn', title: 'Sin registro en ' + stop.name, detail: 'El bus continuó su recorrido' };
      }
      if (stop && stop.estimated && stop.unconfirmed) {
        return {
          tone: 'warn', title: 'Esperando señal cerca de ' + stop.name,
          detail: 'Última posición ' + age(vehicle.position.at, now) + '; ya debería haber llegado',
        };
      }
      if (stop && stop.estimated) {
        const old = vehicle.eta.signal_age > 45 ? ' · con señal de hace ' + vehicle.eta.signal_age + ' s' : '';
        return {
          tone: stop.late ? 'late' : 'live', title: 'Llega a ' + stop.name + ' ' + minutesText(stop.minutes),
          detail: clock(stop.estimated) + ' · ' + (stop.late ? 'atrasado ' + Math.round(stop.delay) + ' min' : 'a tiempo') + old,
        };
      }
      return { tone: 'info', title: 'Bus en recorrido', detail: (vehicle.eta && vehicle.eta.reason) || 'Esperando la primera posición' };
    }
    if (route.status !== 'activa') return { tone: 'warn', title: 'Ruta no disponible', detail: 'Temporalmente fuera de servicio' };
    return { tone: 'idle', title: departureText(route.next, now), detail: 'No hay un bus en recorrido ahora' };
  }

  /** Cómo va el conductor frente al horario de la próxima parada. */
  function pace(delay, tolerance) {
    if (delay > tolerance) return { tone: 'late', text: 'Vas ' + Math.round(delay) + ' min tarde' };
    if (delay < -tolerance) return { tone: 'early', text: 'Vas ' + Math.round(-delay) + ' min adelantado' };
    return { tone: 'live', text: 'Vas a tiempo' };
  }

  /** Avance por las paradas: una omitida ya quedó atrás, pero no cuenta como registrada. */
  function progress(stops) {
    const visited = stops.filter(s => s.state === 'visitada').length;
    const skipped = stops.filter(s => s.state === 'omitida').length;
    return {
      total: stops.length, visited, passed: visited + skipped,
      text: visited + ' de ' + stops.length + ' paradas registradas' + (skipped ? ' · ' + skipped + ' sin registro' : ''),
    };
  }

  root.AppLogic = {
    normalize, distance, metresText, minutesText, age, clock, departureText,
    searchRoutes, nearbyRoutes, stopOfInterest, routeSummary, pace, progress,
  };
})(typeof window === 'undefined' ? globalThis : window);
