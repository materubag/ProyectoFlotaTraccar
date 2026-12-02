"""
Indica al arranque de Odoo si la base ya está instalada ("instalada") o está vacía ("vacia").

Espera a que PostgreSQL responda. Si no responde, termina con error: nunca se debe
instalar sobre una base existente solo porque todavía no se pudo consultar.
"""
import os
import sys
import time

import psycopg2

BASE = os.environ.get('ODOO_DB_NAME', 'odoo_flota')


def estado(intentos=60, espera=2):
    for intento in range(intentos):
        try:
            conexion = psycopg2.connect(
                host=os.environ.get('HOST', 'db'), port=os.environ.get('PORT', '5432'),
                user=os.environ.get('USER', 'odoo'), password=os.environ.get('PASSWORD', ''),
                dbname=BASE, connect_timeout=5)
        except psycopg2.OperationalError as error:
            if 'database "%s" does not exist' % BASE in str(error):
                return 'vacia'
            if intento + 1 < intentos:
                time.sleep(espera)
            continue
        try:
            with conexion.cursor() as cursor:
                cursor.execute("SELECT to_regclass('public.ir_module_module') IS NOT NULL")
                return 'instalada' if cursor.fetchone()[0] else 'vacia'
        finally:
            conexion.close()
    return None


if __name__ == '__main__':
    resultado = estado()
    if not resultado:
        sys.exit('PostgreSQL no respondió; no se inicia Odoo.')
    print(resultado)
