# -*- coding: utf-8 -*-
"""
Datos que no pueden repetirse en vehículos y rutas, y vehículos sin conductor fijo.

La comparación ignora mayúsculas y espacios sobrantes; en placa, chasis e identificador
GPS ignora además guiones y puntos («PBA-1234» y «pba 1234» son la misma placa).
Cada campo avisa al escribirlo en el formulario y se vuelve a comprobar al guardar.
"""
import re

from odoo import api, models
from odoo.exceptions import ValidationError

# campo: (nombre para el aviso, es un identificador)
UNICOS_VEHICULO = {
    'license_plate': ('la placa', True),
    'vin_sn': ('el número de chasis', True),
    'traccar_unique_id': ('el identificador GPS', True),
    'traccar_device_id': ('el ID de dispositivo Traccar', True),
}
UNICOS_RUTA = {
    'name': ('el nombre de ruta', False),
    'code': ('el código de ruta', False),
}
# El conductor se elige en cada recorrido, no en la ficha del vehículo.
CONDUCTOR_VEHICULO = ('driver_id', 'future_driver_id', 'next_assignation_date')
# Placa ecuatoriana: tres letras, guion y cuatro números.
PLACA_ECUADOR = re.compile(r'[A-Z]{3}-\d{4}', re.ASCII)
FORMATO_PLACA = 'La placa debe tener tres letras mayúsculas, un guion y cuatro números (ABC-1234).'


def mayusculas(valores):
    """La placa se guarda en mayúsculas y sin espacios sobrantes."""
    if isinstance(valores.get('license_plate'), str):
        return dict(valores, license_plate=valores['license_plate'].strip().upper())
    return valores


def clave(valor, identificador=False):
    texto = ' '.join(str(valor or '').split()).casefold()
    return re.sub(r'[\s\-.]', '', texto) if identificador else texto


def repetido(modelo, campo, valor, excluir=(), identificador=False):
    """Otro registro (incluidos los archivados) con el mismo dato, o None."""
    buscada = clave(valor, identificador)
    if not buscada:
        return None
    otros = modelo.sudo().with_context(active_test=False).search([(campo, '!=', False)])
    return next((r for r in otros
                 if r.id not in excluir and clave(r[campo], identificador) == buscada), None)


def _mensaje(registro, campo, reglas):
    """Texto del problema si otro registro ya usa ese dato."""
    nombre, identificador = reglas[campo]
    otro = repetido(registro.env[registro._name], campo, registro[campo],
                    registro._origin.ids, identificador)
    if otro:
        return 'Ya existe %s «%s» en %s.' % (nombre, registro[campo], otro.display_name)
    return None


def _exigir(registros, reglas, campos):
    for registro in registros:
        for campo in campos:
            problema = _mensaje(registro, campo, reglas)
            if problema:
                raise ValidationError(problema)


def _avisar(registro, reglas):
    problemas = [p for p in (_mensaje(registro, campo, reglas) for campo in reglas) if p]
    if problemas:
        return {'warning': {'title': 'Dato repetido',
                            'message': '\n'.join(problemas) + '\nCámbielo para poder guardar.'}}
    return None


class FleetVehicleUnico(models.Model):
    _inherit = 'fleet.vehicle'

    @api.constrains('license_plate', 'vin_sn', 'traccar_unique_id')
    def _check_datos_unicos(self):
        # El ID de dispositivo ya lo comprueba fleet_traccar.
        _exigir(self, UNICOS_VEHICULO, ('license_plate', 'vin_sn', 'traccar_unique_id'))

    @api.constrains('license_plate')
    def _check_formato_placa(self):
        # Los procesos internos (sincronización con Traccar, datos de demostración) usan el
        # superusuario y conservan sus identificadores; se exige a lo que escriben las personas.
        if self.env.su:
            return
        for vehiculo in self:
            if vehiculo.license_plate and not PLACA_ECUADOR.fullmatch(vehiculo.license_plate):
                raise ValidationError(FORMATO_PLACA)

    @api.onchange('license_plate')
    def _onchange_placa(self):
        if self.license_plate:
            self.license_plate = self.license_plate.strip().upper()
            if not PLACA_ECUADOR.fullmatch(self.license_plate):
                return {'warning': {'title': 'Placa no válida', 'message': FORMATO_PLACA}}
        return _avisar(self, {'license_plate': UNICOS_VEHICULO['license_plate']})

    @api.onchange('vin_sn')
    def _onchange_chasis(self):
        return _avisar(self, {'vin_sn': UNICOS_VEHICULO['vin_sn']})

    @api.onchange('traccar_unique_id', 'traccar_device_id')
    def _onchange_dispositivo(self):
        return _avisar(self, {c: UNICOS_VEHICULO[c] for c in ('traccar_unique_id', 'traccar_device_id')})

    def _valores_vehiculo(self, valores):
        propios = {k: v for k, v in valores.items() if k not in CONDUCTOR_VEHICULO}
        # Los procesos internos conservan el identificador tal como llega (nombre en Traccar).
        return propios if self.env.su else mayusculas(propios)

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._valores_vehiculo(valores) for valores in vals_list])

    def write(self, vals):
        return super().write(self._valores_vehiculo(vals))

    def copy(self, default=None):
        # La copia nace sin los datos que identifican al vehículo original.
        return super().copy(dict({'license_plate': False}, **(default or {})))


class FleetRutaUnica(models.Model):
    _inherit = 'fleet.ruta'

    @api.constrains('name', 'code')
    def _check_ruta_unica(self):
        _exigir(self, UNICOS_RUTA, ('name', 'code'))

    @api.onchange('name')
    def _onchange_nombre_ruta(self):
        return _avisar(self, {'name': UNICOS_RUTA['name']})

    @api.onchange('code')
    def _onchange_codigo_ruta(self):
        return _avisar(self, {'code': UNICOS_RUTA['code']})

    def copy(self, default=None):
        self.ensure_one()
        default = dict(default or {})
        if 'name' not in default:
            default['name'] = nombre_libre(self.env['fleet.ruta'], '%s (copia)' % self.name)
        return super().copy(default)


def nombre_libre(rutas, nombre):
    """El nombre pedido, numerado si otra ruta ya lo usa."""
    candidato, numero = nombre, 2
    while repetido(rutas, 'name', candidato):
        candidato, numero = '%s %d' % (nombre, numero), numero + 1
    return candidato
