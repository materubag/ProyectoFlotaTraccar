# -*- coding: utf-8 -*-
"""
Paso por paradas cuando las posiciones GPS llegan espaciadas. Sin dependencias de Odoo.

Con una posición cada muchos segundos el vehículo puede cruzar una parada sin que
ninguna lectura caiga dentro de su radio. Si dos lecturas seguidas siguen el
trazado, las paradas que quedan entre ellas se dan por visitadas y su hora se
interpola. No se rellena nada cuando el hueco es largo, el vehículo está fuera de
la ruta o el avance entre las dos lecturas no es creíble.
"""
try:
    from .fleet_algoritmos import haversine_distance_m, proyectar_en_polilinea
except ImportError:  # pruebas sin Odoo
    from fleet_algoritmos import haversine_distance_m, proyectar_en_polilinea

# El mismo umbral con el que se considera perdida la señal.
HUECO_MAXIMO_S = 120
# Separación máxima del trazado para considerar que la lectura sigue la ruta.
CORREDOR_M = 60.0
VELOCIDAD_MAXIMA_MS = 90 / 3.6
# Margen por errores del GPS al comparar avances.
MARGEN_M = 100.0
# Un retroceso pequeño sobre la línea es ruido de un vehículo detenido.
RETROCESO_M = 40.0


def avance_en_ruta(linea, lat, lon, previo=None, segundos=None):
    """
    Metros recorridos sobre la línea en los que está una lectura, o None si no se
    puede asegurar. ``previo`` es el último avance conocido y ``segundos`` el tiempo
    transcurrido desde entonces. Si la línea pasa dos veces por el mismo sitio se
    elige el primer paso posible.
    """
    if len(linea) < 2:
        return None
    desde = max(0.0, previo - RETROCESO_M) if previo is not None else 0.0
    avance, separacion = proyectar_en_polilinea(lat, lon, linea, desde)
    if avance is None or separacion > CORREDOR_M:
        return None
    if previo is not None and segundos is not None:
        if avance - previo > VELOCIDAD_MAXIMA_MS * max(segundos, 1) + MARGEN_M:
            return None
    return avance


def paradas_cruzadas(anterior, actual, paradas):
    """
    Paradas que quedan entre dos lecturas del mismo recorrido.

    ``anterior`` y ``actual``: dict con timestamp, lat, lon y avance (metros o None).
    ``paradas``: lista de dict con id, avance, separacion (de la parada a la línea) y
    radio. Devuelve pares (id, momento interpolado), en orden de paso.
    """
    a, b = anterior['avance'], actual['avance']
    if a is None or b is None or b <= a:
        return []
    segundos = (actual['timestamp'] - anterior['timestamp']).total_seconds()
    if not 0 < segundos <= HUECO_MAXIMO_S:
        return []
    recta = haversine_distance_m(anterior['lat'], anterior['lon'], actual['lat'], actual['lon'])
    # Avanzar mucho más que la distancia en línea recta indica que se saltó a otro tramo.
    if b - a > min(VELOCIDAD_MAXIMA_MS * segundos + MARGEN_M, 2 * recta + MARGEN_M * 1.5):
        return []
    cruces = []
    for parada in sorted(paradas, key=lambda p: p['avance']):
        if a < parada['avance'] <= b and parada['separacion'] <= parada['radio']:
            fraccion = (parada['avance'] - a) / (b - a)
            momento = anterior['timestamp'] + (actual['timestamp'] - anterior['timestamp']) * fraccion
            cruces.append((parada['id'], momento.replace(microsecond=0)))
    return cruces


def compatible_con_avance(avance_vehiculo, avance_parada, radio):
    """
    Una lectura dentro del radio solo cuenta si el vehículo va por esa parte de la
    ruta. Sin avance conocido (fuera del trazado) no se descarta.
    """
    return avance_vehiculo is None or abs(avance_parada - avance_vehiculo) <= radio + MARGEN_M


# Diferencias de ritmo menores se consideran ruido.
RITMO_TOLERANCIA = 0.10
# Cada tramo más lejano conserva esta parte de la diferencia observada.
RITMO_PERSISTENCIA = 0.6


def factor_de_ritmo(velocidad_observada, velocidad_prevista):
    """Cuánto más (>1) o menos (<1) tarda el bus respecto del horario, acotado."""
    if not velocidad_observada or not velocidad_prevista:
        return 1.0
    factor = velocidad_prevista / velocidad_observada
    if abs(factor - 1) <= RITMO_TOLERANCIA:
        return 1.0
    return min(max(factor, 0.5), 2.0)


def proyectar_intervalos(intervalos_s, factor):
    """
    Segundos estimados para cada tramo posterior a la próxima parada. El ritmo
    observado pesa mucho en el tramo siguiente y se acerca al horario con la distancia.
    """
    return [s * (1 + (factor - 1) * RITMO_PERSISTENCIA ** n) for n, s in enumerate(intervalos_s, 1)]


# Con el bus en marcha, huecos mayores dejan tramos largos sin observar.
ENVIO_LENTO_S = 20
SENAL_PERDIDA_S = 120


def estado_gps(muestras, ultima, ahora):
    """
    Salud del envío de un vehículo. ``muestras``: pares (hora, km/h) recientes, de la
    más nueva a la más antigua; ``ultima``: hora de la última posición conocida.
    """
    if ultima is None:
        return {'state': 'sin_senal', 'age': None, 'interval': None}
    edad = max(0, int((ahora - ultima).total_seconds()))
    huecos = sorted((a[0] - b[0]).total_seconds() for a, b in zip(muestras, muestras[1:])
                    if a[0] > b[0] and (a[1] or 0) > 5)
    intervalo = None
    if len(huecos) >= 3:
        medio = len(huecos) // 2
        intervalo = round(huecos[medio] if len(huecos) % 2 else (huecos[medio - 1] + huecos[medio]) / 2)
    if edad > SENAL_PERDIDA_S:
        estado = 'sin_senal'
    elif intervalo is not None and intervalo > ENVIO_LENTO_S:
        estado = 'lenta'
    else:
        estado = 'ok'
    return {'state': estado, 'age': edad, 'interval': intervalo}


# Ventana en la que se espera haber recibido algo si hay teléfonos enviando.
RECEPCION_RECIENTE_S = 900


def diagnostico_reenvio(ultimo_reenvio, ultima_consulta, ahora):
    """
    Estado de la recepción a partir de cuándo llegó la última posición por cada vía.
    Devuelve (clave, tono, explicación).
    """
    def reciente(momento):
        return bool(momento) and (ahora - momento).total_seconds() <= RECEPCION_RECIENTE_S

    if reciente(ultimo_reenvio):
        return 'ok', 'bueno', 'El reenvío inmediato de Traccar está funcionando.'
    if reciente(ultima_consulta):
        return ('sin_reenvio', 'malo',
                'Las posiciones llegan solo por la consulta periódica (una por minuto): el reenvío de Traccar '
                'no está llegando. Revise la dirección y el secreto del webhook.')
    return ('sin_datos', 'aviso',
            'No llegaron posiciones en los últimos 15 minutos. Es normal si ningún teléfono está enviando; '
            'si hay un bus en ruta, revise Traccar Client y el servidor Traccar.')
