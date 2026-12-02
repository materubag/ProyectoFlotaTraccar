# `odoo shell` SOLO sobre la copia temporal: crea los usuarios usados para las capturas.
import os

assert env.cr.dbname == 'ui_capturas', 'Solo se permite la base temporal ui_capturas'
clave = os.environ['UI_PASSWORD']
Users = env['res.users'].with_context(no_reset_password=True)
admin = [env.ref(x).id for x in ('base.group_user', 'base.group_system', 'fleet.fleet_group_manager',
                                 'fleet_rutas.group_fleet_admin')]
Users.create({'name': 'Administrador de prueba', 'login': 'ui_admin', 'password': clave,
              'lang': env.user.lang, 'tz': 'America/Guayaquil', 'groups_id': [(6, 0, admin)]})
pasajero = Users.create({'name': 'Pasajero de prueba', 'login': 'ui_pasajero', 'password': clave,
                         'tz': 'America/Guayaquil', 'groups_id': [(6, 0, [
                             env.ref('base.group_portal').id, env.ref('fleet_rutas.group_mobile_user').id])]})
# Todas visibles; el pasajero ya sigue las dos primeras.
rutas = env['fleet.ruta'].search([('name', 'ilike', 'DEMO')], order='name')
rutas.write({'publicada_app': True})
rutas[:2].write({'mobile_user_ids': [(4, pasajero.id)]})
conductor = Users.create({'name': 'Conductor de prueba', 'login': 'ui_conductor', 'password': clave,
                          'tz': 'America/Guayaquil', 'groups_id': [(6, 0, [
                              env.ref('base.group_portal').id, env.ref('fleet_rutas.group_mobile_driver').id])]})
Users.create({'name': 'Cuenta nueva', 'login': 'ui_nuevo', 'password': clave, 'app_cambiar_clave': True,
              'tz': 'America/Guayaquil', 'groups_id': [(6, 0, [
                  env.ref('base.group_portal').id, env.ref('fleet_rutas.group_mobile_user').id])]})
env['ir.config_parameter'].set_param('fleet_rutas.gps_url', 'https://gps.ejemplo.edu.ec')
if os.environ.get('UI_EN_VIVO') == '1':
    # Recorrido SIMULADO en curso, solo en la copia, para ver la estimación de llegada.
    from datetime import timedelta
    from odoo import fields
    ruta = env['fleet.ruta'].search([('name', 'ilike', 'Centro')], limit=1)
    veh = env['fleet.vehicle'].search([('license_plate', '=', '1-MER-001')], limit=1)
    ahora = fields.Datetime.now()
    inicio = ahora - timedelta(minutes=2)  # llegan posiciones mientras se captura
    rec = env['fleet.recorrido'].create({'ruta_id': ruta.id, 'vehicle_id': veh.id,
                                         'fecha_inicio': inicio, 'simulado': True})
    rec.action_iniciar(momento=inicio)
    a, b = ruta.parada_ids.sorted('secuencia')[:2]
    for i in range(33):
        f = i / 24 * 0.5
        env['fleet.posicion.gps'].create({
            'recorrido_id': rec.id, 'vehicle_id': veh.id,
            'timestamp': inicio + timedelta(seconds=15 * i),
            'latitud': a.latitud + f * (b.latitud - a.latitud),
            'longitud': a.longitud + f * (b.longitud - a.longitud),
            'fuente': 'simulado'}).detectar_desviacion()
    rec.conductor_id = conductor
    # Incidencia con ubicación, para justificarla desde el historial.
    env['fleet.incidencia'].create({
        'recorrido_id': rec.id, 'tipo': 'desviacion', 'severidad': 'media', 'timestamp': ahora,
        'latitud': a.latitud, 'longitud': a.longitud, 'descripcion': 'Desviación SIMULADA para la captura.'})
    # Salida próxima del mismo conductor, para ver el botón de inicio.
    otra = env['fleet.vehicle'].search([('license_plate', 'ilike', 'DEMO-UTA-02')], limit=1)
    env['fleet.recorrido'].create({'ruta_id': ruta.id, 'vehicle_id': otra.id, 'conductor_id': conductor.id,
                                   'fecha_inicio': ahora + timedelta(minutes=20), 'simulado': True})
    for dias, hora in ((1, 0), (1, 3), (2, 1)):
        env['fleet.recorrido'].create({'ruta_id': ruta.id, 'vehicle_id': otra.id, 'conductor_id': conductor.id,
                                       'fecha_inicio': ahora + timedelta(days=dias, hours=hora), 'simulado': True})
env.cr.commit()
