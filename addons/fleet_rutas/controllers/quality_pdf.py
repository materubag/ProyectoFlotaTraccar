"""Dibujos vectoriales de la evidencia de calidad para el PDF del dashboard."""
import math

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.utils import simpleSplit


def quality_drawing(chart, rows, width, number, text, color):
    def label(value):
        return 'Sin muestra' if value is None else ('%.1f' % number(value)).rstrip('0').rstrip('.')

    kind = chart['kind']
    series = chart.get('series', [])
    if not isinstance(series, list) or len(series) > 6:
        raise ValueError('Series inválidas')
    if kind == 'table':
        columns = chart['columns']
        if not isinstance(columns, list) or not 1 <= len(columns) <= 10:
            raise ValueError('Tabla inválida')
        cell_width = width / len(columns)
        height = 55 + len(rows) * 48
        d = Drawing(width, height)
        for i, column in enumerate(columns):
            for n, line in enumerate(simpleSplit(text(column), 'Helvetica-Bold', 9, cell_width - 10)[:3]):
                d.add(String(i * cell_width + 4, height - 12 - n * 10, line, fontName='Helvetica-Bold', fontSize=9))
        for i, row in enumerate(rows):
            if len(row['values']) != len(columns):
                raise ValueError('Fila inválida')
            y = height - 55 - i * 48
            d.add(Line(0, y - 24, width, y - 24, strokeColor=color('#e0e0e0')))
            for j, value in enumerate(row['values']):
                for n, line in enumerate(simpleSplit(text(str(value)), 'Helvetica', 9, cell_width - 10)[:4]):
                    d.add(String(j * cell_width + 4, y + 10 - n * 10, line, fontSize=9))
        if not rows:
            d.add(String(0, 4, 'Sin registros en esta selección.', fontSize=10))
        return d
    if kind == 'heatmap':
        columns = chart['columns']
        if not isinstance(columns, list) or len(columns) > 20:
            raise ValueError('Matriz inválida')
        if not columns:
            d = Drawing(width, 70)
            d.add(String(0, 30, 'Sin rutas en esta selección.', fontSize=10))
            return d
        height = 68 + len(rows) * 34
        d = Drawing(width, height)
        start, cell_width = 170, (width - 170) / len(columns)
        for i, column in enumerate(columns):
            for n, line in enumerate(simpleSplit(text(column['label']), 'Helvetica', 9, cell_width - 10)):
                d.add(String(start + (i + .5) * cell_width, height - 12 - n * 11, line, fontSize=9, textAnchor='middle'))
        shades = {'met': '#defbe6', 'risk': '#fcf4d6', 'missed': '#ffd7d9', 'unknown': '#eeeeee'}
        for i, row in enumerate(rows):
            if len(row['cells']) != len(columns):
                raise ValueError('Fila de matriz inválida')
            y = height - 58 - i * 34
            for n, line in enumerate(simpleSplit(text(row['label']), 'Helvetica', 9, start - 12)[:2]):
                d.add(String(0, y + 10 - n * 11, line, fontSize=9))
            for j, cell in enumerate(row['cells']):
                x = start + j * cell_width
                d.add(Rect(x + 2, y - 5, cell_width - 4, 30, strokeColor=None, fillColor=color(shades.get(cell['state'], '#eeeeee'))))
                d.add(String(x + cell_width / 2, y + 7, label(cell['value']) + (' ' + text(cell['unit']) if cell['value'] is not None else ''), fontSize=10, textAnchor='middle'))
        return d
    if kind == 'stacked':
        maximum = max([1] + [sum(number(v) or 0 for v in r['values']) for r in chart['rows']])
        height = 65 + len(rows) * 28
        d = Drawing(width, height)
        for i, s in enumerate(series):
            x = i * width / max(1, len(series))
            d.add(Rect(x, 5, 8, 8, fillColor=color(s['color']), strokeColor=None))
            d.add(String(x + 14, 5, text(s['label']), fontSize=9))
        d.add(String(width, height - 12, '0 - ' + label(maximum) + ' eventos', fontSize=9, textAnchor='end'))
        for i, row in enumerate(rows):
            if len(row['values']) != len(series):
                raise ValueError('Conteos inválidos')
            y = height - 40 - i * 28
            d.add(String(0, y, text(row.get('short', row['label'])), fontSize=9))
            x, span = 170, width - 210
            d.add(Rect(x, y - 5, span, 18, fillColor=color('#eeeeee'), strokeColor=None))
            total = 0
            for j, value in enumerate(row['values']):
                value = number(value)
                segment = max(0, value) / maximum * span
                d.add(Rect(x, y - 5, segment, 18, fillColor=color(series[j]['color']), strokeColor=None))
                if segment > 30:
                    d.add(String(x + segment / 2, y, label(value), fontSize=9, textAnchor='middle'))
                x += segment
                total += value
            d.add(String(width, y, label(total), textAnchor='end', fontSize=10))
        return d

    scatter = kind == 'scatter'
    if scatter:
        keys = {r.get('filterKey') for r in rows}
        legend = [s for s in chart.get('legend', []) if s['key'] in keys]
    else:
        legend = series
    legend_height = math.ceil(len(legend) / 3) * 13
    height = 245 + legend_height
    d = Drawing(width, height)
    if not rows:
        d.add(String(0, 115, 'Sin mediciones en esta selección.', fontSize=10))
        return d
    full_rows = chart['rows']
    values = [number(r['y']) for r in full_rows] if scatter else [number(v) for r in full_rows for v in r['values'] if v is not None]
    min_y = max(0, math.floor(min(values, default=100) - .5)) if scatter else min([0]+values) if kind in ('columns', 'combo') or chart.get('unit') != '%' else max(0, math.floor((min(values, default=100) - 1) / 5) * 5)
    max_y = max(min_y + 1, math.ceil(max(values, default=min_y + 1) + .5)) if scatter else number(chart.get('max')) or max(1, math.ceil(max(values, default=0) * 1.1))
    xs = [number(r['x']) for r in full_rows] if scatter else []
    min_x = max(0, math.floor(min(xs, default=0) * .9 / 10) * 10)
    max_x = max(min_x + 10, math.ceil(max(xs, default=1) * 1.1 / 10) * 10)
    left, right, bottom = 55, width - 20, 45 + legend_height
    span = right - left
    top = height - 30
    y = lambda value: bottom + (value - min_y) / (max_y - min_y) * (top - bottom)
    for i, fact in enumerate(chart.get('facts', [])):
        d.add(String(i * width / 3, height - 12, text(fact['label']) + ': ' + label(fact['value']) + ' ' + text(fact.get('unit', '')), fontSize=9))
    for fraction in (0, .5, 1):
        pos = bottom + fraction * (top - bottom)
        d.add(Line(left, pos, right, pos, strokeColor=color('#e0e0e0')))
        d.add(String(left - 8, pos - 3, label(min_y + fraction * (max_y - min_y)), textAnchor='end', fontSize=9))
    for i, item in enumerate(legend):
        x, yy = (i % 3) * width / 3, legend_height - (i // 3) * 13
        d.add(Rect(x, yy, 7, 7, strokeColor=None, fillColor=color(item['color'])))
        d.add(String(x + 12, yy, text(item['label'], 45), fontSize=8))
    if scatter:
        maximum_size = max([1] + [number(r.get('size', 0)) for r in full_rows])
        for row in rows:
            x = left + (number(row['x']) - min_x) / (max_x - min_x) * span
            radius = 4 if chart.get('id') == 'route_scatter' else 2 + 6.5 * math.sqrt(max(0, number(row.get('size', 0))) / maximum_size)
            d.add(Circle(x, y(number(row['y'])), radius, fillColor=color(row['color']), strokeColor=colors.white, strokeWidth=.5, fillOpacity=.65))
        for fraction in (0, .5, 1):
            d.add(String(left + fraction * span, bottom - 16, label(min_x + fraction * (max_x - min_x)), textAnchor='middle', fontSize=9))
        d.add(String(left + span / 2, bottom - 31, text(chart['xLabel']), textAnchor='middle', fontSize=9))
        d.add(String(0, height - 10, text(chart['yLabel']), fontSize=9))
    elif kind in ('columns', 'combo'):
        group_width = span / max(1, len(rows))
        for i, row in enumerate(rows):
            if len(row['values']) != len(series):
                raise ValueError('Columnas inválidas')
            for j, value in enumerate(row['values']):
                if value is None or (kind == 'combo' and j > 0):
                    continue
                value = number(value)
                count = 1 if kind == 'combo' else len(series)
                x = left + i * group_width + .15 * group_width + j * .7 * group_width / count
                bar_width = max(.5, .7 * group_width / count - 3)
                d.add(Rect(x, min(y(0),y(value)), bar_width, abs(y(value) - y(0)), fillColor=color(series[j]['color']), strokeColor=None))
            if len(rows)<=6 or i % math.ceil(len(rows)/5)==0 or i==len(rows)-1:
                d.add(String(left + (i + .5) * group_width, bottom - 16, text(row.get('short', row['label']), 20), textAnchor='middle', fontSize=9))
        if kind == 'combo':
            for j, s in enumerate(series[1:], 1):
                previous = None
                for i, row in enumerate(rows):
                    value = number(row['values'][j])
                    x = left + (i + .5) * group_width
                    if value is not None:
                        if previous:
                            d.add(Line(previous[0], previous[1], x, y(value), strokeColor=color(s['color']), strokeWidth=2))
                        d.add(Circle(x, y(value), 3, fillColor=color(s['color']), strokeColor=None))
                        previous = (x, y(value))
                    else:
                        previous = None
    else:
        for j, s in enumerate(series):
            previous = None
            for i, row in enumerate(rows):
                if len(row['values']) != len(series):
                    raise ValueError('Serie inválida')
                value = number(row['values'][j])
                x = left + (i / max(1, len(rows) - 1) if len(rows) > 1 else .5) * span
                if value is not None:
                    if previous:
                        d.add(Line(previous[0], previous[1], x, y(value), strokeColor=color(s['color']), strokeWidth=2))
                    d.add(Circle(x, y(value), 3, fillColor=color(s['color']), strokeColor=None))
                    previous = (x, y(value))
                else:
                    previous = None
                if j == 0 and (len(rows) <= 10 or i % math.ceil(len(rows) / 8) == 0 or i == len(rows) - 1):
                    d.add(String(x, bottom - 16, text(row['label']), fontSize=9, textAnchor='middle'))
    return d
