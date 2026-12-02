"""Exportación vectorial de la instantánea de gráficos seleccionada en el cliente."""
import io
import json
import math
import re

from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.utils import simpleSplit
from werkzeug.exceptions import BadRequest, Forbidden

from odoo import http
from odoo.http import content_disposition, request
from .quality_pdf import quality_drawing

GRID = '#e0e0e0'
MUTED_TEXT = '#525252'
SLATE = '#64748b'
BAD_STRUCTURE = 'Estructura inválida'


def number(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('Valor numérico inválido')
    return float(value)


def text(value, limit=240):
    if not isinstance(value, str):
        raise ValueError('Texto inválido')
    return value[:limit].replace('\u2013', '-').replace('\u2014', '-')


def display(value):
    return 'Sin muestra' if value is None else ('%.1f' % value).rstrip('0').rstrip('.')


def safe_color(value, fallback='#0f62fe'):
    return colors.HexColor(value if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value) else fallback)


def ring_sector(cx, cy, radius, inner, start, end, color):
    steps = max(2, int(abs(end - start) / 3))
    angles = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
    points = []
    for r, values in ((radius, angles), (inner, reversed(angles))):
        for angle in values:
            points.extend([cx + r * math.cos(angle), cy + r * math.sin(angle)])
    return Polygon(points, fillColor=color, strokeColor=None)


def _gauge_bands(drawing, chart, target, maximum):
    high = chart.get('better') == 1
    slack = 1 if target == 0 else 0
    warning = max(0, target - 5) if high else min(maximum, target + max(target * .25, slack))
    bounds = [0, warning, target, maximum] if high else [0, target, warning, maximum]
    shades = ['#da1e28', '#b28600', '#198038'] if high else ['#198038', '#b28600', '#da1e28']
    for i, color in enumerate(shades):
        if bounds[i + 1] > bounds[i]:
            drawing.add(ring_sector(190, 70, 95, 77, 180 - 180 * bounds[i] / maximum,
                                    180 - 180 * bounds[i + 1] / maximum, safe_color(color)))


def _gauge(chart, rows, width, height, target, maximum, unit):
    d = Drawing(width, height)
    value = number(rows[0].get('value')) if rows else None
    target = target or 0
    _gauge_bands(d, chart, target, maximum)
    angle = math.pi * (1 - target / maximum)
    d.add(Line(190 + 72 * math.cos(angle), 70 + 72 * math.sin(angle),
               190 + 103 * math.cos(angle), 70 + 103 * math.sin(angle), strokeColor=colors.black, strokeWidth=2))
    if value is not None:
        angle = math.pi * (1 - max(0, min(1, value / maximum)))
        d.add(Line(190, 70, 190 + 63 * math.cos(angle), 70 + 63 * math.sin(angle), strokeColor=colors.black, strokeWidth=3))
        d.add(Circle(190, 70, 4, fillColor=colors.black))
    d.add(String(88, 48, '0', fontSize=10))
    d.add(String(290, 48, display(maximum), fontSize=10, textAnchor='end'))
    d.add(String(365, 128, display(value) + (' ' + unit if value is not None else ''), fontSize=28))
    d.add(String(365, 94, 'Meta de referencia: ' + display(target) + ' ' + unit, fontSize=12))
    d.add(String(365, 70, 'Objetivo editable de análisis', fontSize=10, fillColor=colors.HexColor(MUTED_TEXT)))
    return d


