/* Mapa del conductor: ruta, paradas por estado, bus, trazado recorrido e incidencias. */
(() => {
  'use strict';
  const M = window.AppShell;
  const COLORS = { route: '#0057ff', track: '#385072', incident: '#b42a2a' };

  /** Un mapa por contenedor; se crea al dibujar, cuando el contenedor ya es visible. */
  function create(id, noteId) {
    let map = null, layers = null, shown = null, bounds = [], bus = null, following = true;

    function init() {
      if (map) return true;
      if (!window.L) {
        M.$(noteId).textContent = 'No se pudo cargar el mapa. La información del recorrido sigue disponible.';
        return false;
      }
      map = L.map(id).setView([-1.249, -78.617], 12);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      }).addTo(map);
      layers = L.layerGroup().addTo(map);
      // Si la persona mueve el mapa, deja de seguir al bus.
      map.on('dragstart', () => { following = false; });
      return true;
    }

    const fit = () => {
      if (map && bounds.length) map.fitBounds(L.latLngBounds(bounds), { padding: [30, 30], maxZoom: 16 });
    };

    function draw(data) {
      if (!init()) return;
      map.invalidateSize();
      layers.clearLayers();
      const stops = data.stops.map(s => [s.lat, s.lng]);
      const path = data.path && data.path.length > 1 ? data.path : stops;
      // Discontinua: sin trazado por calles son rectas entre paradas.
      if (path.length > 1) {
        L.polyline(path, { color: COLORS.route, weight: 5, opacity: .75,
          dashArray: data.path && !data.approximate ? null : '8 7' }).addTo(layers);
      }
      const track = (data.track || []).map(p => [p.lat, p.lng]);
      if (track.length > 1) L.polyline(track, { color: COLORS.track, weight: 3 }).addTo(layers);
      data.stops.forEach((s, i) => L.marker([s.lat, s.lng], {
        icon: L.divIcon({ className: 'stop-marker ' + s.state + (s.id === data.nextId ? ' next' : ''),
          html: String(i + 1), iconSize: s.id === data.nextId ? [34, 34] : [26, 26] }),
        title: s.name, zIndexOffset: s.id === data.nextId ? 400 : 0,
      }).bindPopup(M.node('span', {}, s.name)).addTo(layers));
      (data.incidents || []).filter(i => i.lat && i.lng).forEach(i => L.circleMarker([i.lat, i.lng], {
        radius: 8, color: COLORS.incident, fillOpacity: .7,
      }).bindPopup(M.node('span', {}, i.type)).addTo(layers));
      bus = data.position ? [data.position.lat, data.position.lng] : null;
      if (bus) {
        L.marker(bus, { icon: L.divIcon({ className: 'bus-marker' + (data.position.stale ? ' stale' : ''),
          html: '', iconSize: [38, 38] }), zIndexOffset: 800, title: 'Bus' }).addTo(layers);
      }
      bounds = path.concat(track, bus ? [bus] : []);
      if (shown !== data.id) {
        shown = data.id; following = true; fit();
      } else if (following && bus && !map.getBounds().pad(-0.15).contains(bus)) {
        map.panTo(bus);
      }
    }

    return {
      draw,
      overview() { following = false; fit(); },
      center() {
        if (!map || !bus) return false;
        following = true; map.setView(bus, 16);
        return true;
      },
    };
  }

  window.AppMap = { create };
})();
