# -*- coding: utf-8 -*-
"""QR de configuración de Traccar Client e importación de cuentas de la aplicación."""
import base64
import csv
import io

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .fleet_alta_reglas import ArchivoInvalido, celda_segura, clave_temporal, enlace_traccar, leer_cuentas

GRUPOS = {'rider': 'fleet_rutas.group_mobile_user', 'driver': 'fleet_rutas.group_mobile_driver'}


class FleetVehicleQr(models.Model):
    _inherit = 'fleet.vehicle'

    foto = fields.Image(string='Foto del vehículo', max_width=1024, max_height=1024, copy=False)
    foto_128 = fields.Image(string='Miniatura de la foto', related='foto',
                            max_width=128, max_height=128, store=True)
    imagen_ficha = fields.Image(compute='_compute_imagen_ficha')
    traccar_config_url = fields.Char(
        string='Enlace de configuración', compute='_compute_traccar_qr',
        groups='fleet_rutas.group_fleet_admin')
    traccar_qr = fields.Binary(
        string='Código QR', compute='_compute_traccar_qr', groups='fleet_rutas.group_fleet_admin')

    @api.depends('foto_128', 'model_id.image_128')
    def _compute_imagen_ficha(self):
        """La foto del vehículo; mientras no tenga, el logotipo de su modelo."""
        for vehiculo in self:
            vehiculo.imagen_ficha = vehiculo.foto_128 or vehiculo.model_id.image_128

    @api.depends('traccar_unique_id')
    def _compute_traccar_qr(self):
        servidor = self.env['ir.config_parameter'].sudo().get_param('fleet_rutas.gps_url', '')
        for vehiculo in self:
            enlace = enlace_traccar(servidor, vehiculo.traccar_unique_id)
            imagen = False
            if enlace:
                import qrcode
                salida = io.BytesIO()
                qrcode.make(enlace, box_size=8, border=3).save(salida, format='PNG')
                imagen = base64.b64encode(salida.getvalue())
            vehiculo.traccar_config_url = enlace or False
            vehiculo.traccar_qr = imagen

    def action_qr_traccar(self):
        self.ensure_one()
        if not self.env.user.has_group('fleet_rutas.group_fleet_admin'):
            raise AccessError('Solo el administrador de Flota puede configurar dispositivos.')
        if not self.traccar_unique_id:
            raise UserError('El vehículo no tiene identificador de dispositivo Traccar.')
        if not self.traccar_config_url:
            raise UserError('Indique en Ajustes › Flota la dirección del receptor GPS (http o https).')
        return {'type': 'ir.actions.act_window', 'name': 'Configurar Traccar Client', 'res_model': 'fleet.vehicle',
                'res_id': self.id, 'target': 'new',
                'views': [(self.env.ref('fleet_rutas.fleet_vehicle_view_qr').id, 'form')]}


class FleetSettingsGps(models.TransientModel):
    _inherit = 'res.config.settings'

    traccar_gps_url = fields.Char(
        string='Dirección del receptor GPS', config_parameter='fleet_rutas.gps_url',
        help='Dirección que usan los teléfonos en Traccar Client, por ejemplo https://gps.ejemplo.edu.ec. '
             'No es la dirección de la página web de Traccar.')


class FleetCuentaUsuario(models.Model):
    _inherit = 'res.users'

    app_cambiar_clave = fields.Boolean(string='Debe cambiar la contraseña en la app', default=False, copy=False)

    @api.model
    def _clave_propia(self, actual, nueva):
        """Cambio de la contraseña propia desde la app (la actual se verifica)."""
        nueva = nueva or ''
        if len(nueva) < 8:
            raise UserError('La contraseña nueva debe tener al menos 8 caracteres.')
        if nueva == actual:
            raise UserError('La contraseña nueva debe ser distinta de la actual.')
        self.change_password(actual or '', nueva)
        self.env.user.sudo().app_cambiar_clave = False


class FleetImportarCuentas(models.TransientModel):
    _name = 'fleet.mobile.import'
    _description = 'Importar cuentas de la aplicación'

    archivo = fields.Binary(string='Archivo CSV')
    nombre_archivo = fields.Char()
    resultado = fields.Binary(string='Resultado con contraseñas temporales', readonly=True)
    nombre_resultado = fields.Char(default='cuentas_creadas.csv')
    resumen = fields.Char(readonly=True)

    def action_importar(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Solo el administrador puede crear cuentas.')
        if not self.archivo:
            raise UserError('Seleccione el archivo CSV.')
        contenido = base64.b64decode(self.archivo)
        if len(contenido) > 1024 * 1024:
            raise UserError('El archivo supera 1 MB.')
        try:
            filas = leer_cuentas(contenido)
        except (ArchivoInvalido, csv.Error) as exc:
            raise UserError(str(exc))
        # Ya se comprobó que es administrador del sistema: crear la cuenta crea también su contacto.
        Usuarios = self.env['res.users'].sudo().with_context(no_reset_password=True, active_test=False)
        salida = io.StringIO()
        escritor = csv.writer(salida)
        escritor.writerow(['linea', 'nombre', 'correo', 'rol', 'contraseña temporal', 'resultado'])
        creadas = 0
        for fila in filas:
            clave, estado = '', fila['error']
            if not estado:
                if Usuarios.search_count([('login', '=ilike', fila['correo'].replace('_', r'\_').replace('%', r'\%'))]):
                    # Una cuenta existente nunca se modifica: evita cambiar permisos o contraseñas.
                    estado = 'Ya existía; no se modificó'
                else:
                    clave = clave_temporal()
                    Usuarios.create({
                        'name': fila['nombre'], 'login': fila['correo'], 'email': fila['correo'],
                        'password': clave, 'tz': 'America/Guayaquil', 'app_cambiar_clave': True,
                        'groups_id': [(6, 0, [self.env.ref('base.group_portal').id,
                                              self.env.ref(GRUPOS[fila['rol']]).id])]})
                    creadas += 1
                    estado = 'Creada'
            rol = {'rider': 'estudiante', 'driver': 'conductor'}.get(fila['rol'], '')
            escritor.writerow([fila['linea'], celda_segura(fila['nombre']), celda_segura(fila['correo']),
                               rol, clave, estado])
        self.write({
            'archivo': False, 'resultado': base64.b64encode(salida.getvalue().encode('utf-8-sig')),
            'resumen': '%d cuentas creadas de %d filas. Descargue el resultado ahora: las contraseñas '
                       'no se pueden volver a consultar.' % (creadas, len(filas))})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(False, 'form')], 'target': 'new', 'name': 'Importar cuentas de la aplicación'}
