# -*- coding: utf-8 -*-
"""
Cuentas de la aplicación en una sola pantalla. Solo el administrador del sistema,
y solo sobre usuarios portal con un rol de la app: nunca cuentas internas.
"""
from odoo import api, models
from odoo.exceptions import AccessError, UserError

from .fleet_alta import GRUPOS
from .fleet_alta_reglas import CORREO, clave_temporal

USUARIOS = 'res.users'

ROLES = {'rider': ('rider',), 'driver': ('driver',), 'both': ('rider', 'driver')}


class FleetMobileAccounts(models.AbstractModel):
    _name = 'fleet.mobile.accounts'
    _description = 'Gestión de cuentas de la aplicación'

    def _exigir_administrador(self):
        if not self.env.user.has_group('base.group_system'):
            raise AccessError('Solo el administrador puede gestionar las cuentas de la aplicación.')

    def _grupos(self):
        return {rol: self.env.ref(xmlid) for rol, xmlid in GRUPOS.items()}

    def _cuenta(self, user_id):
        """La cuenta indicada, solo si es de la app (portal con un rol)."""
        usuario = self.env[USUARIOS].sudo().with_context(active_test=False).browse(int(user_id)).exists()
        grupos = self._grupos()
        if not usuario or not usuario.share or not any(g in usuario.groups_id for g in grupos.values()):
            raise UserError('La cuenta no pertenece a la aplicación.')
        return usuario

    def _comandos_rol(self, rol):
        if rol not in ROLES:
            raise UserError('Rol no válido.')
        return [(4 if nombre in ROLES[rol] else 3, grupo.id) for nombre, grupo in self._grupos().items()]

    @api.model
    def listar(self):
        self._exigir_administrador()
        grupos = self._grupos()
        usuarios = self.env[USUARIOS].sudo().with_context(active_test=False).search(
            [('share', '=', True), ('groups_id', 'in', [g.id for g in grupos.values()])], order='name')
        rutas = self.env['fleet.ruta'].sudo().search([('mobile_user_ids', 'in', usuarios.ids)])
        seguidas = {}
        for ruta in rutas:
            for usuario in ruta.mobile_user_ids:
                seguidas.setdefault(usuario.id, []).append(ruta.name)
        return [{
            'id': u.id, 'name': u.name, 'login': u.login, 'active': u.active, 'pending': u.app_cambiar_clave,
            'role': 'both' if all(g in u.groups_id for g in grupos.values())
                    else 'driver' if grupos['driver'] in u.groups_id else 'rider',
            'routes': seguidas.get(u.id, []),
        } for u in usuarios]

    @api.model
    def crear(self, nombre, correo, rol):
        """Crea la cuenta y devuelve su contraseña temporal, que no se vuelve a mostrar."""
        self._exigir_administrador()
        nombre = ' '.join((nombre or '').split())
        correo = (correo or '').strip().lower()
        if not nombre or len(nombre) > 120:
            raise UserError('Escriba el nombre (hasta 120 caracteres).')
        if not CORREO.match(correo):
            raise UserError('El correo no es válido.')
        comandos = self._comandos_rol(rol)
        usuarios = self.env[USUARIOS].sudo().with_context(no_reset_password=True, active_test=False)
        if usuarios.search_count([('login', '=ilike', correo.replace('_', r'\_').replace('%', r'\%'))]):
            raise UserError('Ya existe una cuenta con ese correo.')
        clave = clave_temporal()
        grupos = [(4, self.env.ref('base.group_portal').id)] + [c for c in comandos if c[0] == 4]
        usuario = usuarios.create({
            'name': nombre, 'login': correo, 'email': correo, 'password': clave, 'tz': 'America/Guayaquil',
            'app_cambiar_clave': True, 'groups_id': [(6, 0, [g[1] for g in grupos])]})
        return {'id': usuario.id, 'login': correo, 'password': clave}

    @api.model
    def restablecer_clave(self, user_id):
        self._exigir_administrador()
        usuario = self._cuenta(user_id)
        clave = clave_temporal()
        usuario.write({'password': clave, 'app_cambiar_clave': True})
        return {'id': usuario.id, 'login': usuario.login, 'password': clave}

    @api.model
    def cambiar_rol(self, user_id, rol):
        self._exigir_administrador()
        self._cuenta(user_id).write({'groups_id': self._comandos_rol(rol)})
        return True

    @api.model
    def activar(self, user_id, activa):
        self._exigir_administrador()
        self._cuenta(user_id).write({'active': bool(activa)})
        return True
