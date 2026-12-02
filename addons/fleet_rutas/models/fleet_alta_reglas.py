# -*- coding: utf-8 -*-
"""
Alta de la aplicación móvil sin dependencias de Odoo: lectura del archivo de
cuentas, contraseñas temporales y enlace de configuración de Traccar Client.
"""
import csv
import io
import re
import secrets
import unicodedata
from urllib.parse import urlencode, urlsplit

MAXIMO_FILAS = 500
ROLES = {'estudiante': 'rider', 'pasajero': 'rider', 'conductor': 'driver'}
# Sin caracteres que se confunden al copiarlos (0/O, 1/l/I).
ALFABETO = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CORREO = re.compile(r'^[^@\s;,<>"\']+@[^@\s;,<>"\']+\.[A-Za-z]{2,}$')

# Ajustes con los que el teléfono envió una posición por segundo en las pruebas.
AJUSTES_TRACCAR = {'accuracy': 'highest', 'distance': 1, 'interval': 3, 'heartbeat': 60,
                   'stop_detection': 'false', 'buffer': 'true', 'wakelock': 'true'}


class ArchivoInvalido(ValueError):
    pass


def _sin_tildes(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto or '')
                   if unicodedata.category(c) != 'Mn').strip().lower()


def _decodificar(contenido):
    for codificacion in ('utf-8-sig', 'cp1252'):  # cp1252: Excel en Windows
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise ArchivoInvalido('El archivo debe ser un CSV de texto.')


def _error_fila(nombre, correo, rol, vistos):
    if not nombre or len(nombre) > 120:
        return 'Falta el nombre o es demasiado largo'
    if not CORREO.match(correo):
        return 'Correo no válido'
    if rol not in ROLES:
        return 'Rol no válido (estudiante o conductor)'
    return 'Correo repetido en el archivo' if correo in vistos else ''


def leer_cuentas(contenido):
    """
    Lee un CSV con las columnas nombre, correo y rol (opcional). Devuelve filas
    {'linea', 'nombre', 'correo', 'rol', 'error'}; una fila con error no se crea.
    """
    texto = _decodificar(contenido)
    lineas = texto.splitlines()
    if not lineas:
        raise ArchivoInvalido('El archivo está vacío.')
    separador = ';' if lineas[0].count(';') > lineas[0].count(',') else ','
    lector = csv.reader(io.StringIO(texto), delimiter=separador)
    cabecera = [_sin_tildes(c) for c in next(lector)]
    if 'nombre' not in cabecera or 'correo' not in cabecera:
        raise ArchivoInvalido('La primera fila debe tener las columnas «nombre» y «correo» (y opcionalmente «rol»).')
    filas, vistos = [], set()
    for numero, valores in enumerate(lector, 2):
        if not any(v.strip() for v in valores):
            continue
        if len(filas) >= MAXIMO_FILAS:
            raise ArchivoInvalido('El archivo admite hasta %d cuentas.' % MAXIMO_FILAS)
        dato = dict(zip(cabecera, (v.strip() for v in valores)))
        nombre = ' '.join(dato.get('nombre', '').split())
        correo = dato.get('correo', '').lower()
        rol = _sin_tildes(dato.get('rol', '')) or 'estudiante'
        error = _error_fila(nombre, correo, rol, vistos)
        vistos.add(correo)
        filas.append({'linea': numero, 'nombre': nombre, 'correo': correo, 'rol': ROLES.get(rol), 'error': error})
    if not filas:
        raise ArchivoInvalido('El archivo no tiene cuentas.')
    return filas


def clave_temporal(largo=12):
    while True:
        clave = ''.join(secrets.choice(ALFABETO) for _ in range(largo))
        if any(c.isdigit() for c in clave) and any(c.isupper() for c in clave) and any(c.islower() for c in clave):
            return clave


def celda_segura(valor):
    """Evita que una hoja de cálculo interprete un texto como fórmula."""
    texto = str(valor or '')
    return "'" + texto if texto[:1] in ('=', '+', '-', '@', '\t', '\r') else texto


def enlace_traccar(servidor, identificador, ajustes=None):
    """
    Enlace que Traccar Client acepta al escanearlo: la dirección http(s) del receptor
    más los parámetros. Devuelve None si faltan datos o la dirección no es válida.
    """
    partes = urlsplit((servidor or '').strip())
    if (partes.scheme not in ('http', 'https') or not partes.hostname or partes.username
            or partes.password or partes.query or partes.fragment or not identificador):
        return None
    base = '%s://%s%s' % (partes.scheme, partes.netloc, partes.path)
    return base + '?' + urlencode(dict({'id': identificador}, **(ajustes or AJUSTES_TRACCAR)))