def _donut(rows, width, height, unit):
    d = Drawing(width, height)
    total = sum(max(0, number(r.get('value')) or 0) for r in rows)
    d.add(Circle(160, 105, 74, fillColor=colors.HexColor(GRID), strokeColor=None))
    d.add(Circle(160, 105, 52, fillColor=colors.white, strokeColor=None))
    accumulated = 0
    for i, row in enumerate(rows):
        value = max(0, number(row.get('value')) or 0)
        color = safe_color(row.get('color'))
        if total and value:
            d.add(ring_sector(160, 105, 74, 52, 90 - accumulated / total * 360,
                              90 - (accumulated + value) / total * 360, color))
        accumulated += value
        y = 175 - i * 23
        d.add(Rect(315, y, 8, 8, fillColor=color, strokeColor=None))
        d.add(String(335, y, text(row['label']), fontSize=10))
        d.add(String(width - 20, y, display(value), textAnchor='end', fontSize=10))
    d.add(String(160, 108, display(total), fontSize=25, textAnchor='middle'))
    d.add(String(160, 88, unit, fontSize=10, textAnchor='middle'))
    return d


def _line_axis(drawing, target, maximum, left, right):
    if target is not None:
        y = 35 + min(1, target / maximum) * 125
        drawing.add(Line(left, y, right, y, strokeColor=colors.HexColor(MUTED_TEXT), strokeDashArray=[4, 3]))
    for frac in (0, .5, 1):
        y = 35 + frac * 125
        drawing.add(Line(left, y, right, y, strokeColor=colors.HexColor(GRID)))
        drawing.add(String(left - 8, y - 3, display(maximum * frac), fontSize=9, textAnchor='end'))


def _line_points(drawing, chart, rows, maximum, left, span):
    previous = None
    for index, row in enumerate(rows):
        value = number(row.get('value'))
        label = text(row.get('label', ''))
        fraction = 0 if value is None else max(0, min(1, value / maximum))
        x = left + span * (index / max(1, len(rows) - 1) if len(rows) > 1 else .5)
        y = 35 + 125 * fraction
        if value is not None:
            color = safe_color(chart.get('color'))
            if previous:
                drawing.add(Line(previous[0], previous[1], x, y, strokeColor=color, strokeWidth=2))
            drawing.add(Circle(x, y, 3, fillColor=color, strokeColor=None))
            previous = (x, y)
        else:
            previous = None
        if len(rows) < 13 or index % math.ceil(len(rows) / 10) == 0 or index == len(rows) - 1:
            drawing.add(String(x, 15, label, fontSize=8, textAnchor='middle'))
            drawing.add(String(x, y + 10, display(value), fontSize=8, textAnchor='middle'))


def _horizontal_bars(drawing, rows, target, maximum, left, span, width, height):
    for index, row in enumerate(rows):
        value = number(row.get('value'))
        label = text(row.get('label', ''))
        fraction = 0 if value is None else max(0, min(1, value / maximum))
        y = height - 36 - index * 26
        for n, line in enumerate(simpleSplit(label, 'Helvetica', 9, left - 14)[:2]):
            drawing.add(String(0, y + 3 - n * 11, line, fontSize=9))
        drawing.add(Rect(left, y - 5, span, 14, strokeColor=None, fillColor=colors.HexColor('#eeeeee')))
        if value is not None:
            drawing.add(Rect(left, y - 5, span * fraction, 14, strokeColor=None, fillColor=safe_color(row.get('color'))))
        if target is not None:
            x_target = left + span * max(0, min(1, target / maximum))
            drawing.add(Line(x_target, y - 8, x_target, y + 12, strokeColor=colors.HexColor('#393939')))
        drawing.add(String(width, y - 1, display(value), fontSize=9, textAnchor='end'))


def _series(chart, rows, width, height, target, maximum, unit):
    """Líneas o barras horizontales sobre una misma escala."""
    d = Drawing(width, height)
    is_line = chart.get('kind') == 'line'
    left = 45 if is_line else 260
    right = width - 72
    span = right - left
    d.add(String(left, height - 12, '0', fontSize=9, fillColor=colors.HexColor(MUTED_TEXT)))
    d.add(String(right, height - 12, display(maximum) + ' ' + unit,
                 fontSize=9, textAnchor='end', fillColor=colors.HexColor(MUTED_TEXT)))
    if not rows:
        d.add(String(0, height / 2, 'Sin recorridos medidos en esta selección.', fontSize=10))
    if is_line:
        _line_axis(d, target, maximum, left, right)
        _line_points(d, chart, rows, maximum, left, span)
    else:
        _horizontal_bars(d, rows, target, maximum, left, span, width, height)
    return d


