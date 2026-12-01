"""Dibujos vectoriales de la evidencia de calidad para el PDF del dashboard."""
import math
from types import SimpleNamespace

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.utils import simpleSplit

GRID = '#e0e0e0'
EMPTY = '#eeeeee'
SHADES = {'met': '#defbe6', 'risk': '#fcf4d6', 'missed': '#ffd7d9', 'unknown': EMPTY}
BAR_KINDS = ('columns', 'combo')


def _label(ctx, value):
    return 'Sin muestra' if value is None else ('%.1f' % ctx.number(value)).rstrip('0').rstrip('.')


def _message(width, height, y, content):
    drawing = Drawing(width, height)
    drawing.add(String(0, y, content, fontSize=10))
    return drawing


def _wrapped(drawing, content, width, x, y, step, limit=None, **style):
    lines = simpleSplit(content, style.get('fontName', 'Helvetica'), 9, width)[:limit]
    for n, line in enumerate(lines):
        drawing.add(String(x, y - n * step, line, fontSize=9, **style))


def _table(ctx, chart, rows):
    columns = chart['columns']
    if not isinstance(columns, list) or not 1 <= len(columns) <= 10:
        raise ValueError('Tabla inválida')
    cell_width = ctx.width / len(columns)
    height = 55 + len(rows) * 48
    d = Drawing(ctx.width, height)
    for i, column in enumerate(columns):
        _wrapped(d, ctx.text(column), cell_width - 10, i * cell_width + 4, height - 12, 10, 3, fontName='Helvetica-Bold')
    for i, row in enumerate(rows):
        if len(row['values']) != len(columns):
            raise ValueError('Fila inválida')
        y = height - 55 - i * 48
        d.add(Line(0, y - 24, ctx.width, y - 24, strokeColor=ctx.color(GRID)))
        for j, value in enumerate(row['values']):
            _wrapped(d, ctx.text(str(value)), cell_width - 10, j * cell_width + 4, y + 10, 10, 4)
    if not rows:
        d.add(String(0, 4, 'Sin registros en esta selección.', fontSize=10))
    return d


def _heat_cell(ctx, drawing, cell, x, y, cell_width):
    fill = ctx.color(SHADES.get(cell['state'], EMPTY))
    drawing.add(Rect(x + 2, y - 5, cell_width - 4, 30, strokeColor=None, fillColor=fill))
    unit = ' ' + ctx.text(cell['unit']) if cell['value'] is not None else ''
    drawing.add(String(x + cell_width / 2, y + 7, _label(ctx, cell['value']) + unit, fontSize=10, textAnchor='middle'))


def _heatmap(ctx, chart, rows):
    columns = chart['columns']
    if not isinstance(columns, list) or len(columns) > 20:
        raise ValueError('Matriz inválida')
    if not columns:
        return _message(ctx.width, 70, 30, 'Sin rutas en esta selección.')
    height = 68 + len(rows) * 34
    d = Drawing(ctx.width, height)
    start, cell_width = 170, (ctx.width - 170) / len(columns)
    for i, column in enumerate(columns):
        _wrapped(d, ctx.text(column['label']), cell_width - 10, start + (i + .5) * cell_width, height - 12, 11,
                 textAnchor='middle')
    for i, row in enumerate(rows):
        if len(row['cells']) != len(columns):
            raise ValueError('Fila de matriz inválida')
        y = height - 58 - i * 34
        _wrapped(d, ctx.text(row['label']), start - 12, 0, y + 10, 11, 2)
        for j, cell in enumerate(row['cells']):
            _heat_cell(ctx, d, cell, start + j * cell_width, y, cell_width)
    return d


def _stacked_row(ctx, drawing, row, series, y, maximum):
    drawing.add(String(0, y, ctx.text(row.get('short', row['label'])), fontSize=9))
    x, span = 170, ctx.width - 210
    drawing.add(Rect(x, y - 5, span, 18, fillColor=ctx.color(EMPTY), strokeColor=None))
    total = 0
    for j, value in enumerate(row['values']):
        value = ctx.number(value)
        segment = max(0, value) / maximum * span
        drawing.add(Rect(x, y - 5, segment, 18, fillColor=ctx.color(series[j]['color']), strokeColor=None))
        if segment > 30:
            drawing.add(String(x + segment / 2, y, _label(ctx, value), fontSize=9, textAnchor='middle'))
        x += segment
        total += value
    drawing.add(String(ctx.width, y, _label(ctx, total), textAnchor='end', fontSize=10))


