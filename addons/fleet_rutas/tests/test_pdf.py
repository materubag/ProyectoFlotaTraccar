"""Caja blanca de los informes PDF: cada tipo de gráfico, entradas inválidas y permisos."""
import json
from types import SimpleNamespace

import pytest

pytest.importorskip('reportlab')

import odoo_doble as doble
from odoo_doble import Entorno, Parametros, Tabla


@pytest.fixture
def importar(monkeypatch):
    return doble.instalar(monkeypatch)


def paginas(pdf):
    assert pdf.startswith(b'%PDF')
    assert pdf.rstrip().endswith(b'%%EOF')
    return pdf.count(b'/Type /Page\n')


SERIES = [{'key': 'a', 'label': 'A', 'color': '#0057ff'}, {'key': 'b', 'label': 'B', 'color': '#109d73'}]


def filas(n, valores=(1, 2)):
    return [{'key': str(i), 'label': 'Ruta %d' % i, 'short': 'R%d' % i, 'values': list(valores)} for i in range(n)]


def grafico(tipo, rows, **extra):
    return dict({'id': 'g_' + tipo, 'title': 'Gráfico ' + tipo, 'kind': tipo, 'unit': '%', 'rows': rows}, **extra)


def todos_los_graficos():
    celdas = [{'key': 'm', 'value': 90, 'unit': '%', 'state': 'met'},
              {'key': 'n', 'value': None, 'unit': '', 'state': 'unknown'}]
    puntos = [{'key': '1', 'filterKey': '1', 'label': 'V1', 'x': 20, 'y': 80, 'size': 5, 'color': '#0057ff'},
              {'key': '2', 'filterKey': '2', 'label': 'V2', 'x': 40, 'y': 90, 'size': 0, 'color': '#109d73'}]
    barras = [{'key': 'a', 'label': 'Parada', 'value': 4, 'color': '#0057ff'},
              {'key': 'b', 'label': 'Sin dato', 'value': None, 'color': 'rojo'}]
    return [
        grafico('bar', barras, target=3, viewLabel='2 de 2', note='Nota'),
        grafico('bar', []),
        grafico('line', [{'label': str(i), 'value': None if i == 2 else i} for i in range(15)], target=5, color='#0057ff'),
        grafico('gauge', [{'value': 80}], max=100, target=95, better=1),
        grafico('gauge', [{'value': None}], max=250, target=200, better=-1),
        grafico('donut', [{'label': 'Completado', 'value': 3, 'color': '#0057ff'},
                          {'label': 'Cancelado', 'value': 0, 'color': '#a19f9d'}]),
        grafico('table', [{'key': '1', 'values': ['A', 'B']}], columns=['Uno', 'Dos']),
        grafico('table', [], columns=['Uno']),
        grafico('heatmap', [{'key': '1', 'label': 'Norte', 'cells': celdas}],
                columns=[{'key': 'm', 'label': 'Puntualidad'}, {'key': 'n', 'label': 'Precisión'}]),
        grafico('heatmap', [], columns=[]),
        grafico('stacked', filas(2, (60, 1)), series=SERIES),
        grafico('multiline', filas(12, (50, None)), series=SERIES, max=100),
    ]


def otros_graficos():
    puntos = [{'key': '1', 'filterKey': '1', 'label': 'V1', 'x': 20, 'y': 80, 'size': 5, 'color': '#0057ff'}]
    return [
        grafico('scatter', puntos, xLabel='Tiempo', yLabel='Retraso', legend=[{'key': '1', 'label': 'R1', 'color': '#0057ff'}]),
        grafico('scatter', [dict(puntos[0])], id='route_scatter', xLabel='X', yLabel='Y'),
        grafico('columns', filas(9, (-3, None)), series=SERIES, unit='min',
                facts=[{'label': 'Media', 'value': 1.5, 'unit': 'min'}]),
        grafico('combo', filas(3, (5, 1)) + [{'key': 'x', 'label': 'Sin', 'values': [2, None]}], series=SERIES),
        grafico('columns', [], series=SERIES),
        grafico('multiline', filas(1, (None, 3)), series=SERIES, unit='s'),
    ]