def _chart_height(kind, rows):
    if kind in ('gauge', 'donut'):
        return 210
    return 195 if kind == 'line' else max(90, len(rows) * 26 + 24)


def chart_drawing(chart, rows, width=745):
    """Cada segmento incluye todos sus puntos, con unidades y escala explícita."""
    kind = chart.get('kind')
    if kind in ('heatmap', 'multiline', 'columns', 'scatter', 'stacked', 'combo', 'table'):
        return quality_drawing(chart, rows, width, number, text, safe_color)
    target = number(chart.get('target'))
    maximum = max(1, number(chart.get('max')) or max([1, (target or 0) * 1.2] + [number(r.get('value')) or 0 for r in rows]))
    unit = text(chart.get('unit', ''), 30)
    height = _chart_height(kind, rows)
    if kind == 'gauge':
        return _gauge(chart, rows, width, height, target, maximum, unit)
    if kind == 'donut':
        return _donut(rows, width, height, unit)
    return _series(chart, rows, width, height, target, maximum, unit)


class _Sheet:
    """Lienzo de la instantánea con los estilos que comparten sus bloques."""

    def __init__(self, canvas, width, margin, accent):
        self.c, self.width, self.margin, self.accent = canvas, width, margin, accent
        self.ink, self.muted = safe_color('#385072'), safe_color(SLATE)

    def label(self, value, x, y, size=10, bold=False, fill=None, max_width=None, lines=1):
        font = 'Helvetica-Bold' if bold else 'Helvetica'
        self.c.setFillColor(fill or self.ink)
        self.c.setFont(font, size)
        content = text(str(value), 800)
        wrapped = simpleSplit(content, font, size, max_width) if max_width else [content]
        for i, line in enumerate(wrapped[:lines]):
            self.c.drawString(x, y - i * (size + 3), line)

    def card_box(self, x, y, w, h):
        self.c.setFillColor(colors.white)
        self.c.setStrokeColor(safe_color('#e1e7ef'))
        self.c.setLineWidth(.7)
        self.c.rect(x, y, w, h, fill=1, stroke=1)


def _header(sheet, payload, filters, height):
    c, margin, width = sheet.c, sheet.margin, sheet.width
    sheet.label(text(payload['title']) + ' · Traza bus', margin, height - 34, 21, True)
    sheet.label('Actualizado: ' + text(payload.get('updated', '')), margin, height - 54, 10, fill=sheet.muted)
    tabs = ['Resumen', 'Operación', 'Incidencias', 'Rutas y paradas', 'Calidad e integración']
    selected = {'resumen': 0, 'rutas': 1, 'incidencias': 2, 'paradas': 3, 'calidad': 4}.get(payload.get('page'), 1)
    tab_width = (width - 2 * margin) / len(tabs)
    for i, title in enumerate(tabs):
        c.setFillColor(sheet.accent if i == selected else colors.white)
        c.rect(margin + i * tab_width, height - 99, tab_width - 4, 30, fill=1, stroke=0)
        sheet.label(title, margin + i * tab_width + 12, height - 87, 11, True, colors.white if i == selected else sheet.muted)
    context = ' · '.join(text(f) for f in filters)
    sheet.label(context, margin, height - 118, 10, fill=sheet.muted, max_width=width - 2 * margin, lines=2)
    sheet.label(text(payload.get('sample', ''), 500), margin, height - 145, 9, fill=sheet.muted, max_width=width - 2 * margin, lines=2)