def _stacked(ctx, chart, rows, series):
    maximum = max([1] + [sum(ctx.number(v) or 0 for v in r['values']) for r in chart['rows']])
    height = 65 + len(rows) * 28
    d = Drawing(ctx.width, height)
    for i, s in enumerate(series):
        x = i * ctx.width / max(1, len(series))
        d.add(Rect(x, 5, 8, 8, fillColor=ctx.color(s['color']), strokeColor=None))
        d.add(String(x + 14, 5, ctx.text(s['label']), fontSize=9))
    d.add(String(ctx.width, height - 12, '0 - ' + _label(ctx, maximum) + ' eventos', fontSize=9, textAnchor='end'))
    for i, row in enumerate(rows):
        if len(row['values']) != len(series):
            raise ValueError('Conteos inválidos')
        _stacked_row(ctx, d, row, series, height - 40 - i * 28, maximum)
    return d


def _vertical_range(ctx, chart, full_rows):
    if chart['kind'] == 'scatter':
        values = [ctx.number(r['y']) for r in full_rows]
        low = max(0, math.floor(min(values, default=100) - .5))
        return low, max(low + 1, math.ceil(max(values, default=low + 1) + .5))
    values = [ctx.number(v) for r in full_rows for v in r['values'] if v is not None]
    if chart['kind'] in BAR_KINDS or chart.get('unit') != '%':
        low = min([0] + values)
    else:
        low = max(0, math.floor((min(values, default=100) - 1) / 5) * 5)
    return low, ctx.number(chart.get('max')) or max(1, math.ceil(max(values, default=0) * 1.1))


