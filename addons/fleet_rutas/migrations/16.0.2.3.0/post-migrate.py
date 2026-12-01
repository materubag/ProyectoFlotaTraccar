"""El conductor pasa a elegirse solo en cada recorrido: se vacía el de la ficha del vehículo."""


def migrate(cr, version):
    cr.execute("""
        UPDATE fleet_vehicle
           SET driver_id = NULL, future_driver_id = NULL, next_assignation_date = NULL
         WHERE driver_id IS NOT NULL OR future_driver_id IS NOT NULL OR next_assignation_date IS NOT NULL
    """)