def instantanea(graficos, pagina='rutas', tarjetas=4):
    tarjeta = {'label': 'Puntualidad', 'value': 80.0, 'unit': '%', 'color': '#0057ff', 'target': 95, 'better': 1,
               'status': 'missed', 'statusLabel': 'Fuera', 'spark': [1, None, 3, 4], 'detail': 'detalle',
               'evolution': {'delta': 2.0, 'unit': 'pp', 'label': 'hoy', 'good': True}}
    return {'page': pagina, 'title': 'Análisis de operación', 'updated': '10:00', 'filters': ['Todas'],
            'sample': 'Muestra', 'cards': [dict(tarjeta) for _ in range(tarjetas)],
            'facts': [{'label': 'Recorridos', 'value': 3, 'unit': ''}], 'charts': graficos}


def test_todos_los_tipos_de_grafico_se_dibujan(importar):
    m = importar('controllers.analytics_pdf')
    assert paginas(m.render_analysis(instantanea(todos_los_graficos()))) == 1
    assert paginas(m.render_analysis(instantanea(otros_graficos(), 'calidad'), 'no-es-color')) == 1


@pytest.mark.parametrize('tarjetas', [4, 8, 12])
def test_el_resumen_admite_varias_filas_de_tarjetas(importar, tarjetas):
    m = importar('controllers.analytics_pdf')
    assert paginas(m.render_analysis(instantanea(otros_graficos()[:2], 'resumen', tarjetas))) == 1


@pytest.mark.parametrize('cambios', [
    {'cards': []}, {'charts': []}, {'filters': ['x'] * 11}, {'facts': [{}] * 11}, {'facts': 'x'},
    {'title': 5}, {'cards': [{'label': 'a', 'value': float('nan')}] * 4},
    {'charts': [grafico('bar', 'no es lista')]},
    {'charts': [grafico('table', [], columns=[])]},
    {'charts': [grafico('table', [{'values': [1]}], columns=['a', 'b'])]},
    {'charts': [grafico('heatmap', [], columns=[{'label': 'c'}] * 21)]},
    {'charts': [grafico('heatmap', [{'label': 'r', 'cells': []}], columns=[{'label': 'c'}])]},
    {'charts': [grafico('stacked', filas(1, (1,)), series=SERIES)]},
    {'charts': [grafico('columns', filas(1, (1,)), series=SERIES)]},
    {'charts': [grafico('multiline', filas(1, (1,)), series=SERIES)]},
    {'charts': [grafico('columns', [], series=SERIES * 4)]},
])
def test_instantaneas_invalidas_se_rechazan(importar, cambios):
    m = importar('controllers.analytics_pdf')
    entrada = dict(instantanea(otros_graficos()[:1]), **cambios)
    with pytest.raises((ValueError, TypeError, KeyError)):
        m.render_analysis(entrada)


def test_una_instantanea_que_no_es_objeto_se_rechaza(importar):
    sujeto = importar('controllers.analytics_pdf')
    with pytest.raises(ValueError):
        sujeto.render_analysis([])


@pytest.mark.parametrize('valor', [True, '3', float('inf')])
def test_numeros_no_validos(importar, valor):
    sujeto = importar('controllers.analytics_pdf')
    with pytest.raises(ValueError):
        sujeto.number(valor)


@pytest.fixture
def web(importar, monkeypatch):
    m = importar('controllers.analytics_pdf')
    permiso = [True]
    env = Entorno({'fleet.metricas.recorrido': Tabla(check_access_rights=lambda *a, **k: permiso[0]),
                   'ir.config_parameter': Parametros()})
    monkeypatch.setattr(m, 'request', SimpleNamespace(
        env=env, make_response=lambda cuerpo, headers: SimpleNamespace(data=cuerpo, headers=dict(headers))))
    return SimpleNamespace(m=m, c=m.FleetAnalysisPdf(), permiso=permiso)


@pytest.mark.parametrize('pagina,archivo', [('resumen', 'resumen'), ('paradas', 'paradas'), ('otra', 'rutas')])
def test_descarga_con_nombre_segun_la_pantalla(web, pagina, archivo):
    respuesta = web.c.export_pdf(json.dumps(instantanea(otros_graficos()[:1], pagina)))
    assert respuesta.headers['Content-Type'] == 'application/pdf'
    assert 'dashboard-%s.pdf' % archivo in respuesta.headers['Content-Disposition']
    assert respuesta.headers['Cache-Control'] == 'no-store'


