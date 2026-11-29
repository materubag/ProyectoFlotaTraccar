"""Horario semanal del conductor en una tabla: horas de salida por día."""
from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DIAS = ('Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo')
AZUL, SUAVE, LINEA = colors.HexColor('#385072'), colors.HexColor('#edf4ff'), colors.HexColor('#9aa4b5')


def tabla_semana(semana):
    """Filas por hora de salida y columnas por día: ``(horas, {(hora, columna): [recorridos]})``."""
    celdas = {}
    for columna, dia in enumerate(semana['days']):
        for recorrido in dia['trips']:
            celdas.setdefault((recorrido['start'], columna), []).append(recorrido)
    return sorted({hora for hora, _columna in celdas}), celdas


def _fecha(texto):
    return date.fromisoformat(texto).strftime('%d/%m/%Y')


def horario_pdf(semana):
    salida = BytesIO()
    documento = SimpleDocTemplate(salida, pagesize=landscape(A4), title='Horario semanal',
                                  leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    titulo = ParagraphStyle('titulo', fontName='Helvetica-Bold', fontSize=16, textColor=AZUL, leading=20)
    normal = ParagraphStyle('normal', fontName='Helvetica', fontSize=9, leading=12)
    celda = ParagraphStyle('celda', parent=normal, fontSize=8, leading=10)
    cabeza = ParagraphStyle('cabeza', parent=celda, fontName='Helvetica-Bold', textColor=colors.white, alignment=1)
    contenido = [
        Paragraph('Traza bus · Horario semanal', titulo),
        Paragraph(escape('Conductor: %s · Del %s al %s · %d recorridos' % (
            semana['driver'], _fecha(semana['from']), _fecha(semana['to']), semana['total'])), normal),
        Spacer(1, 5 * mm)]
    horas, celdas = tabla_semana(semana)
    if not horas:
        contenido.append(Paragraph('No hay recorridos asignados en esta semana.', normal))
    else:
        filas = [[Paragraph('Salida', cabeza)] + [
            Paragraph('%s<br/>%s' % (DIAS[i], _fecha(d['date'])[:5]), cabeza) for i, d in enumerate(semana['days'])]]
        for hora in horas:
            fila = [Paragraph('<b>%s</b>' % hora, celda)]
            for columna in range(7):
                textos = ['<b>%s</b><br/>Bus %s<br/>%s → %s<br/>hasta %s' % tuple(escape(v or '—') for v in (
                    r['route'], r['vehicle'], r['origin'], r['destination'], r['end']))
                    for r in celdas.get((hora, columna), [])]
                # La fuente base no incluye la flecha.
                fila.append(Paragraph('<br/><br/>'.join(textos).replace('→', 'a'), celda))
            filas.append(fila)
        ancho = documento.width
        tabla = Table(filas, colWidths=[18 * mm] + [(ancho - 18 * mm) / 7] * 7, repeatRows=1)
        tabla.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), AZUL), ('BACKGROUND', (0, 1), (0, -1), SUAVE),
            ('GRID', (0, 0), (-1, -1), 0.5, LINEA), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
        contenido.append(tabla)
    documento.build(contenido)
    return salida.getvalue()
