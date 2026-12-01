"""Downloadable statistical report; the caller supplies only authorized DTOs."""
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo
import math

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.shapes import Drawing, Rect, String, Circle, Wedge, Line, PolyLine
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

ZONA_LOCAL = 'America/Guayaquil'

BLUE = colors.HexColor('#385072')
ACCENT = colors.HexColor('#0057ff')
PALE = colors.HexColor('#edf4ff')
STATUS = {'en_curso': 'En recorrido', 'completado': 'Completado', 'con_incidencias': 'Con incidencias'}


def bars(items, width=480):
    """Vector chart with a readable value and label for every category."""
    drawing = Drawing(width, max(34, len(items) * 27 + 8))
    maximum = max([v for _, v in items] + [1])
    for i, (label, value) in enumerate(items):
        y = drawing.height - 23 - i * 27
        drawing.add(String(0, y + 3, label[:31], fontName='Helvetica', fontSize=9, fillColor=BLUE))
        drawing.add(Rect(175, y, width - 220, 14, fillColor=PALE, strokeColor=None))
        drawing.add(Rect(175, y, (width - 220) * value / maximum, 14, fillColor=ACCENT, strokeColor=None))
        drawing.add(String(width - 36, y + 3, str(value), fontName='Helvetica-Bold', fontSize=9))
    return drawing


def punctuality_ring(k, width=480):
    drawing = Drawing(width, 160)
    items = [('Dentro de tolerancia', k['on_time'], ACCENT),
             ('Fuera de tolerancia', k['stops_visited']-k['on_time'], colors.HexColor('#c65d09')),
             ('Sin visita registrada', k['stops_total']-k['stops_visited'], colors.HexColor('#8793a5'))]
    drawing.add(Circle(85, 80, 66, fillColor=colors.HexColor('#d9e0ea'), strokeColor=None))
    angle = 90
    for label, count, color in items:
        extent = 360 * count / k['stops_total'] if k['stops_total'] else 0
        if extent:
            drawing.add(Wedge(85, 80, 66, angle-extent, angle, fillColor=color, strokeColor=None))
        angle -= extent
    drawing.add(Circle(85, 80, 46, fillColor=colors.white, strokeColor=None))
    text = '%s%%' % k['punctuality_pct'] if k['punctuality_pct'] is not None else 'Sin muestra'
    drawing.add(String(85, 80, text, textAnchor='middle', fontName='Helvetica-Bold', fontSize=14, fillColor=BLUE))
    for i, (label, count, color) in enumerate(items):
        y = 124-i*35
        drawing.add(Circle(183, y, 4, fillColor=color, strokeColor=None))
        drawing.add(String(196, y-3, label, fontName='Helvetica', fontSize=9, fillColor=BLUE))
        fraction = ' (%s%%)' % round(100*count/k['stops_total'], 1) if k['stops_total'] else ''
        drawing.add(String(width-8, y-3, str(count)+fraction, textAnchor='end', fontName='Helvetica-Bold', fontSize=9))
    return drawing


def completion_progress(k, width=480):
    drawing = Drawing(width, 65)
    if not k['stops_total']:
        drawing.add(String(0, 30, 'Sin muestra: no hay paradas registradas en recorridos completados.', fontSize=10, fillColor=BLUE))
        return drawing
    drawing.add(Rect(0, 32, width, 18, fillColor=PALE, strokeColor=None))
    drawing.add(Rect(0, 32, width*k['stops_pct']/100, 18, fillColor=ACCENT, strokeColor=None))
    drawing.add(String(0, 10, '%s%% - %d de %d paradas visitadas' % (
        k['stops_pct'], k['stops_visited'], k['stops_total']), fontName='Helvetica-Bold', fontSize=10, fillColor=BLUE))
    return drawing


