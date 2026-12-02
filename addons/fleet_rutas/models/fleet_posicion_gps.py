# -*- coding: utf-8 -*-
"""
Modelo fleet.posicion.gps — Registro histórico de posiciones GPS de los vehículos
durante un recorrido, sincronizadas desde Traccar.
"""
import json
import logging
import math
from datetime import datetime, timedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .fleet_algoritmos import episodios_desvio

INCIDENCIA = 'fleet.incidencia'

_logger = logging.getLogger(__name__)


def _severidad_desvio(distancia):
    if distancia > 400:
        return 'alta'
    return 'media' if distancia > 200 else 'baja'


def _referencias_paradas(linea, paradas):
    """Dónde cae cada parada sobre el trazado, en el orden de la ruta."""
    from .fleet_algoritmos import proyectar_en_polilinea
    referencias, previo = {}, 0.0
    for parada in paradas:
        avance, separacion = proyectar_en_polilinea(parada.latitud, parada.longitud, linea, previo)
        previo = previo if avance is None else avance
        referencias[parada.id] = {'id': parada.id, 'avance': previo, 'separacion': separacion,
                                  'radio': parada.radio_proximidad_m}
    return referencias


def _lectura_en_radio(parada, lecturas):
    """(distancia, lectura) de la primera lectura dentro del radio de la parada, o None."""
    from .fleet_algoritmos import haversine_distance_m
    for lectura in lecturas:
        distancia = haversine_distance_m(lectura.latitud, lectura.longitud, parada.latitud, parada.longitud)
        if distancia <= parada.radio_proximidad_m:
            return distancia, lectura
    return None