def _target_line(sheet, card, x, y):
    sign = '≥' if card.get('better') == 1 else '≤'
    target = 'Meta ' + sign + ' ' + display(number(card['target'])) + ' ' + text(card.get('unit', ''), 30)
    shade = {'met': '#107c41', 'risk': '#806300', 'missed': '#c42b34'}.get(card.get('status'), SLATE)
    sheet.label(target + ' · ' + text(card.get('statusLabel', '')), x + 12, y + 37, 8, fill=safe_color(shade))


def _evolution_line(sheet, card, x, y):
    evolution = card.get('evolution') or {}
    delta = number(evolution.get('delta'))
    if delta is None:
        return
    if delta > 0:
        word = 'Sube '
    else:
        word = 'Baja ' if delta < 0 else 'Igual '
    content = (word + display(abs(delta)) + ' ' + text(evolution.get('unit', ''), 20) + ' · '
               + text(evolution.get('label', ''), 80))
    sheet.label(content, x + 12, y + 16, 8, fill=safe_color('#107c41' if evolution.get('good') else '#c42b34'))


def _spark(sheet, card, x, y, card_width):
    spark = card.get('spark') or []
    if not (isinstance(spark, list) and 1 < len(spark) <= 2000):
        return
    points = [number(v) for v in spark]
    valid = [v for v in points if v is not None]
    if not valid:
        return
    low, high = min(valid), max(valid)
    previous = None
    sheet.c.setStrokeColor(safe_color(card.get('color')))
    sheet.c.setLineWidth(1)
    for j, v in enumerate(points):
        if v is None:
            previous = None
            continue
        point = (x + card_width - 80 + 60 * j / (len(points) - 1), y + 58 + 20 * (v - low) / max(1, high - low))
        if previous:
            sheet.c.line(*previous, *point)
        previous = point


def _card(sheet, card, x, y, card_width):
    sheet.card_box(x, y, card_width, 108)
    sheet.label(card['label'], x + 12, y + 88, 10, fill=sheet.muted, max_width=card_width - 24)
    sheet.label(display(number(card.get('value'))) + ' ' + text(card.get('unit', ''), 30), x + 12, y + 60, 22, True)
    if 'target' in card:
        _target_line(sheet, card, x, y)
    if card.get('detail'):
        sheet.label(card['detail'], x + 12, y + 16, 8, fill=sheet.muted, max_width=card_width - 24)
    _evolution_line(sheet, card, x, y)
    _spark(sheet, card, x, y, card_width)


def _chart_box(sheet, chart, x, y, w, chart_height):
    from reportlab.graphics import renderPDF
    c = sheet.c
    rows = chart['rows']
    if not isinstance(rows, list) or len(rows) > 10000:
        raise ValueError('Muestra demasiado grande')
    sheet.card_box(x, y, w, chart_height)
    heading = text(chart['title']) + (' (' + text(chart.get('unit', ''), 30) + ')' if chart.get('unit') else '')
    sheet.label(heading, x + 14, y + chart_height - 23, 12, True, max_width=w - 28, lines=2)
    if chart.get('viewLabel'):
        sheet.label('Vista: ' + text(chart['viewLabel']), x + 14, y + chart_height - 36, 8, fill=sheet.muted)
    c.setStrokeColor(safe_color('#e5eaf1'))
    c.setLineWidth(.5)
    c.line(x + 14, y + chart_height - 43, x + w - 14, y + chart_height - 43)
    graph = chart_drawing(chart, rows, 745)
    available_w, available_h = w - 28, chart_height - 95
    scale = min(available_w / graph.width, available_h / max(1, graph.height))
    c.saveState()
    c.translate(x + 14 + (available_w - graph.width * scale) / 2, y + 48 + (available_h - graph.height * scale) / 2)
    c.scale(scale, scale)
    renderPDF.draw(graph, c, 0, 0)
    c.restoreState()
    note = text(chart.get('note', ''), 800)
    sheet.label(note, x + 14, y + 32, 8, fill=sheet.muted, max_width=w - 28, lines=3)


