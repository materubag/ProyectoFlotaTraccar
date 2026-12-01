"""Las incidencias pasan a llamarse por tipo y placa: se recalculan los nombres guardados."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'lang': 'es_EC'})
    env['fleet.incidencia'].search([])._compute_name()
    env.flush_all()
