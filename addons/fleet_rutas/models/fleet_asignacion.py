# -*- coding: utf-8 -*-
"""Programación validada de recorridos, usada por Asignaciones y por el monitoreo."""
import uuid
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .fleet_asignacion_reglas import (
    HORARIO_MAX_DIAS, HORARIO_MAX_RECORRIDOS, HORARIO_MAX_SALIDAS, duracion_min, es_pasado,
    fechas_horario, fin_ocupado, se_solapan)
from .fleet_tiempo import a_local, a_utc

EL_VEHICULO = 'El vehículo'
EL_CONDUCTOR = 'El conductor'


def _exigir_sin_cruce(aceptados, vehiculo, conductor, inicio, fin):
    """Dos salidas del mismo horario tampoco pueden compartir vehículo ni conductor."""
    for otro in aceptados:
        repetido = None
        if otro['vehiculo'] == vehiculo:
            repetido = EL_VEHICULO
        elif conductor and otro['conductor'] == conductor:
            repetido = EL_CONDUCTOR
        if repetido and se_solapan(inicio, fin, otro['inicio'], otro['fin']):
            raise UserError('%s ya tiene en este horario la salida de las %s.' % (repetido, otro['fila']['hora']))


class FleetRecorridoAsignacion(models.Model):
    _inherit = 'fleet.recorrido'

    # Une los recorridos creados juntos desde un horario repetido.
    serie = fields.Char(string='Horario', index=True, readonly=True, copy=False)

    @api.model
    def guardar_asignacion(self, datos, recorrido_id=False):
        """
        Crea o modifica un recorrido programado y devuelve su id.

        datos: ruta_id, vehicle_id, fecha_inicio (UTC) y conductor_id.
        Rechaza rutas o vehículos no utilizables, salidas pasadas y cruces de
        horario del vehículo o del conductor.
        """
        actual = self.browse(recorrido_id).exists() if recorrido_id else self.browse()
        if recorrido_id and not actual:
            raise UserError('El recorrido ya no existe.')
        if actual and actual.estado != 'programado':
            raise UserError('Solo se puede modificar un recorrido programado.')

        ruta = self.env['fleet.ruta'].browse(int(datos.get('ruta_id') or 0)).exists()
        vehiculo = self.env['fleet.vehicle'].browse(int(datos.get('vehicle_id') or 0)).exists()
        conductor = self.env['res.users'].browse(int(datos.get('conductor_id') or 0)).exists()
        inicio = fields.Datetime.to_datetime(datos.get('fecha_inicio') or False)
        if not ruta or not vehiculo or not inicio:
            raise UserError('Indique la ruta, el vehículo y la fecha y hora de salida.')
        # La asignación rápida del monitoreo inicia el viaje sin elegir conductor.
        if not conductor and not self.env.context.get('sin_conductor'):
            raise UserError('Indique el conductor del recorrido.')
        fin = self._validar_salida(ruta, vehiculo, conductor, inicio, actual, fields.Datetime.now())

        valores = {'ruta_id': ruta.id, 'vehicle_id': vehiculo.id, 'conductor_id': conductor.id,
                   'fecha_inicio': inicio, 'fecha_fin_estimada': fin}
        if actual:
            actual.write(valores)
            return actual.id
        return self.create(valores).id

    @api.model
    def _validar_salida(self, ruta, vehiculo, conductor, inicio, actual, ahora):
        """Comprueba una salida y devuelve su fin estimado; si no es válida, explica por qué."""
        paradas = ruta.parada_ids.sorted('secuencia')
        if ruta.estado != 'activa' or len(paradas) < 2:
            raise UserError('La ruta debe estar activa y tener al menos dos paradas.')
        if not vehiculo.traccar_tracking_enabled:
            raise UserError('El vehículo no tiene seguimiento GPS activado.')
        if (not actual or actual.fecha_inicio != inicio) and es_pasado(inicio, ahora):
            raise UserError('La salida no puede estar en el pasado.')
        fin = inicio + timedelta(minutes=duracion_min(
            ruta.duracion_estimada_min, paradas.mapped('minutos_desde_salida')))

        # Dos asignaciones simultáneas del mismo vehículo se revisan una tras otra.
        self.env.cr.execute('SELECT id FROM fleet_vehicle WHERE id = %s FOR UPDATE', [vehiculo.id])
        self._comprobar_cruce('vehicle_id', vehiculo, EL_VEHICULO, inicio, fin, actual, ahora)
        if conductor:
            self._comprobar_cruce('conductor_id', conductor, EL_CONDUCTOR, inicio, fin, actual, ahora)
        return fin

    # ── Horario repetido ─────────────────────────────────────────────────

    def _leer_horario(self, datos):
        """Ruta, fechas de servicio y salidas del horario, ya comprobadas."""
        ruta = self.env['fleet.ruta'].browse(int(datos.get('ruta_id') or 0)).exists()
        try:
            desde = fields.Date.to_date(datos.get('desde') or False)
            hasta = fields.Date.to_date(datos.get('hasta') or False)
            dias = {int(d) for d in datos.get('dias') or []}
            excluidas = {fields.Date.to_date(f) for f in datos.get('excluir') or []}
            salidas = [(datetime.strptime(s['hora'], '%H:%M').time(),
                        self.env['fleet.vehicle'].browse(int(s.get('vehicle_id') or 0)).exists(),
                        self.env['res.users'].browse(int(s.get('conductor_id') or 0)).exists())
                       for s in datos.get('salidas') or []]
        except (KeyError, TypeError, ValueError):
            raise UserError('Revise las fechas y las horas del horario.')
        if not ruta or not desde or not hasta or not dias or not salidas:
            raise UserError('Indique la ruta, las fechas, los días y al menos una salida.')
        self._exigir_responsables(salidas)
        if hasta < desde or (hasta - desde).days >= HORARIO_MAX_DIAS:
            raise UserError('El periodo debe tener entre 1 y %d días.' % HORARIO_MAX_DIAS)
        if len(salidas) > HORARIO_MAX_SALIDAS:
            raise UserError('Máximo %d salidas por día.' % HORARIO_MAX_SALIDAS)
        fechas = fechas_horario(desde, hasta, dias, excluidas)
        if len(fechas) * len(salidas) > HORARIO_MAX_RECORRIDOS:
            raise UserError('Son más de %d recorridos: acorte el periodo.' % HORARIO_MAX_RECORRIDOS)
        return ruta, fechas, salidas

    def _exigir_responsables(self, salidas):
        if any(not vehiculo for _hora, vehiculo, _conductor in salidas):
            raise UserError('Cada salida necesita un vehículo.')
        if not self.env.context.get('sin_conductor') and any(not conductor for _h, _v, conductor in salidas):
            raise UserError('Cada salida necesita un conductor.')

    def _revisar_salidas(self, ruta, fechas, salidas):
        """Separa las salidas que se pueden crear de las que no, con su motivo."""
        ahora = fields.Datetime.now()
        aceptados, omitidos = [], []
        for fecha in fechas:
            for hora, vehiculo, conductor in sorted(salidas, key=lambda s: s[0]):
                inicio = a_utc(datetime.combine(fecha, hora), ruta.zona_horaria)
                fila = {'fecha': fields.Date.to_string(fecha), 'hora': hora.strftime('%H:%M')}
                try:
                    fin = self._validar_salida(ruta, vehiculo, conductor, inicio, self.browse(), ahora)
                    _exigir_sin_cruce(aceptados, vehiculo, conductor, inicio, fin)
                except UserError as exc:
                    motivo = exc.args[0]
                    omitidos.append(dict(fila, motivo=motivo,
                                         ocupado=motivo.startswith((EL_VEHICULO + ' ya', EL_CONDUCTOR + ' ya'))))
                    continue
                aceptados.append({'fila': fila, 'vehiculo': vehiculo, 'conductor': conductor,
                                  'inicio': inicio, 'fin': fin})
        return aceptados, omitidos

    def _crear_serie(self, ruta, aceptados, omitidos, solo_libres):
        if not aceptados:
            raise UserError('Ninguna salida del horario se puede crear.')
        cruces = [o for o in omitidos if o['ocupado']]
        if cruces and not solo_libres:
            raise UserError('Hay %d salidas en horarios ocupados. Primera: %s %s. %s' % (
                len(cruces), cruces[0]['fecha'], cruces[0]['hora'], cruces[0]['motivo']))
        serie = uuid.uuid4().hex
        self.create([{
            'ruta_id': ruta.id, 'vehicle_id': a['vehiculo'].id, 'conductor_id': a['conductor'].id,
            'fecha_inicio': a['inicio'], 'fecha_fin_estimada': a['fin'], 'serie': serie,
        } for a in aceptados])
        return serie

    @api.model
    def programar_horario(self, datos, simular=False):
        """
        Crea un recorrido por cada salida y día de servicio. Lo que no sea válido no se
        crea y se informa con su motivo; con ``simular`` solo se informa.

        datos: ruta_id, desde, hasta (AAAA-MM-DD, hora local de la ruta), dias (0 = lunes),
        excluir (fechas) y salidas [{hora 'HH:MM', vehicle_id, conductor_id}].
        """
        self.check_access_rights('create')
        ruta, fechas, salidas = self._leer_horario(datos)
        aceptados, omitidos = self._revisar_salidas(ruta, fechas, salidas)
        serie = False if simular else self._crear_serie(ruta, aceptados, omitidos, datos.get('solo_libres'))
        return {
            'crear': len(aceptados), 'omitidos': omitidos, 'serie': serie,
            'recorridos': [dict(a['fila'],
                                vehiculo=a['vehiculo'].license_plate or a['vehiculo'].display_name,
                                conductor=a['conductor'].name or '') for a in aceptados],
        }

    @api.model
    def anular_serie(self, recorrido_id):
        """Anula este recorrido y los siguientes del mismo horario que no hayan iniciado."""
        actual = self.browse(int(recorrido_id)).exists()
        if not actual or not actual.serie:
            raise UserError('El recorrido no pertenece a un horario.')
        siguientes = self.search([
            ('serie', '=', actual.serie), ('estado', '=', 'programado'), ('fecha_fin_real', '=', False),
            ('fecha_inicio', '>=', actual.fecha_inicio)])
        for recorrido in siguientes:
            recorrido.action_cancelar()
        return len(siguientes)

    @api.model
    def _comprobar_cruce(self, campo, registro, sujeto, inicio, fin, actual, ahora):
        otros = self.search([
            (campo, '=', registro.id), ('id', '!=', actual.id or 0),
            ('estado', 'in', ['programado', 'en_curso']),
            # Un recorrido ya cerrado en tiempo real no ocupa al vehículo.
            ('fecha_fin_real', '=', False),
            ('fecha_inicio', '<', fin),
        ])
        for otro in otros:
            hasta = fin_ocupado(otro.fecha_inicio, otro.fecha_fin_estimada,
                                otro.estado == 'en_curso', ahora)
            if se_solapan(inicio, fin, otro.fecha_inicio, hasta):
                raise UserError('%s ya está asignado: %s.' % (sujeto, self._describir_ocupado(otro, hasta)))

    @api.model
    def _describir_ocupado(self, recorrido, hasta):
        """El horario que ocupa al vehículo o al conductor, en la hora local de la ruta."""
        desde, hasta = (a_local(m, recorrido.ruta_id.zona_horaria) for m in (recorrido.fecha_inicio, hasta))
        detalle = ['bus %s' % (recorrido.vehicle_id.license_plate or recorrido.vehicle_id.display_name)]
        if recorrido.conductor_id:
            detalle.append('conductor %s' % recorrido.conductor_id.name)
        return '%s de %s a %s, ruta "%s" (%s)' % (
            desde.strftime('%d/%m/%Y'), desde.strftime('%H:%M'), hasta.strftime('%H:%M'),
            recorrido.ruta_id.name, ', '.join(detalle))

    @api.constrains('fecha_inicio', 'fecha_fin_estimada', 'vehicle_id', 'conductor_id', 'estado')
    def _check_horario_libre(self):
        """Ninguna vía de programación (tampoco la ficha) admite un horario ocupado."""
        ahora = fields.Datetime.now()
        for r in self:
            # Los datos simulados y los registros ya vencidos no son programación nueva.
            if r.estado != 'programado' or r.simulado or es_pasado(r.fecha_inicio, ahora):
                continue
            paradas = r.ruta_id.parada_ids.sorted('secuencia')
            fin = r.fecha_fin_estimada or r.fecha_inicio + timedelta(minutes=duracion_min(
                r.ruta_id.duracion_estimada_min, paradas.mapped('minutos_desde_salida')))
            self._comprobar_cruce('vehicle_id', r.vehicle_id, EL_VEHICULO, r.fecha_inicio, fin, r, ahora)
            if r.conductor_id:
                self._comprobar_cruce('conductor_id', r.conductor_id, EL_CONDUCTOR, r.fecha_inicio, fin, r, ahora)
