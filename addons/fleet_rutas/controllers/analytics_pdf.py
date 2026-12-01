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


def chart_drawing(chart, rows, accent, width=745):
    """Cada segmento incluye todos sus puntos, con unidades y escala explícita."""
    if chart.get('kind') in ('heatmap', 'multiline', 'columns', 'scatter', 'stacked', 'combo', 'table'):
        return quality_drawing(chart, rows, width, number, text, safe_color)
    target = number(chart.get('target'))
    maximum = max(1, number(chart.get('max')) or max([1, (target or 0) * 1.2] + [number(r.get('value')) or 0 for r in rows]))
    unit = text(chart.get('unit', ''), 30)
    is_line = chart.get('kind') == 'line'
    height = 210 if chart.get('kind') in ('gauge', 'donut') else 195 if is_line else max(90, len(rows) * 26 + 24)
    d = Drawing(width, height)
    if chart.get('kind') == 'gauge':
        value = number(rows[0].get('value')) if rows else None
        target = target or 0
        high = chart.get('better') == 1
        warning = max(0, target - 5) if high else min(maximum, target + max(target * .25, 1 if target == 0 else 0))
        bounds = [0, warning, target, maximum] if high else [0, target, warning, maximum]
        shades = ['#da1e28', '#b28600', '#198038'] if high else ['#198038', '#b28600', '#da1e28']
        for i, color in enumerate(shades):
            if bounds[i + 1] > bounds[i]:
                d.add(ring_sector(190, 70, 95, 77, 180 - 180 * bounds[i] / maximum,
                                  180 - 180 * bounds[i + 1] / maximum, safe_color(color)))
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
        d.add(String(365, 70, 'Objetivo editable de análisis', fontSize=10, fillColor=colors.HexColor('#525252')))
        return d
    if chart.get('kind') == 'donut':
        total = sum(max(0, number(r.get('value')) or 0) for r in rows)
        d.add(Circle(160, 105, 74, fillColor=colors.HexColor('#e0e0e0'), strokeColor=None))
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
    left = 45 if is_line else 260
    right = width - 72
    span = right - left
    d.add(String(left, height - 12, '0', fontSize=9, fillColor=colors.HexColor('#525252')))
    d.add(String(right, height - 12, display(maximum) + ' ' + unit,
                 fontSize=9, textAnchor='end', fillColor=colors.HexColor('#525252')))
    previous = None
    if not rows:
        d.add(String(0, height / 2, 'Sin recorridos medidos en esta selección.', fontSize=10))
    if is_line:
        if target is not None:
            y = 35 + min(1, target / maximum) * 125
            d.add(Line(left, y, right, y, strokeColor=colors.HexColor('#525252'), strokeDashArray=[4, 3]))
        for frac in (0, .5, 1):
            y = 35 + frac * 125
            d.add(Line(left, y, right, y, strokeColor=colors.HexColor('#e0e0e0')))
            d.add(String(left - 8, y - 3, display(maximum * frac), fontSize=9, textAnchor='end'))
    for index, row in enumerate(rows):
        value = number(row.get('value'))
        label = text(row.get('label', ''))
        fraction = 0 if value is None else max(0, min(1, value / maximum))
        if is_line:
            x = left + span * (index / max(1, len(rows) - 1) if len(rows) > 1 else .5)
            y = 35 + 125 * fraction
            if value is not None:
                if previous:
                    d.add(Line(previous[0], previous[1], x, y, strokeColor=safe_color(chart.get('color')), strokeWidth=2))
                d.add(Circle(x, y, 3, fillColor=safe_color(chart.get('color')), strokeColor=None))
                previous = (x, y)
            else:
                previous = None
            if len(rows) < 13 or index % math.ceil(len(rows) / 10) == 0 or index == len(rows) - 1:
                d.add(String(x, 15, label, fontSize=8, textAnchor='middle'))
                d.add(String(x, y + 10, display(value), fontSize=8, textAnchor='middle'))
        else:
            y = height - 36 - index * 26
            for n, line in enumerate(simpleSplit(label, 'Helvetica', 9, left - 14)[:2]):
                d.add(String(0, y + 3 - n * 11, line, fontSize=9))
            d.add(Rect(left, y - 5, span, 14, strokeColor=None, fillColor=colors.HexColor('#eeeeee')))
            if value is not None:
                d.add(Rect(left, y - 5, span * fraction, 14, strokeColor=None, fillColor=safe_color(row.get('color'))))
            if target is not None:
                x_target = left + span * max(0, min(1, target / maximum))
                d.add(Line(x_target, y - 8, x_target, y + 12, strokeColor=colors.HexColor('#393939')))
            d.add(String(width, y - 1, display(value), fontSize=9, textAnchor='end'))
    return d


