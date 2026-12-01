# -*- coding: utf-8 -*-
"""Importación de cuentas y enlace de Traccar Client (sin Odoo)."""
from urllib.parse import parse_qs, urlsplit

import pytest

from fleet_alta_reglas import ArchivoInvalido, celda_segura, clave_temporal, enlace_traccar, leer_cuentas


def leer(texto, codificacion='utf-8'):
    return leer_cuentas(texto.encode(codificacion))


def test_lee_comas_o_punto_y_coma_con_tildes_y_rol_por_defecto():
    filas = leer('Nombre;Correo;Rol\nAna Pérez;ANA@uni.edu.ec;\nLuis;luis@uni.edu.ec;Conductor\n')
    assert [(f['correo'], f['rol'], f['error']) for f in filas] == [
        ('ana@uni.edu.ec', 'rider', ''), ('luis@uni.edu.ec', 'driver', '')]
    assert leer('nombre,correo\nJosé Núñez,j@u.ec\n', 'cp1252')[0]['nombre'] == 'José Núñez'


def test_marca_las_filas_que_no_se_pueden_crear():
    filas = leer('nombre,correo,rol\n,a@u.ec,\nB,correo-malo,\nC,c@u.ec,administrador\nD,d@u.ec,\nE,d@u.ec,\n\n')
    assert [bool(f['error']) for f in filas] == [True, True, True, False, True]
    assert [f['linea'] for f in filas] == [2, 3, 4, 5, 6]


@pytest.mark.parametrize('texto', ['', 'usuario,clave\na,b\n', 'nombre,correo\n',
                                   'nombre,correo\n' + 'A,a@u.ec\n' * 501])
def test_rechaza_archivos_no_validos(texto):
    with pytest.raises(ArchivoInvalido):
        leer(texto)


def test_claves_temporales_distintas_y_legibles():
    claves = {clave_temporal() for _ in range(50)}
    assert len(claves) == 50
    assert all(len(c) == 12 and not set(c) & set('0O1lI') for c in claves)


def test_neutraliza_formulas_en_el_resultado():
    assert celda_segura('=HYPERLINK("x")').startswith("'")
    assert celda_segura('@cmd').startswith("'")
    assert celda_segura('Ana') == 'Ana'


def test_enlace_de_traccar_conserva_servidor_e_identificador():
    enlace = enlace_traccar('https://gps.uni.edu.ec', 'bus 01&x=1')
    partes = urlsplit(enlace)
    parametros = parse_qs(partes.query)
    assert (partes.scheme, partes.netloc) == ('https', 'gps.uni.edu.ec')
    assert parametros['id'] == ['bus 01&x=1']
    assert 'x' not in parametros
    assert parametros['accuracy'] == ['highest']
    assert parametros['stop_detection'] == ['false']
    assert enlace_traccar('http://10.0.0.5:5055/', '7').startswith('http://10.0.0.5:5055/?id=7&')


@pytest.mark.parametrize('servidor,identificador', [
    ('', '1'), ('gps.uni.edu.ec', '1'), ('javascript:alert(1)', '1'), ('https://u:p@gps.ec', '1'),
    ('https://gps.ec?url=http://otro', '1'), ('https://gps.ec', '')])
def test_no_genera_enlaces_peligrosos_o_incompletos(servidor, identificador):
    assert enlace_traccar(servidor, identificador) is None