class FleetPosicionGps(models.Model):
    _name = 'fleet.posicion.gps'
    _description = 'Posición GPS Registrada'
    _order = 'timestamp desc'
    _rec_name = 'timestamp'

    recorrido_id = fields.Many2one(
        comodel_name='fleet.recorrido',
        string='Recorrido',
        required=False,
        ondelete='cascade',
        index=True,
    )
    vehicle_id = fields.Many2one(
        comodel_name='fleet.vehicle',
        string='Vehículo',
        required=True,
        index=True,
    )
    timestamp = fields.Datetime(
        string='Timestamp GPS',
        required=True,
        index=True,
    )
    latitud = fields.Float(
        string='Latitud',
        required=True,
        digits=(10, 7),
    )
    longitud = fields.Float(
        string='Longitud',
        required=True,
        digits=(10, 7),
    )
    velocidad_kmh = fields.Float(
        string='Velocidad (km/h)',
        digits=(10, 2),
        default=0.0,
    )
    velocidad = fields.Float(
        string='Velocidad Alias',
        digits=(10, 2),
        related='velocidad_kmh',
        readonly=False,
        store=True,
    )
    altitud_m = fields.Float(
        string='Altitud (m)',
        digits=(10, 2),
        default=0.0,
    )
    altitud = fields.Float(
        string='Altitud Alias',
        digits=(10, 2),
        related='altitud_m',
        readonly=False,
        store=True,
    )
    precision_m = fields.Float(
        string='Precisión GPS (m)',
        digits=(10, 2),
        default=0.0,
    )
    precision = fields.Float(
        string='Precisión Alias',
        digits=(10, 2),
        related='precision_m',
        readonly=False,
        store=True,
    )
    rumbo = fields.Float(
        string='Rumbo / Curso',
        digits=(10, 2),
        default=0.0,
    )
    atributos_raw = fields.Text(
        string='Atributos Raw (JSON)',
        default='{}',
    )
    payload_origen = fields.Text(string='Posición original Traccar', readonly=True)
    traccar_position_id = fields.Integer(
        string='ID Posición Traccar',
        index=True,
        help='ID de posición en Traccar para evitar duplicados',
    )
    via = fields.Selection(
        [('reenvio', 'Reenvío de Traccar'), ('consulta', 'Consulta periódica'), ('historial', 'Importación de historial')],
        string='Vía de recepción', readonly=True, index=True)
    avance_m = fields.Float(
        string='Avance sobre la ruta (m)', default=-1, readonly=True,
        help='Metros recorridos sobre el trazado. -1: fuera de la ruta o sin calcular.')
    es_desviacion = fields.Boolean(
        string='¿Es Desviación de Ruta?',
        default=False,
        index=True,
    )
    distancia_ruta_m = fields.Float(
        string='Distancia a Ruta Base (m)',
        digits=(10, 2),
        default=0.0,
        help='Distancia mínima en metros al corredor geográfico de la ruta.',
    )
    fuente = fields.Selection(
        selection=[
            ('traccar', 'Traccar API'),
            ('manual', 'Manual'),
            ('simulado', 'Simulado'),
        ],
        string='Fuente',
        default='traccar',
        required=True,
    )

    _sql_constraints = [
        (
            'posicion_traccar_unique',
            'UNIQUE(traccar_position_id)',
            'Ya existe una posición registrada con este ID de Traccar.',
        ),
    ]

    @api.constrains('latitud', 'longitud', 'velocidad_kmh', 'recorrido_id', 'vehicle_id')
    def _check_datos_gps(self):
        for pos in self:
            if not math.isfinite(pos.latitud) or not math.isfinite(pos.longitud) or not -90 <= pos.latitud <= 90 or not -180 <= pos.longitud <= 180:
                raise ValidationError('Coordenadas GPS inválidas.')
            if not math.isfinite(pos.velocidad_kmh) or pos.velocidad_kmh < 0:
                raise ValidationError('Velocidad GPS inválida.')
            if pos.recorrido_id and pos.recorrido_id.vehicle_id != pos.vehicle_id:
                raise ValidationError('La posición y el recorrido deben pertenecer al mismo vehículo.')

    @api.model
    def buscar_equivalente(self, vehicle_id, timestamp, latitud, longitud, traccar_id=None):
        """
        Busca la misma lectura GPS ya guardada.

        Dos registros son la misma lectura si coinciden vehículo, segundo y
        coordenadas, aunque Traccar les asigne ID distintos: el teléfono reintenta
        el envío y cada intento recibe uno nuevo. El reenvío puede además entregar
        ``id = 0``; si luego llega el ID real, se completa en el registro.
        """
        segundo = timestamp.replace(microsecond=0)
        candidatas = self.search([
            ('vehicle_id', '=', vehicle_id),
            ('timestamp', '>=', segundo),
            ('timestamp', '<', segundo + timedelta(seconds=1)),
        ])
        for candidata in candidatas:
            if (math.isclose(candidata.latitud, latitud, rel_tol=0, abs_tol=1e-6)
                    and math.isclose(candidata.longitud, longitud, rel_tol=0, abs_tol=1e-6)):
                if traccar_id and not candidata.traccar_position_id:
                    candidata.write({'traccar_position_id': traccar_id})
                return candidata
        return self.browse()

    def detectar_desviacion(self):
        """
        Evalúa si la posición actual se aparta del corredor geográfico de la ruta
        asociada al recorrido activo, y verifica el paso por paradas.
        """
        for pos in self:
            if not pos.recorrido_id:
                continue
            recorrido = pos.recorrido_id
            paradas = recorrido.ruta_id.parada_ids.sorted('secuencia')
            if len(paradas) >= 2:
                from .fleet_algoritmos import detectar_desviacion
                polyline = recorrido.ruta_id.puntos_referencia()
                resultado = detectar_desviacion(pos.latitud, pos.longitud, polyline, umbral_m=100.0)
                pos.write({
                    'es_desviacion': resultado['es_desviacion'],
                    'distancia_ruta_m': resultado['distancia_m'],
                })
                if resultado['es_desviacion']:
                    pos._registrar_episodio_desviacion(recorrido)
            pos._verificar_paradas(recorrido, pos)

    @api.model
    def registrar_posicion(self, recorrido_id, vehicle_id, timestamp, latitud, longitud,
                           velocidad_kmh=0.0, altitud_m=0.0, precision_m=0.0,
                           traccar_position_id=None, fuente='traccar'):
        """
        Método de conveniencia para registrar una posición GPS evitando duplicados.
        Retorna el registro creado o el existente si ya estaba registrado.
        """
        if traccar_position_id:
            existente = self.search([
                ('traccar_position_id', '=', traccar_position_id)
            ], limit=1)
            if existente:
                return existente

        recorrido = self.env['fleet.recorrido'].browse(recorrido_id)
        if recorrido_id and not recorrido.exists():
            _logger.warning('Intento de registrar posición para recorrido inexistente ID=%s', recorrido_id)
            return self.browse()

        vals = {
            'recorrido_id': recorrido_id,
            'vehicle_id': vehicle_id,
            'timestamp': timestamp,
            'latitud': latitud,
            'longitud': longitud,
            'velocidad_kmh': velocidad_kmh,
            'altitud_m': altitud_m,
            'precision_m': precision_m,
            'fuente': fuente,
        }
        if traccar_position_id:
            vals['traccar_position_id'] = traccar_position_id

        posicion = self.create(vals)
        if recorrido_id:
            posicion.detectar_desviacion()

        return posicion

    def _registrar_episodio_desviacion(self, recorrido):
        """
        Registra una incidencia por cada episodio de desvío confirmado que contenga
        esta posición. Reprocesar o recibir posiciones tardías no la duplica.
        """
        self.ensure_one()
        self.flush_model(['recorrido_id', 'timestamp', 'es_desviacion', 'distancia_ruta_m',
                          'latitud', 'longitud'])
        self.env.cr.execute(
            '''SELECT id, timestamp, es_desviacion, distancia_ruta_m, latitud, longitud
                 FROM fleet_posicion_gps WHERE recorrido_id = %s ORDER BY timestamp, id''',
            [recorrido.id])
        filas = self.env.cr.fetchall()
        for inicio, fin in episodios_desvio([(f[1], bool(f[2])) for f in filas]):
            tramo = filas[inicio:fin + 1]
            if not any(f[0] == self.id for f in tramo):
                continue
            peor = max((f for f in tramo if f[2]), key=lambda f: f[3])
            distancia = peor[3]
            severidad = _severidad_desvio(distancia)
            valores = {
                'severidad': severidad,
                'latitud': peor[4],
                'longitud': peor[5],
                'descripcion': f'Desvío de la ruta: hasta {distancia:.0f} m del corredor.',
                'valor_detectado': distancia,
            }
            existente = self.env[INCIDENCIA].search([
                ('recorrido_id', '=', recorrido.id), ('tipo', '=', 'desviacion'),
                ('timestamp', '>=', tramo[0][1]), ('timestamp', '<=', tramo[-1][1])], limit=1)
            if not existente:
                self.env[INCIDENCIA].create(dict(
                    valores, recorrido_id=recorrido.id, tipo='desviacion',
                    timestamp=tramo[0][1], valor_esperado=100.0, unidad='m'))
            elif distancia > existente.valor_detectado:
                existente.write(valores)

    def _verificar_paradas(self, recorrido, posicion):
        """
        Marca las paradas por las que pasó el vehículo: las cruzadas entre esta
        lectura y sus vecinas (hora interpolada) y las que la tienen dentro de su radio.
        """
        from .fleet_paso import avance_en_ruta
        linea = recorrido.ruta_id.puntos_referencia()
        referencias = _referencias_paradas(linea, recorrido.paradas_del_recorrido())

        vecina = [('recorrido_id', '=', recorrido.id), ('id', '!=', posicion.id)]
        anterior = self.search(vecina + [('timestamp', '<', posicion.timestamp)],
                               order='timestamp desc, id desc', limit=1)
        conocida = self.search(vecina + [('timestamp', '<', posicion.timestamp), ('avance_m', '>=', 0)],
                               order='timestamp desc, id desc', limit=1)
        avance = avance_en_ruta(
            linea, posicion.latitud, posicion.longitud,
            previo=conocida.avance_m if conocida else None,
            segundos=(posicion.timestamp - conocida.timestamp).total_seconds() if conocida else None)
        posicion.avance_m = -1 if avance is None else avance

        # Una lectura atrasada también cierra el tramo con la lectura posterior.
        siguiente = self.search(vecina + [('timestamp', '>', posicion.timestamp)],
                                order='timestamp, id', limit=1)
        for desde, hasta in ((anterior, posicion), (posicion, siguiente)):
            if desde and hasta:
                self._marcar_cruzadas(recorrido, desde, hasta, referencias)
        self._marcar_en_radio(recorrido, posicion, avance, referencias)

    def _marcar_cruzadas(self, recorrido, desde, hasta, referencias):
        """Paradas que quedaron entre dos lecturas seguidas."""
        from .fleet_paso import paradas_cruzadas
        tramo = [{'timestamp': p.timestamp, 'lat': p.latitud, 'lon': p.longitud,
                  'avance': p.avance_m if p.avance_m >= 0 else None} for p in (desde, hasta)]
        for parada_id, momento in paradas_cruzadas(tramo[0], tramo[1], list(referencias.values())):
            cumplimiento = recorrido.cumplimiento_parada_ids.filtered(
                lambda c, buscada=parada_id: c.parada_id.id == buscada and not c.cumplida)
            if not cumplimiento or recorrido._es_destino_sin_recorrer(cumplimiento.parada_id):
                continue
            dentro = _lectura_en_radio(cumplimiento.parada_id, (desde, hasta))
            # Si una de las dos lecturas ya está dentro del radio, la hora es medida.
            if dentro:
                distancia, lectura = dentro
                self._marcar_visita(recorrido, cumplimiento, lectura.timestamp, distancia, lectura, False)
            else:
                self._marcar_visita(recorrido, cumplimiento, momento,
                                    referencias[parada_id]['separacion'], hasta, True)

    def _marcar_en_radio(self, recorrido, posicion, avance, referencias):
        """Paradas pendientes que tienen la lectura actual dentro de su radio."""
        from .fleet_algoritmos import haversine_distance_m
        from .fleet_paso import compatible_con_avance
        for cumplimiento in recorrido.cumplimiento_parada_ids.filtered(lambda c: not c.cumplida):
            parada = cumplimiento.parada_id
            dist = haversine_distance_m(
                posicion.latitud, posicion.longitud, parada.latitud, parada.longitud)
            if dist > parada.radio_proximidad_m or parada.id not in referencias:
                continue
            if not compatible_con_avance(avance, referencias[parada.id]['avance'], parada.radio_proximidad_m):
                continue
            if recorrido._es_destino_sin_recorrer(parada):
                continue
            self._marcar_visita(recorrido, cumplimiento, posicion.timestamp, dist, posicion, False)

    def _marcar_visita(self, recorrido, cumplimiento, momento, distancia, posicion, estimada):
        """Registra la llegada a una parada y actualiza sus incidencias."""
        parada = cumplimiento.parada_id
        retraso_min = 0
        if recorrido.fecha_inicio:
            diff_seg = (momento - recorrido.hora_programada(parada)).total_seconds()
            retraso_min = round(diff_seg / 60, 2)

        cumplimiento.write({
            'cumplida': True,
            'timestamp_llegada': momento,
            'distancia_minima_m': round(distancia, 2),
            'posicion_id': posicion.id,
            'retraso_min': retraso_min,
            'llegada_estimada': estimada,
        })
        incidencias = self.env[INCIDENCIA]
        previas = incidencias.search([('recorrido_id', '=', recorrido.id),
                                      ('parada_id', '=', parada.id), ('resuelta', '=', False)])
        if retraso_min > parada.tolerancia_min:
            incidencias.registrar_en_parada(recorrido, parada, 'retraso', {
                'timestamp': momento,
                'descripcion': f'Retraso en {parada.name}: {retraso_min} minutos.'
                               + (' Hora estimada entre dos posiciones.' if estimada else ''),
                'valor_detectado': retraso_min, 'valor_esperado': parada.tolerancia_min,
                'unidad': 'min'})
        # Una parada dada por omitida que finalmente se visitó queda resuelta.
        previas.filtered(lambda i: i.tipo == 'parada_omitida').write(
            {'resuelta': True, 'notas_resolucion': 'La parada se visitó después.'})
        _logger.info(
            'Parada "%s" cumplida para recorrido %s (distancia: %.1f m, retraso: %d min, estimada: %s)',
            parada.name, recorrido.name, distancia, retraso_min, estimada,
        )
