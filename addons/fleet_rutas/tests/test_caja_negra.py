"""
Pruebas de caja negra: particiones de equivalencia y valores límite, definidas solo con
las entradas y salidas que describen los requisitos.

Cada caso tiene un identificador, un requisito y una técnica; de aquí se genera la
matriz de pruebas (scripts/calidad/evidencias.py).
"""
from datetime import date, datetime, timedelta

import pytest

import odoo_doble as doble

INICIO = datetime(2026, 11, 29, 8, 0)
M = timedelta(minutes=1)
PUSH = 'https://fcm.googleapis.com/fcm/send/abc'


@pytest.fixture
def importar(monkeypatch):
    return doble.instalar(monkeypatch)


def caso(identificador, requisito, tecnica, modulo, funcion, entrada, esperado):
    return pytest.param(modulo, funcion, entrada, esperado, id=identificador,
                        marks=pytest.mark.ficha(requisito=requisito, tecnica=tecnica,
                                                entrada=entrada, esperado=esperado))


def retraso(minutos, tolerancia=5):
    return (8.0, date(2026, 11, 29), INICIO + minutos * M, tolerancia)


def estado(resultado):
    return next(k[3:] for k in ('es_retraso', 'es_puntual', 'es_adelanto') if resultado[k])


CASOS = [
    # Puntualidad: tolerancia de ±5 minutos.
    *[caso('CN-PUN-%02d' % n, 'RF Puntualidad', 'Valor límite', 'fleet_algoritmos', 'calcular_retraso_min',
           retraso(minutos), esperado)
      for n, (minutos, esperado) in enumerate(
          [(-6, 'adelanto'), (-5, 'puntual'), (0, 'puntual'), (5, 'puntual'), (6, 'retraso'), (120, 'retraso')], 1)],
    # Visita a una parada: radio de 50 m.
    caso('CN-PAR-01', 'RF Paradas', 'Partición válida', 'fleet_algoritmos', 'validar_parada',
         (-1.25, -78.62, 50, [{'latitud': -1.25, 'longitud': -78.62, 'timestamp': INICIO}]), True),
    caso('CN-PAR-02', 'RF Paradas', 'Valor límite (~45 m)', 'fleet_algoritmos', 'validar_parada',
         (-1.25, -78.62, 50, [{'latitud': -1.2504, 'longitud': -78.62, 'timestamp': INICIO}]), True),
    caso('CN-PAR-03', 'RF Paradas', 'Valor límite (~56 m)', 'fleet_algoritmos', 'validar_parada',
         (-1.25, -78.62, 50, [{'latitud': -1.2505, 'longitud': -78.62, 'timestamp': INICIO}]), False),
    caso('CN-PAR-04', 'RF Paradas', 'Partición vacía', 'fleet_algoritmos', 'validar_parada',
         (-1.25, -78.62, 50, []), False),
    # Desvío: corredor de 100 m.
    caso('CN-DES-01', 'RF Desvíos', 'Partición válida', 'fleet_algoritmos', 'detectar_desviacion',
         (-1.25, -78.615, [(-1.25, -78.62), (-1.25, -78.61)], 100), False),
    caso('CN-DES-02', 'RF Desvíos', 'Valor límite (~89 m)', 'fleet_algoritmos', 'detectar_desviacion',
         (-1.2508, -78.615, [(-1.25, -78.62), (-1.25, -78.61)], 100), False),
    caso('CN-DES-03', 'RF Desvíos', 'Valor límite (~111 m)', 'fleet_algoritmos', 'detectar_desviacion',
         (-1.2510, -78.615, [(-1.25, -78.62), (-1.25, -78.61)], 100), True),
    # Pérdida de señal: más de 120 segundos sin lecturas.
    *[caso('CN-SEN-%02d' % n, 'RF Señal GPS', 'Valor límite', 'fleet_algoritmos', 'detectar_perdida_senal',
           ([{'timestamp': INICIO}, {'timestamp': INICIO + timedelta(seconds=s)}], 120), cortes)
      for n, (s, cortes) in enumerate([(119, 0), (120, 0), (121, 1), (600, 1)], 1)],
    # Duración de un recorrido.
    caso('CN-ASI-01', 'RF Programación', 'Duración de la ruta', 'fleet_asignacion_reglas', 'duracion_min', (45, [0, 20]), 45),
    caso('CN-ASI-02', 'RF Programación', 'Manda el último punto', 'fleet_asignacion_reglas', 'duracion_min', (10, [0, 20]), 20),
    caso('CN-ASI-03', 'RF Programación', 'Sin datos', 'fleet_asignacion_reglas', 'duracion_min', (0, []), 30),
    # Cruce de horarios.
    caso('CN-ASI-04', 'RF Cruces', 'Valor límite: se tocan', 'fleet_asignacion_reglas', 'se_solapan',
         (INICIO, INICIO + 30 * M, INICIO + 30 * M, INICIO + 60 * M), False),
    caso('CN-ASI-05', 'RF Cruces', 'Un minuto de cruce', 'fleet_asignacion_reglas', 'se_solapan',
         (INICIO, INICIO + 31 * M, INICIO + 30 * M, INICIO + 60 * M), True),
    caso('CN-ASI-06', 'RF Cruces', 'Contenido', 'fleet_asignacion_reglas', 'se_solapan',
         (INICIO, INICIO + 60 * M, INICIO + 10 * M, INICIO + 20 * M), True),
    # Salida en el pasado: margen de 5 minutos.
    *[caso('CN-ASI-%02d' % n, 'RF Programación', 'Valor límite', 'fleet_asignacion_reglas', 'es_pasado',
           (INICIO - minutos * M, INICIO), esperado)
      for n, (minutos, esperado) in enumerate([(5, False), (6, True)], 7)],
    # Cuentas de la aplicación importadas desde CSV.
    *[caso('CN-CTA-%02d' % n, 'RF Cuentas', tecnica, 'fleet_alta_reglas', 'leer_cuentas',
           (('nombre,correo,rol\n' + fila).encode(),), error)
      for n, (tecnica, fila, error) in enumerate([
          ('Partición válida', 'Ana,ana@uta.edu.ec,estudiante', ''),
          ('Rol omitido', 'Ana,ana@uta.edu.ec,', ''),
          ('Correo sin dominio', 'Ana,ana@uta,estudiante', 'Correo no válido'),
          ('Nombre vacío', ',ana@uta.edu.ec,estudiante', 'Falta el nombre o es demasiado largo'),
          ('Nombre de 121 letras', 'a' * 121 + ',ana@uta.edu.ec,estudiante', 'Falta el nombre o es demasiado largo'),
          ('Rol desconocido', 'Ana,ana@uta.edu.ec,jefe', 'Rol no válido (estudiante o conductor)')], 1)],
    # Exportación segura a hojas de cálculo.
    *[caso('CN-SEG-%02d' % n, 'RNF Seguridad', 'Inyección de fórmulas', 'fleet_alta_reglas', 'celda_segura',
           (entrada,), salida)
      for n, (entrada, salida) in enumerate([('=1+1', "'=1+1"), ('@x', "'@x"), ('Ana', 'Ana')], 1)],
    # Destinos permitidos para notificaciones.
    *[caso('CN-SEG-%02d' % n, 'RNF Seguridad', tecnica, 'fleet_mobile', 'valid_push_endpoint', (url,), valido)
      for n, (tecnica, url, valido) in enumerate([
          ('Proveedor conocido', PUSH, True), ('Sin cifrado', 'http://fcm.googleapis.com/x', False),
          ('Red interna', 'https://127.0.0.1/x', False),
          ('Dominio que imita', 'https://fcm.googleapis.com.mal.example/x', False)], 4)],
    # Datos que no pueden repetirse.
    caso('CN-UNI-01', 'RF Datos únicos', 'Placa con otro formato', 'fleet_unicos', 'clave', ('PBA-1234', True), 'pba1234'),
    caso('CN-UNI-02', 'RF Datos únicos', 'Espacios sobrantes', 'fleet_unicos', 'clave', ('  Ruta   Sur ',), 'ruta sur'),
    caso('CN-UNI-03', 'RF Datos únicos', 'Vacío', 'fleet_unicos', 'clave', (None,), ''),
]


