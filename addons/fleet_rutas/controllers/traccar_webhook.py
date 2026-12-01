# -*- coding: utf-8 -*-
"""
Traccar Webhook Controller
==========================
Recibe actualizaciones de posición GPS desde Traccar mediante HTTP POST,
valida el token secreto, persiste las posiciones en fleet.posicion.gps,
y actualiza los campos de última posición en fleet.vehicle.
"""
import json
import logging
import hmac
import hashlib
import os
from datetime import datetime, timezone

import psycopg2

from odoo import http
from odoo.http import request, Response

_logger = logging.getLogger(__name__)


def _identificadores(pos):
    """(id de la posición, id del dispositivo), o None si la posición no se puede atender."""
    position_id = pos.get("id")
    device_id = pos.get("deviceId")
    # El reenvío puede llegar con id 0: significa "todavía sin ID", no un duplicado.
    if isinstance(position_id, int) and position_id <= 0:
        position_id = None
    if position_id is not None and not isinstance(position_id, int):
        return None
    if not isinstance(device_id, int):
        return None
    return position_id, device_id


def _valores_posicion(pos, vehicle, recorrido, timestamp):
    attributes = pos.get("attributes", {})
    speed_knots = pos.get("speed", 0.0)
    return {
        "payload_origen": json.dumps(pos),
        "via": "reenvio",
        "vehicle_id": vehicle.id,
        "recorrido_id": recorrido.id if recorrido else False,
        "latitud": float(pos.get("latitude")),
        "longitud": float(pos.get("longitude")),
        "altitud": float(pos.get("altitude", 0.0)),
        # Velocidad: Traccar usa nudos; convertir a km/h
        "velocidad": float(speed_knots) * 1.852 if speed_knots else 0.0,
        "rumbo": float(pos.get("course", 0.0)),
        "precision": float(pos.get("accuracy", 0.0)),
        "timestamp": timestamp,
        "atributos_raw": json.dumps(attributes) if attributes else "{}",
    }


def _actualizar_vehiculo(vehicle, posicion):
    """Guarda la última posición en el vehículo, salvo que la lectura llegue atrasada."""
    if not vehicle.traccar_last_update or posicion["timestamp"] >= vehicle.traccar_last_update:
        vehicle.write({
            "traccar_last_latitude": posicion["latitud"],
            "traccar_last_longitude": posicion["longitud"],
            "traccar_last_speed": posicion["velocidad"],
            "traccar_last_update": posicion["timestamp"],
        })


def _detectar_desviacion(posicion):
    try:
        posicion.detectar_desviacion()
    except Exception as exc:  # noqa: BLE001
        _logger.warning(
            "Webhook Traccar: error en detectar_desviacion para posicion id=%s — %s",
            posicion.id,
            exc,
        )