def _validate(payload):
    if not isinstance(payload, dict):
        raise ValueError('Instantánea inválida')
    cards, charts, filters = payload['cards'], payload['charts'], payload['filters']
    summary = payload.get('page') == 'resumen'
    if not isinstance(cards, list) or not (4 <= len(cards) <= 12 if summary else len(cards) == 4):
        raise ValueError(BAD_STRUCTURE)
    if not isinstance(charts, list) or not 1 <= len(charts) <= 12:
        raise ValueError(BAD_STRUCTURE)
    if not isinstance(filters, list) or len(filters) > 10:
        raise ValueError(BAD_STRUCTURE)
    return cards, charts, filters


def render_analysis(payload, color='#0057ff'):
    """Instantánea vectorial con la misma cuadrícula de tarjetas y gráficos de la web."""
    from reportlab.pdfgen import canvas
    cards, charts, filters = _validate(payload)
    width, margin, gap = 1120, 24, 14
    row_count = math.ceil(len(charts) / 2)
    chart_height = 294
    extra = (math.ceil(len(cards) / 4) - 1) * (108 + gap)
    height = 336 + extra + row_count * (chart_height + gap)
    output = io.BytesIO()
    c = canvas.Canvas(output, pagesize=(width, height), pageCompression=1)
    c.setTitle(text(payload['title']))
    c.setAuthor('Traza bus')
    sheet = _Sheet(c, width, margin, safe_color(color, '#0057ff'))
    c.setFillColor(safe_color('#f4f7fb'))
    c.rect(0, 0, width, height, fill=1, stroke=0)
    _header(sheet, payload, filters, height)
    card_width = (width - 2 * margin - 3 * gap) / 4
    for i, card in enumerate(cards):
        _card(sheet, card, margin + (i % 4) * (card_width + gap), height - 274 - (i // 4) * (108 + gap), card_width)
    facts = payload.get('facts', [])
    if not isinstance(facts, list) or len(facts) > 10:
        raise ValueError('Resumen inválido')
    summary = ' · '.join(text(f['label'], 80) + ': ' + display(number(f.get('value'))) + ' ' + text(f.get('unit', ''), 30)
                         for f in facts)
    sheet.label(summary, margin, height - 294 - extra, 10, fill=sheet.muted, max_width=width - 2 * margin, lines=1)
    top = height - 310 - extra
    w = (width - 2 * margin - gap) / 2
    for i, chart in enumerate(charts):
        x = margin + (i % 2) * (w + gap)
        y = top - (i // 2) * (chart_height + gap) - chart_height
        _chart_box(sheet, chart, x, y, w, chart_height)
    sheet.label('Traza bus · Instantánea de la selección. Los datos sin muestra no equivalen a cero.',
                margin, 11, 8, fill=sheet.muted)
    c.save()
    return output.getvalue()


class FleetAnalysisPdf(http.Controller):
    @http.route('/fleet_rutas/analisis/pdf', auth='user', type='http', methods=['POST'])
    def export_pdf(self, payload='', **kwargs):
        # Respeta los permisos existentes; no usa sudo para acceder a registros operativos.
        if not request.env['fleet.metricas.recorrido'].check_access_rights('read', raise_exception=False):
            raise Forbidden()
        if len(payload) > 2_000_000:
            raise BadRequest('La selección es demasiado grande para exportar.')
        try:
            data = json.loads(payload)
            color = request.env['ir.config_parameter'].sudo().get_param('fleet_rutas.color_primary', '#0057ff')
            pdf = render_analysis(data, color)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, ArithmeticError):
            raise BadRequest('La instantánea de gráficos es inválida.')
        page = data.get('page', 'calidad' if data['title'] == 'Análisis de calidad' else 'rutas')
        if page not in ('resumen', 'rutas', 'incidencias', 'paradas', 'calidad'):
            page = 'rutas'
        return request.make_response(pdf, headers=[('Content-Type', 'application/pdf'),
            ('Content-Disposition', content_disposition('dashboard-' + page + '.pdf')),
            ('Cache-Control', 'no-store')])
