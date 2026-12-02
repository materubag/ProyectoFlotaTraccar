"""La restricción anterior impedía guardar dos vehículos sin dispositivo (ambos con ID 0)."""


def migrate(cr, version):
    cr.execute('ALTER TABLE fleet_vehicle DROP CONSTRAINT IF EXISTS fleet_vehicle_traccar_device_id_unique')
