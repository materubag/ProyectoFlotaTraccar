# -*- coding: utf-8 -*-
"""
Las paradas dejan de tener hora del día y pasan a indicar los minutos desde la salida;
la hora la pone cada recorrido. Se conservan los intervalos entre paradas.

Se ejecuta antes de actualizar el modelo, mientras la columna antigua todavía existe.
La referencia (minuto 0) es la primera parada activa de cada ruta. Las paradas archivadas,
que solo usan recorridos ya registrados, pueden quedar con un valor negativo.
"""


def migrate(cr, version):
    cr.execute("""SELECT 1 FROM information_schema.columns
                   WHERE table_name = 'fleet_parada' AND column_name = 'hora_prevista'""")
    if not cr.fetchone():
        return
    cr.execute("ALTER TABLE fleet_parada ADD COLUMN IF NOT EXISTS minutos_desde_salida integer")
    cr.execute("""
        WITH base AS (
            SELECT DISTINCT ON (ruta_id) ruta_id, ROUND(COALESCE(hora_prevista, 0) * 60)::int AS minuto
              FROM fleet_parada
             ORDER BY ruta_id, (active IS NOT FALSE) DESC, secuencia, id
        ), desfase AS (
            SELECT p.id, p.active,
                   ((ROUND(COALESCE(p.hora_prevista, 0) * 60)::int - base.minuto) % 1440 + 1440) % 1440 AS minutos
              FROM fleet_parada p JOIN base ON base.ruta_id = p.ruta_id
        )
        UPDATE fleet_parada p
           SET minutos_desde_salida = CASE
                   WHEN d.active IS FALSE AND d.minutos >= 720 THEN d.minutos - 1440
                   ELSE d.minutos END
          FROM desfase d
         WHERE d.id = p.id""")