def _frame(ctx, chart, drawing, legend, height, legend_height):
    """Ejes, cuadrícula, datos de contexto y leyenda; devuelve las escalas."""
    full_rows = chart['rows']
    min_y, max_y = _vertical_range(ctx, chart, full_rows)
    xs = [ctx.number(r['x']) for r in full_rows] if chart['kind'] == 'scatter' else []
    min_x = max(0, math.floor(min(xs, default=0) * .9 / 10) * 10)
    max_x = max(min_x + 10, math.ceil(max(xs, default=1) * 1.1 / 10) * 10)
    left, right, bottom = 55, ctx.width - 20, 45 + legend_height
    top = height - 30

    def y(value):
        return bottom + (value - min_y) / (max_y - min_y) * (top - bottom)

    for i, fact in enumerate(chart.get('facts', [])):
        content = ctx.text(fact['label']) + ': ' + _label(ctx, fact['value']) + ' ' + ctx.text(fact.get('unit', ''))
        drawing.add(String(i * ctx.width / 3, height - 12, content, fontSize=9))
    for fraction in (0, .5, 1):
        position = bottom + fraction * (top - bottom)
        drawing.add(Line(left, position, right, position, strokeColor=ctx.color(GRID)))
        drawing.add(String(left - 8, position - 3, _label(ctx, min_y + fraction * (max_y - min_y)), textAnchor='end', fontSize=9))
    for i, item in enumerate(legend):
        x, legend_y = (i % 3) * ctx.width / 3, legend_height - (i // 3) * 13
        drawing.add(Rect(x, legend_y, 7, 7, strokeColor=None, fillColor=ctx.color(item['color'])))
        drawing.add(String(x + 12, legend_y, ctx.text(item['label'], 45), fontSize=8))
    return SimpleNamespace(y=y, min_x=min_x, max_x=max_x, left=left, bottom=bottom, span=right - left, height=height)


def _scatter(ctx, chart, rows, drawing, scale):
    maximum_size = max([1] + [ctx.number(r.get('size', 0)) for r in chart['rows']])
    for row in rows:
        x = scale.left + (ctx.number(row['x']) - scale.min_x) / (scale.max_x - scale.min_x) * scale.span
        if chart.get('id') == 'route_scatter':
            radius = 4
        else:
            radius = 2 + 6.5 * math.sqrt(max(0, ctx.number(row.get('size', 0))) / maximum_size)
        drawing.add(Circle(x, scale.y(ctx.number(row['y'])), radius, fillColor=ctx.color(row['color']),
                           strokeColor=colors.white, strokeWidth=.5, fillOpacity=.65))
    for fraction in (0, .5, 1):
        value = scale.min_x + fraction * (scale.max_x - scale.min_x)
        drawing.add(String(scale.left + fraction * scale.span, scale.bottom - 16, _label(ctx, value), textAnchor='middle', fontSize=9))
    drawing.add(String(scale.left + scale.span / 2, scale.bottom - 31, ctx.text(chart['xLabel']), textAnchor='middle', fontSize=9))
    drawing.add(String(0, scale.height - 10, ctx.text(chart['yLabel']), fontSize=9))


def _point(ctx, drawing, previous, x, y, color):
    """Un punto de una serie, unido al anterior; devuelve el punto para el siguiente tramo."""
    if previous:
        drawing.add(Line(previous[0], previous[1], x, y, strokeColor=ctx.color(color), strokeWidth=2))
    drawing.add(Circle(x, y, 3, fillColor=ctx.color(color), strokeColor=None))
    return x, y


def _bars(ctx, kind, series, drawing, scale, row, start, group_width):
    for j, value in enumerate(row['values']):
        if value is None or (kind == 'combo' and j > 0):
            continue
        value = ctx.number(value)
        count = 1 if kind == 'combo' else len(series)
        x = start + .15 * group_width + j * .7 * group_width / count
        bar_width = max(.5, .7 * group_width / count - 3)
        drawing.add(Rect(x, min(scale.y(0), scale.y(value)), bar_width, abs(scale.y(value) - scale.y(0)),
                         fillColor=ctx.color(series[j]['color']), strokeColor=None))


def _combo_lines(ctx, rows, series, drawing, scale, group_width):
    for j, s in enumerate(series[1:], 1):
        previous = None
        for i, row in enumerate(rows):
            value = ctx.number(row['values'][j])
            x = scale.left + (i + .5) * group_width
            previous = None if value is None else _point(ctx, drawing, previous, x, scale.y(value), s['color'])


def _columns(ctx, kind, rows, series, drawing, scale):
    group_width = scale.span / max(1, len(rows))
    for i, row in enumerate(rows):
        if len(row['values']) != len(series):
            raise ValueError('Columnas inválidas')
        _bars(ctx, kind, series, drawing, scale, row, scale.left + i * group_width, group_width)
        if len(rows) <= 6 or i % math.ceil(len(rows) / 5) == 0 or i == len(rows) - 1:
            drawing.add(String(scale.left + (i + .5) * group_width, scale.bottom - 16,
                               ctx.text(row.get('short', row['label']), 20), textAnchor='middle', fontSize=9))
    if kind == 'combo':
        _combo_lines(ctx, rows, series, drawing, scale, group_width)


def _labelled(index, total):
    """Rótulos del eje horizontal que caben sin superponerse."""
    return total <= 10 or index % math.ceil(total / 8) == 0 or index == total - 1


def _line(ctx, rows, series, j, drawing, scale):
    previous = None
    for i, row in enumerate(rows):
        if len(row['values']) != len(series):
            raise ValueError('Serie inválida')
        value = ctx.number(row['values'][j])
        x = scale.left + (i / max(1, len(rows) - 1) if len(rows) > 1 else .5) * scale.span
        previous = None if value is None else _point(ctx, drawing, previous, x, scale.y(value), series[j]['color'])
        if j == 0 and _labelled(i, len(rows)):
            drawing.add(String(x, scale.bottom - 16, ctx.text(row['label']), fontSize=9, textAnchor='middle'))


def _multiline(ctx, rows, series, drawing, scale):
    for j in range(len(series)):
        _line(ctx, rows, series, j, drawing, scale)


def _plot(ctx, chart, rows, series):
    kind = chart['kind']
    legend = series
    if kind == 'scatter':
        keys = {r.get('filterKey') for r in rows}
        legend = [s for s in chart.get('legend', []) if s['key'] in keys]
    legend_height = math.ceil(len(legend) / 3) * 13
    height = 245 + legend_height
    if not rows:
        return _message(ctx.width, height, 115, 'Sin mediciones en esta selección.')
    d = Drawing(ctx.width, height)
    scale = _frame(ctx, chart, d, legend, height, legend_height)
    if kind == 'scatter':
        _scatter(ctx, chart, rows, d, scale)
    elif kind in BAR_KINDS:
        _columns(ctx, kind, rows, series, d, scale)
    else:
        _multiline(ctx, rows, series, d, scale)
    return d


def quality_drawing(chart, rows, width, number, text, color):
    ctx = SimpleNamespace(width=width, number=number, text=text, color=color)
    kind = chart['kind']
    series = chart.get('series', [])
    if not isinstance(series, list) or len(series) > 6:
        raise ValueError('Series inválidas')
    if kind == 'table':
        return _table(ctx, chart, rows)
    if kind == 'heatmap':
        return _heatmap(ctx, chart, rows)
    if kind == 'stacked':
        return _stacked(ctx, chart, rows, series)
    return _plot(ctx, chart, rows, series)
