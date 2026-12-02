# Prueba de integración en `odoo shell`, SOLO sobre la copia temporal. No hace commit.
# Datos únicos, vehículo sin conductor, puntualidad por parada y PDF del Resumen con el ORM real.
import json

from lxml import etree
from psycopg2 import IntegrityError
from odoo.exceptions import ValidationError
from odoo.tests.common import Form

from odoo.addons.fleet_rutas.controllers.analytics_pdf import render_analysis

assert env.cr.dbname == 'prueba_flota', 'Solo se permite la base temporal prueba_flota'
resultados = []
Vehiculo, Ruta = env['fleet.vehicle'], env['fleet.ruta']
marca = env['fleet.vehicle.model.brand'].create({'name': 'UN'})
modelo = env['fleet.vehicle.model'].create({'name': 'UN', 'brand_id': marca.id})


def comprobar(codigo, caso, esperado, obtenido):
    resultados.append({'id': codigo, 'caso': caso, 'esperado': esperado, 'obtenido': obtenido,
                       'ok': esperado == obtenido})


def rechaza(accion):
    try:
        with env.cr.savepoint():
            accion()
            env.flush_all()
        return False
    except (ValidationError, IntegrityError):
        return True


base = Vehiculo.create({'model_id': modelo.id, 'license_plate': 'UNI-9001', 'vin_sn': 'VIN-UN-1',
                        'traccar_unique_id': 'GPS-UN-1', 'driver_id': env.user.partner_id.id})
comprobar('U01', 'Un vehículo nuevo no conserva conductor', False, bool(base.driver_id))
base.write({'driver_id': env.user.partner_id.id, 'future_driver_id': env.user.partner_id.id})
comprobar('U02', 'Tampoco al editarlo', [False, False], [bool(base.driver_id), bool(base.future_driver_id)])
for codigo, caso, valores in (
        ('U03', 'Placa repetida con otro formato', {'license_plate': 'uni 9001'}),
        ('U04', 'Chasis repetido', {'license_plate': 'UNI-9002', 'vin_sn': 'vin un 1'}),
        ('U05', 'Identificador GPS repetido', {'license_plate': 'UNI-9003', 'traccar_unique_id': 'gps-un-1'})):
    comprobar(codigo, caso, True, rechaza(lambda v=valores: Vehiculo.create(dict(v, model_id=modelo.id))))
base.active = False
comprobar('U06', 'Un vehículo archivado también reserva su placa', True,
          rechaza(lambda: Vehiculo.create({'model_id': modelo.id, 'license_plate': 'UNI-9001'})))
comprobar('U07', 'Guardar el propio registro no se considera repetido', False,
          rechaza(lambda: base.write({'license_plate': 'UNI-9001'})))

sin_dispositivo = [{'model_id': modelo.id, 'license_plate': 'UNI-920%d' % i, 'traccar_device_id': 0} for i in (1, 2)]
comprobar('U15', 'Dos vehículos sin dispositivo se pueden guardar', False,
          rechaza(lambda: [Vehiculo.create(valores) for valores in sin_dispositivo]))
comprobar('U16', 'Un dispositivo real no se repite', True, rechaza(lambda: Vehiculo.create(
    [{'model_id': modelo.id, 'license_plate': 'UNI-930%d' % i, 'traccar_device_id': 990001} for i in (1, 2)])))

ruta = Ruta.create({'name': 'Única Sur', 'code': 'UNQ-1', 'origen': 'A', 'destino': 'B'})
comprobar('U08', 'Nombre de ruta repetido', True,
          rechaza(lambda: Ruta.create({'name': '  única   sur ', 'origen': 'A', 'destino': 'B'})))
comprobar('U09', 'Código de ruta repetido', True,
          rechaza(lambda: Ruta.create({'name': 'Otra', 'code': 'unq-1', 'origen': 'A', 'destino': 'B'})))
comprobar('U10', 'La copia de una ruta recibe un nombre libre', 'Única Sur (copia)', ruta.copy().name)
with Form(Vehiculo) as formulario:
    formulario.model_id = modelo
    formulario.license_plate = 'UNI-9100'
comprobar('U11', 'El formulario permite una placa libre', True,
          bool(Vehiculo.search([('license_plate', '=', 'UNI-9100')])))
vista = etree.fromstring(Vehiculo.get_view(view_type='form')['arch'])
ocultos = [all(json.loads(n.get('modifiers') or '{}').get('invisible') is True
               for n in vista.xpath("//field[@name='%s']" % campo))
           for campo in ('driver_id', 'future_driver_id', 'next_assignation_date')]
comprobar('U12', 'El formulario oculta los campos de conductor', [True, True, True], ocultos)

controles = env['fleet.cumplimiento.parada'].search([], limit=200)
comprobar('U13', 'La puntualidad por parada coincide con la regla de tolerancia', True,
          all(c.puntual == (c.cumplida and abs(c.retraso_min) <= c.parada_id.tolerancia_min) for c in controles))

tarjeta = {'label': 'Indicador', 'value': 50.0, 'unit': '%', 'color': '#0057ff', 'detail': ''}
pdf = render_analysis({'page': 'resumen', 'title': 'Resumen de indicadores', 'updated': '', 'filters': ['Todas'],
                       'cards': [tarjeta] * 12, 'facts': [], 'charts': [
                           {'id': 't', 'title': 'Tabla', 'kind': 'table', 'unit': '', 'columns': ['Ruta'],
                            'rows': [{'key': '1', 'values': ['Única Sur']}]}]})
comprobar('U14', 'El PDF del Resumen se genera en el servidor', True, pdf.startswith(b'%PDF'))

print('RESULT:' + json.dumps({'casos': resultados, 'aprobadas': sum(c['ok'] for c in resultados),
                              'total': len(resultados)}, ensure_ascii=False))
env.cr.rollback()