def duration_line(rows, timezone=ZONA_LOCAL, width=480):
    rows = sorted([r for r in rows if r['duration'] is not None], key=lambda r: (r['date'], r['id']))
    drawing = Drawing(width, 215)
    if not rows:
        drawing.add(String(0, 100, 'Sin viajes completados con horas de inicio y fin registradas.', fontSize=10, fillColor=BLUE))
        return drawing
    moment = lambda r: datetime.fromisoformat(r['date'].replace('Z', '+00:00'))
    start, end = moment(rows[0]).timestamp(), moment(rows[-1]).timestamp()
    maximum = max(1, math.ceil(max(r['duration'] for r in rows)*1.15))
    x = lambda r: (width+32)/2 if start == end else 40+(width-50)*(moment(r).timestamp()-start)/(end-start)
    y = lambda r: 35+150*r['duration']/maximum
    for n in (0, maximum/2, maximum):
        yy = 35+150*n/maximum
        drawing.add(Line(40, yy, width-10, yy, strokeColor=colors.HexColor('#d9e0ea')))
        drawing.add(String(32, yy-3, '%g' % n, textAnchor='end', fontSize=9, fillColor=BLUE))
    drawing.add(String(40, 201, 'Minutos', fontSize=9, fillColor=BLUE))
    if len(rows) > 1:
        drawing.add(PolyLine([(x(r), y(r)) for r in rows], strokeColor=ACCENT, strokeWidth=2))
    for r in rows:
        drawing.add(Circle(x(r), y(r), 3, fillColor=ACCENT, strokeColor=None))
    zone = ZoneInfo(timezone)
    drawing.add(String(40, 12, moment(rows[0]).astimezone(zone).strftime('%d/%m'), fontSize=9, fillColor=BLUE))
    drawing.add(String(width-10, 12, moment(rows[-1]).astimezone(zone).strftime('%d/%m'), textAnchor='end', fontSize=9, fillColor=BLUE))
    return drawing


def gps_track(points, width=480):
    """Geographic trace with north up, equal aspect ratio, and no invented basemap."""
    drawing = Drawing(width, 220)
    if not points:
        drawing.add(String(0, 100, 'Sin posiciones GPS registradas para este viaje.', fontSize=10, fillColor=BLUE))
        return drawing
    minlat, maxlat = min(p['lat'] for p in points), max(p['lat'] for p in points)
    minlng, maxlng = min(p['lng'] for p in points), max(p['lng'] for p in points)
    factor = max(.001, math.cos(math.radians((minlat+maxlat)/2)))
    spanx, spany = max((maxlng-minlng)*factor, .00001), max(maxlat-minlat, .00001)
    scale = min((width-100)/spanx, 145/spany)
    x = lambda p: width/2+(p['lng']-(minlng+maxlng)/2)*factor*scale
    y = lambda p: 115+(p['lat']-(minlat+maxlat)/2)*scale
    drawing.add(Rect(40, 30, width-50, 170, fillColor=PALE, strokeColor=None))
    if len(points) > 1:
        drawing.add(PolyLine([(x(p), y(p)) for p in points], strokeColor=ACCENT, strokeWidth=2))
    drawing.add(Circle(x(points[0]), y(points[0]), 5, fillColor=colors.HexColor('#166534'), strokeColor=None))
    drawing.add(Circle(x(points[-1]), y(points[-1]), 3.5, fillColor=ACCENT, strokeColor=None))
    drawing.add(String(width-20, 205, 'N', fontName='Helvetica-Bold', fontSize=10, fillColor=BLUE))
    drawing.add(String(40, 10, 'Inicio verde / último punto azul. Coordenadas GPS muestreadas.', fontSize=9, fillColor=BLUE))
    return drawing


def _signal(position, stamp):
    if not position:
        return 'Sin señal GPS registrada'
    state = 'Señal antigua' if position['stale'] else 'Señal reciente'
    return '%0.5f, %0.5f - %s - %s' % (position['lat'], position['lng'], stamp(position['at']), state)


def _track_section(track, p, stamp):
    if not track:
        return [p('No hay un viaje disponible para mostrar su trazado GPS.')]
    section = [p('%s / %s / %s' % (track['route'], track['vehicle'], stamp(track['date']))),
               gps_track(track['points']),
               p('Vista del trazado sin mapa de fondo. Los puntos pertenecen al viaje seleccionado; no representan tu ubicación actual.')]
    if track['points']:
        section.append(p('Primer GPS: %s / Último GPS: %s' % (
            stamp(track['points'][0]['at']), stamp(track['points'][-1]['at']))))
    return section