def observar(funcion, resultado):
    """Reduce la respuesta a lo que describe el requisito."""
    if funcion == 'calcular_retraso_min':
        return estado(resultado)
    if funcion == 'validar_parada':
        return resultado['cumplida']
    if funcion == 'detectar_desviacion':
        return resultado['es_desviacion']
    if funcion == 'detectar_perdida_senal':
        return len(resultado)
    if funcion == 'leer_cuentas':
        return resultado[0]['error']
    return resultado


@pytest.mark.parametrize('modulo,funcion,entrada,esperado', CASOS)
def test_requisito(importar, modulo, funcion, entrada, esperado):
    resultado = getattr(importar('models.' + modulo), funcion)(*entrada)
    assert observar(funcion, resultado) == esperado


@pytest.mark.parametrize('hora,tolerancia', [
    pytest.param(-0.1, 5, id='CN-PUN-07'), pytest.param(24, 5, id='CN-PUN-08'), pytest.param(8, -1, id='CN-PUN-09')])
def test_entradas_fuera_de_rango_se_rechazan(importar, hora, tolerancia):
    sujeto = importar('models.fleet_algoritmos')
    entrada = date(2026, 11, 29)
    with pytest.raises(ValueError):
        sujeto.calcular_retraso_min(hora, entrada, INICIO, tolerancia)
