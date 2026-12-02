# -*- coding: utf-8 -*-
"""Las rutas que ya tenían usuarios asignados siguen visibles para ellos."""


def migrate(cr, version):
    cr.execute("""UPDATE fleet_ruta SET publicada_app = TRUE
                   WHERE id IN (SELECT ruta_id FROM fleet_ruta_mobile_user_rel)""")