def reports_pdf(data):
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, title='Reportes del usuario en tiempo real',
                            leftMargin=18*mm, rightMargin=18*mm, topMargin=16*mm, bottomMargin=17*mm)
    styles = getSampleStyleSheet()
    styles['Title'].textColor = BLUE
    styles['BodyText'].leading = 13
    def p(text, style='BodyText'):
        return Paragraph(escape(str(text)), styles[style])
    def stamp(value):
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(
            ZoneInfo(data.get('timezone', ZONA_LOCAL))).strftime('%d/%m/%Y %H:%M %Z')
    k = data['kpis']
    def number(value, unit=''):
        return 'Sin muestra' if value is None else '%s%s' % (value, unit)
    story = [p('Reportes del usuario en tiempo real', 'Title'), p(data['user']),
             p('Período: %s a %s' % (stamp(data['from']), stamp(data['at']))),
             p('Tus recorridos asignados.' if data['scope'] == 'driver' else
               'Recorridos de las rutas que sigues. No acredita que hayas viajado en el bus.'),
             p('Solo datos reales. La descarga es una captura del momento; no se actualiza.'), Spacer(1, 10)]
    if data['truncated']:
        story.append(p('Se incluyen los 1000 recorridos más recientes del período.'))
    metrics = [('Recorridos completados', k['completed']), ('En curso', k['live']),
               ('Distancia en completados', number(k['distance_km'], ' km')),
               ('Duración media', number(k['duration_min'], ' min')),
               ('Puntualidad', number(k['punctuality_pct'], '%')),
               ('Paradas cumplidas', number(k['stops_pct'], '%')), ('Incidencias', k['incidents'])]
    table = Table([[p(label), p(value)] for label, value in metrics], colWidths=[doc.width*.7, doc.width*.3])
    table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), PALE),
                              ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                              ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7)]))
    story += [table, Spacer(1, 10), p('Puntualidad de paradas', 'Heading2'),
              punctuality_ring(k),
              p('Porcentaje sobre todas las paradas registradas de recorridos completados. Sin muestra se indica expresamente.'),
              p('Cumplimiento de paradas', 'Heading2'),
              completion_progress(k),
              PageBreak(), p('Duración y actividad', 'Title'),
              p('Duración de viajes - línea temporal', 'Heading2'),
              duration_line(data.get('durations', []), data.get('timezone', ZONA_LOCAL)),
              p('Hasta 60 viajes completados más recientes, ordenados por inicio real. Cada punto corresponde a un viaje.'),
              p('Incidencias por tipo', 'Heading2')]
    categories = data['incident_types']
    story.append(bars([(i['name'], i['count']) for i in categories]) if categories else p('Sin incidencias en el período.'))
    story += [p('Recorridos iniciados - últimos 7 días', 'Heading2'),
              bars([(d['date'][8:10]+'/'+d['date'][5:7], d['count']) for d in data['daily']]),
              PageBreak(), p('Ubicación e historial', 'Title'),
              p('Ubicación de buses en curso', 'Heading2')]
    for bus in data['positions']:
        pos = bus['position']
        story.append(p('%s / %s: %s' % (bus['route'], bus['vehicle'], _signal(pos, stamp))))
    if not data['positions']:
        story.append(p('No hay buses en curso dentro de tu alcance.'))
    story += [p('La ubicación del teléfono se mantiene en el dispositivo y no se incluye en este PDF.'),
              p('Trazado GPS del viaje seleccionado', 'Heading2')]
    story += _track_section(data.get('track'), p, stamp)
    story.append(p('Historial reciente', 'Heading2'))
    if data['history']:
        rows = [[p('Ruta / fecha local'), p('Estado'), p('Distancia'), p('Duración')]]
        for trip in data['history']:
            rows.append([p(trip['route'] + ' / ' + stamp(trip['date'])),
                         p(STATUS.get(trip['status'], trip['status'])),
                         p(number(trip['distance'], ' km')),
                         p(number(trip['duration'], ' min'))])
        table = Table(rows, colWidths=[doc.width*.46, doc.width*.23, doc.width*.15, doc.width*.16], repeatRows=1)
        table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), PALE), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                  ('LINEBELOW', (0, 0), (-1, -1), .3, colors.lightgrey),
                                  ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
        story.append(table)
        if data['history_more']:
            story.append(p('Se muestran los 20 más recientes. Consulta el historial completo en la app.'))
    else:
        story.append(p('No hay recorridos reales en este período.'))
    def footer(canvas, _doc):
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(BLUE)
        canvas.drawString(18*mm, 10*mm, 'Traza bus - Reporte personal - Fuente: Odoo / GPS')
        canvas.drawRightString(A4[0]-18*mm, 10*mm, str(_doc.page))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return stream.getvalue()