def test_la_descarga_exige_permiso_tamano_y_formato(web):
    from werkzeug.exceptions import BadRequest, Forbidden
    for payload in ('{', '[]', 'x' * 2_000_001):
        with pytest.raises(BadRequest):
            web.c.export_pdf(payload)
    web.permiso[0] = False
    with pytest.raises(Forbidden):
        web.c.export_pdf('{}')


def semana(recorridos):
    dias = [{'date': '2026-11-%02d' % (23 + i), 'trips': recorridos if i == 0 else []} for i in range(7)]
    return {'driver': 'Luis <Mora>', 'from': '2026-11-23', 'to': '2026-11-29', 'total': len(recorridos), 'days': dias}


def test_horario_semanal_con_y_sin_recorridos(importar):
    m = importar('controllers.horario_pdf')
    viaje = {'start': '07:00', 'end': '07:30', 'route': 'Norte & Sur', 'vehicle': None,
             'origin': 'A', 'destination': 'B'}
    horas, celdas = m.tabla_semana(semana([viaje, dict(viaje, start='06:00'), viaje]))
    assert horas == ['06:00', '07:00']
    assert len(celdas[('07:00', 0)]) == 2
    assert paginas(m.horario_pdf(semana([viaje]))) == 1
    assert paginas(m.horario_pdf(semana([]))) == 1


def reporte(**cambios):
    viaje = {'route': 'Norte', 'date': '2026-11-27T12:00:00Z', 'status': 'completado', 'distance': 5, 'duration': 30, 'id': 1}
    datos = {'user': 'Ana', 'timezone': 'America/Guayaquil', 'from': '2026-11-01T00:00:00Z', 'at': '2026-11-29T00:00:00Z',
             'scope': 'rider', 'truncated': False,
             'kpis': {'completed': 2, 'live': 1, 'distance_km': 10, 'duration_min': 30, 'punctuality_pct': 50,
                      'stops_pct': 75, 'stops_total': 4, 'stops_visited': 3, 'on_time': 2, 'incidents': 1},
             'durations': [viaje, dict(viaje, id=2, date='2026-11-28T12:00:00Z', duration=45)],
             'incident_types': [{'name': 'Retraso', 'count': 1}], 'daily': [{'date': '2026-11-28', 'count': 2}],
             'positions': [{'route': 'Norte', 'vehicle': 'B1', 'position': None},
                           {'route': 'Sur', 'vehicle': 'B2', 'position': {
                               'lat': -1.2, 'lng': -78.6, 'at': '2026-11-28T12:00:00Z', 'stale': True}}],
             'track': {'route': 'Norte', 'vehicle': 'B1', 'date': viaje['date'], 'points': [
                 {'lat': -1.25, 'lng': -78.62, 'at': viaje['date']}, {'lat': -1.26, 'lng': -78.61, 'at': viaje['date']}]},
             'history': [viaje], 'history_more': True}
    datos.update(cambios)
    return datos


def test_reporte_personal_completo(importar):
    m = importar('controllers.reports_pdf')
    assert paginas(m.reports_pdf(reporte())) >= 3
    assert paginas(m.reports_pdf(reporte(scope='driver', truncated=True))) >= 3


def test_reporte_personal_sin_datos_no_inventa_valores(importar):
    m = importar('controllers.reports_pdf')
    vacio = {'completed': 0, 'live': 0, 'distance_km': None, 'duration_min': None, 'punctuality_pct': None,
             'stops_pct': None, 'stops_total': 0, 'stops_visited': 0, 'on_time': 0, 'incidents': 0}
    pdf = m.reports_pdf(reporte(kpis=vacio, durations=[], incident_types=[], positions=[], track=None, history=[]))
    assert paginas(pdf) >= 2
    sin_puntos = reporte()
    sin_puntos['track']['points'] = []
    assert paginas(m.reports_pdf(sin_puntos)) >= 3


def test_dibujos_del_reporte_en_los_limites(importar):
    m = importar('controllers.reports_pdf')
    assert m.bars([]).height == 34
    un_viaje = [{'date': '2026-11-28T12:00:00Z', 'duration': 0, 'id': 1}]
    assert m.duration_line(un_viaje).width == 480
    assert m.gps_track([{'lat': 0, 'lng': 0}]).height == 220