class TraccarWebhookController(http.Controller):
    """Controlador HTTP para el webhook de Traccar."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_webhook_secret(self):
        """Recupera el secreto configurado en ir.config_parameter."""
        configured = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param("fleet_rutas.webhook_secret", "")
        )
        return configured or os.getenv("TRACCAR_WEBHOOK_SECRET", "")

    def _validate_secret(self, req_secret: str) -> bool:
        """
        Compara el token enviado con el secreto almacenado usando
        comparación de tiempo constante para evitar timing-attacks.
        """
        stored = self._get_webhook_secret()
        if not stored or not req_secret:
            return False
        return hmac.compare_digest(stored.strip(), req_secret.strip())

    # ------------------------------------------------------------------
    # Endpoint principal
    # ------------------------------------------------------------------

    @http.route(
        "/fleet_rutas/webhook/traccar",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def receive_traccar_positions(self, **kwargs):
        """
        Recibe el payload JSON de Traccar con posiciones GPS y las persiste en Odoo.

        Autenticación: token enviado en el header ``X-Traccar-Secret`` o como
        parámetro de query ``secret``.

        Respuesta exitosa::

            {"status": "ok", "processed": N}

        Respuesta de error::

            {"status": "error", "message": "..."}
        """
        # ── Autenticación ───────────────────────────────────────────────
        incoming_secret = (
            request.httprequest.headers.get("X-Traccar-Secret", "")
            or request.httprequest.args.get("secret", "")
        )
        if not self._validate_secret(incoming_secret):
            _logger.warning(
                "Webhook Traccar rechazado: token inválido. IP=%s",
                request.httprequest.remote_addr,
            )
            return self._json_response(
                {"status": "error", "message": "Unauthorized"}, status=401
            )

        # ── Parsear cuerpo ──────────────────────────────────────────────
        try:
            raw_body = request.httprequest.data
            if not raw_body:
                return self._json_response(
                    {"status": "error", "message": "Empty body"}, status=400
                )
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            _logger.exception("Webhook Traccar: error al parsear JSON — %s", exc)
            return self._json_response(
                {"status": "error", "message": "Invalid JSON"}, status=400
            )

        if not isinstance(payload, dict):
            return self._json_response({"status": "error", "message": "Expected JSON object"}, status=400)
        positions = payload.get("positions", [payload["position"]] if "position" in payload else [])
        if not isinstance(positions, list) or any(not isinstance(p, dict) for p in positions):
            return self._json_response(
                {"status": "error", "message": "Invalid payload: 'positions' must be a list"},
                status=400,
            )

        if not positions:
            return self._json_response({"status": "ok", "processed": 0})

        # ── Procesar posiciones ─────────────────────────────────────────
        try:
            processed = self._process_positions(positions)
        except psycopg2.OperationalError:
            raise  # Odoo reintenta la petición ante conflictos de concurrencia
        except Exception as exc:
            _logger.exception("Webhook Traccar: error inesperado procesando posiciones — %s", exc)
            return self._json_response(
                {"status": "error", "message": "Internal server error"}, status=500
            )

        return self._json_response({"status": "ok", "processed": processed})

    # ------------------------------------------------------------------
    # Lógica de procesamiento
    # ------------------------------------------------------------------

    def _process_positions(self, positions: list) -> int:
        """
        Itera las posiciones del payload, evita duplicados por
        ``traccar_position_id``, crea ``fleet.posicion.gps`` y actualiza
        ``fleet.vehicle``.

        :param positions: Lista de dicts tal como llegan de Traccar.
        :returns: Número de registros efectivamente procesados (no duplicados).
        """
        import odoo
        env = request.env(user=odoo.SUPERUSER_ID)

        PosicionGps = env["fleet.posicion.gps"].sudo()
        Vehicle = env["fleet.vehicle"].sudo()
        Recorrido = env["fleet.recorrido"].sudo()

        # Pre-cargar los traccar_position_id ya existentes para la sesión
        # (evita N consultas individuales para duplicados)
        incoming_pos_ids = [
            p["id"] for p in positions
            if isinstance(p.get("id"), int) and p["id"] > 0
        ]
        existing_pos_ids = set()
        if incoming_pos_ids:
            existing_records = PosicionGps.search(
                [("traccar_position_id", "in", incoming_pos_ids)],
                order="id asc",
            )
            existing_pos_ids = set(existing_records.mapped("traccar_position_id"))

        # Mapear device_id → vehicle (solo los que tienen tracking habilitado)
        vehicles_with_traccar = Vehicle.search(
            [("traccar_tracking_enabled", "=", True), ("traccar_device_id", "!=", False)]
        )
        device_vehicle_map = {v.traccar_device_id: v for v in vehicles_with_traccar}

        incoming_device_ids = {
            p.get("deviceId") for p in positions
            if isinstance(p.get("deviceId"), int)
        }
        # Un vehículo con seguimiento desactivado no es un dispositivo desconocido.
        known = Vehicle.with_context(active_test=False).search(
            [("traccar_device_id", "in", list(incoming_device_ids))])
        missing_device_ids = incoming_device_ids - set(known.mapped("traccar_device_id"))
        if missing_device_ids:
            try:
                env["fleet.traccar.sync"].sudo().sincronizar_dispositivos()
                vehicles_with_traccar = Vehicle.search(
                    [("traccar_tracking_enabled", "=", True), ("traccar_device_id", "!=", False)]
                )
                device_vehicle_map = {v.traccar_device_id: v for v in vehicles_with_traccar}
            except Exception as exc:
                _logger.warning(
                    "Webhook Traccar: no pudo descubrir dispositivos nuevos: %s",
                    exc,
                )

        processed = 0

        for pos in positions:
            try:
                with env.cr.savepoint():
                    processed += self._process_single_position(
                        env=env, PosicionGps=PosicionGps, Recorrido=Recorrido,
                        device_vehicle_map=device_vehicle_map,
                        existing_pos_ids=existing_pos_ids, pos=pos,
                    )
            except psycopg2.OperationalError:
                raise  # no descartar la posición por un conflicto con el cron
            except Exception as exc:  # noqa: BLE001
                _logger.error(
                    "Webhook Traccar: error procesando posición id=%s — %s",
                    pos.get("id"),
                    exc,
                    exc_info=True,
                )
                # Continuar con las demás posiciones
                continue

        if processed:
            try:
                env["bus.bus"].sudo().sendone("fleet_rutas/traccar", {
                    "event": "posicion",
                    "processed": processed,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
            except Exception as exc:
                _logger.debug("Webhook Traccar: no se pudo publicar evento bus: %s", exc)

        return processed

    def _process_single_position(
        self,
        env,
        PosicionGps,
        Recorrido,
        device_vehicle_map: dict,
        existing_pos_ids: set,
        pos: dict,
    ) -> int:
        """
        Procesa una única posición de Traccar.

        :returns: 1 si se creó el registro, 0 si era duplicado o no aplica.
        """
        identificadores = _identificadores(pos)
        if identificadores is None:
            _logger.debug(
                "Webhook Traccar: posición ignorada (sin id o deviceId válido): %s", pos
            )
            return 0
        traccar_position_id, device_id = identificadores

        # ── Duplicado ───────────────────────────────────────────────────
        if traccar_position_id in existing_pos_ids:
            _logger.debug(
                "Webhook Traccar: posición duplicada traccar_position_id=%s, omitiendo.",
                traccar_position_id,
            )
            return 0

        # ── Vehículo ────────────────────────────────────────────────────
        vehicle = device_vehicle_map.get(device_id)
        if not vehicle:
            _logger.debug(
                "Webhook Traccar: no se encontró vehículo con traccar_device_id=%s.", device_id
            )
            return 0

        # ── Extraer campos ──────────────────────────────────────────────
        latitude = pos.get("latitude")
        longitude = pos.get("longitude")
        # Timestamp: preferir fixTime, luego deviceTime, luego serverTime
        timestamp_str = pos.get("fixTime") or pos.get("deviceTime") or pos.get("serverTime")
        timestamp = self._parse_iso_datetime(timestamp_str)

        if latitude is None or longitude is None or timestamp is None or pos.get("valid") is False:
            _logger.warning(
                "Webhook Traccar: posición id=%s sin lat/lon, omitida.", traccar_position_id
            )
            return 0

        existente = PosicionGps.buscar_equivalente(
            vehicle.id, timestamp, float(latitude), float(longitude), traccar_position_id)
        if existente:
            # También llegó por el reenvío: queda constancia de que esa vía funciona.
            if existente.via != 'reenvio':
                existente.via = 'reenvio'
            return 0

        # ── Buscar recorrido activo ─────────────────────────────────────
        recorrido = Recorrido.search(
            [
                ("vehicle_id", "=", vehicle.id),
                ("estado", "=", "en_curso"),
                ("fecha_inicio_real", "<=", timestamp),
            ],
            limit=1,
            order="fecha_inicio desc",
        )

        # ── Crear fleet.posicion.gps ────────────────────────────────────
        vals_posicion = _valores_posicion(pos, vehicle, recorrido, timestamp)
        # Sin ID se omite el campo (queda NULL) para no chocar con la restricción única.
        if traccar_position_id:
            vals_posicion["traccar_position_id"] = traccar_position_id
        new_pos = PosicionGps.create(vals_posicion)
        if traccar_position_id:
            existing_pos_ids.add(traccar_position_id)

        _actualizar_vehiculo(vehicle, vals_posicion)

        # ── Detección de desviación (si hay recorrido activo) ───────────
        if recorrido:
            _detectar_desviacion(new_pos)

        _logger.debug(
            "Webhook Traccar: posición id=%s procesada para vehículo id=%s.",
            traccar_position_id,
            vehicle.id,
        )
        return 1

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_iso_datetime(value: str):
        """
        Parsea una cadena ISO 8601 a datetime naive UTC.
        Devuelve None si el valor es inválido.
        """
        if not value:
            return None
        from datetime import datetime, timezone

        formats = [
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y-%m-%dT%H:%M:%S%z",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(value, fmt)
                if dt.tzinfo is not None:
                    dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
                return dt
            except ValueError:
                continue
        _logger.warning("Webhook Traccar: no se pudo parsear timestamp '%s'", value)
        return None

    @staticmethod
    def _json_response(data: dict, status: int = 200) -> Response:
        """Construye una respuesta HTTP con Content-Type application/json."""
        body = json.dumps(data)
        return Response(
            body,
            status=status,
            headers=[
                ("Content-Type", "application/json"),
                ("Content-Length", str(len(body.encode("utf-8")))),
            ],
        )