def render_analysis(payload, color='#0057ff'):
    """Instantánea vectorial con la misma cuadrícula de tarjetas y gráficos de la web."""
    from reportlab.pdfgen import canvas
    from reportlab.graphics import renderPDF
    if not isinstance(payload, dict):
        raise ValueError('Instantánea inválida')
    cards, charts, filters = payload['cards'], payload['charts'], payload['filters']
    summary = payload.get('page') == 'resumen'
    if not (isinstance(cards, list) and (4 <= len(cards) <= 12 if summary else len(cards) == 4) and
            isinstance(charts, list) and
            1 <= len(charts) <= 12 and isinstance(filters, list) and len(filters) <= 10):
        raise ValueError('Estructura inválida')
    width, margin, gap = 1120, 24, 14
    row_count = math.ceil(len(charts) / 2)
    chart_height = 294
    extra = (math.ceil(len(cards) / 4) - 1) * (108 + gap)
    height = 336 + extra + row_count * (chart_height + gap)
    output = io.BytesIO()
    c = canvas.Canvas(output, pagesize=(width, height), pageCompression=1)
    c.setTitle(text(payload['title']))
    c.setAuthor('Traza bus')
    ink, muted = safe_color('#385072'), safe_color('#64748b')
    accent = safe_color(color, '#0057ff')
    c.setFillColor(safe_color('#f4f7fb')); c.rect(0, 0, width, height, fill=1, stroke=0)
    def label(value, x, y, size=10, bold=False, fill=None, max_width=None, lines=1):
        c.setFillColor(fill or ink); c.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
        content=text(str(value), 800)
        wrapped=simpleSplit(content, 'Helvetica-Bold' if bold else 'Helvetica', size, max_width) if max_width else [content]
        for i,line in enumerate(wrapped[:lines]): c.drawString(x, y-i*(size+3), line)
    def card_box(x,y,w,h):
        c.setFillColor(colors.white);c.setStrokeColor(safe_color('#e1e7ef'));c.setLineWidth(.7)
        c.rect(x,y,w,h,fill=1,stroke=1)
    label(text(payload['title'])+' · Traza bus', margin, height-34, 21, True)
    label('Actualizado: '+text(payload.get('updated','')), margin, height-54, 10, fill=muted)
    tabs=['Resumen','Operación','Incidencias','Rutas y paradas','Calidad e integración']
    selected={'resumen':0,'rutas':1,'incidencias':2,'paradas':3,'calidad':4}.get(payload.get('page'),1)
    tab_width=(width-2*margin)/len(tabs)
    for i,title in enumerate(tabs):
        c.setFillColor(accent if i==selected else colors.white)
        c.rect(margin+i*tab_width,height-99,tab_width-4,30,fill=1,stroke=0)
        label(title, margin+i*tab_width+12, height-87, 11, True, colors.white if i==selected else muted)
    context=' · '.join(text(f) for f in filters)
    label(context,margin,height-118,10,fill=muted,max_width=width-2*margin,lines=2)
    label(text(payload.get('sample',''),500),margin,height-145,9,fill=muted,max_width=width-2*margin,lines=2)
    card_width=(width-2*margin-3*gap)/4
    for i,card in enumerate(cards):
        x=margin+(i%4)*(card_width+gap);y=height-274-(i//4)*(108+gap)
        card_box(x,y,card_width,108)
        label(card['label'],x+12,y+88,10,fill=muted,max_width=card_width-24)
        label(display(number(card.get('value')))+' '+text(card.get('unit',''),30),x+12,y+60,22,True)
        if 'target' in card:
            target='Meta '+('≥' if card.get('better')==1 else '≤')+' '+display(number(card['target']))+' '+text(card.get('unit',''),30)
            state=card.get('status');shade={'met':'#107c41','risk':'#806300','missed':'#c42b34'}.get(state,'#64748b')
            label(target+' · '+text(card.get('statusLabel','')),x+12,y+37,8,fill=safe_color(shade))
        if card.get('detail'):label(card['detail'],x+12,y+16,8,fill=muted,max_width=card_width-24)
        evolution=card.get('evolution') or {}
        delta=number(evolution.get('delta'))
        if delta is not None:
            label(('Sube ' if delta>0 else 'Baja ' if delta<0 else 'Igual ')+display(abs(delta))+' '+text(evolution.get('unit',''),20)+' · '+text(evolution.get('label',''),80),x+12,y+16,8,fill=safe_color('#107c41' if evolution.get('good') else '#c42b34'))
        spark=card.get('spark') or []
        if isinstance(spark,list) and len(spark)>1 and len(spark)<=2000:
            points=[number(v) for v in spark];valid=[v for v in points if v is not None]
            if valid:
                low,high=min(valid),max(valid);previous=None
                c.setStrokeColor(safe_color(card.get('color')));c.setLineWidth(1)
                for j,v in enumerate(points):
                    if v is None:previous=None;continue
                    point=(x+card_width-80+60*j/(len(points)-1),y+58+20*(v-low)/max(1,high-low))
                    if previous:c.line(*previous,*point)
                    previous=point
    facts=payload.get('facts',[])
    if not isinstance(facts,list) or len(facts)>10:raise ValueError('Resumen inválido')
    label(' · '.join(text(f['label'],80)+': '+display(number(f.get('value')))+' '+text(f.get('unit',''),30) for f in facts),margin,height-294-extra,10,fill=muted,max_width=width-2*margin,lines=1)
    top=height-310-extra
    for i,chart in enumerate(charts):
        rows=chart['rows']
        if not isinstance(rows,list) or len(rows)>10000: raise ValueError('Muestra demasiado grande')
        x=margin+(i%2)*((width-2*margin-gap)/2+gap);y=top-(i//2)*(chart_height+gap)-chart_height
        w=(width-2*margin-gap)/2
        card_box(x,y,w,chart_height)
        heading=text(chart['title'])+(' ('+text(chart.get('unit',''),30)+')' if chart.get('unit') else '')
        label(heading,x+14,y+chart_height-23,12,True,max_width=w-28,lines=2)
        if chart.get('viewLabel'):label('Vista: '+text(chart['viewLabel']),x+14,y+chart_height-36,8,fill=muted)
        c.setStrokeColor(safe_color('#e5eaf1'));c.setLineWidth(.5);c.line(x+14,y+chart_height-43,x+w-14,y+chart_height-43)
        graph=chart_drawing(chart,rows,accent,745)
        available_w,available_h=w-28,chart_height-95
        scale=min(available_w/graph.width,available_h/max(1,graph.height))
        c.saveState();c.translate(x+14+(available_w-graph.width*scale)/2,y+48+(available_h-graph.height*scale)/2);c.scale(scale,scale);renderPDF.draw(graph,c,0,0);c.restoreState()
        note=text(chart.get('note',''),800)
        label(note,x+14,y+32,8,fill=muted,max_width=w-28,lines=3)
    label('Traza bus · Instantánea de la selección. Los datos sin muestra no equivalen a cero.',margin,11,8,fill=muted)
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
