"""Gráficos locais para o painel e o relatório em PDF."""
import re
from io import BytesIO

from fastapi import HTTPException, Response
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit


PDF_BACKGROUND = '#DFE0E6'


def detail_pages(canvas, sections, width, height):
    from reportlab.lib.utils import simpleSplit
    for title, items in sections:
        y = 0
        for rank, (name, value) in enumerate(items, 1):
            lines = simpleSplit(' '.join(name.split()) or '(vazio)', 'Helvetica', 10, width-225)
            for index, line in enumerate(lines):
                if y < 36:
                    canvas.showPage()
                    canvas.setFillColor(HexColor(PDF_BACKGROUND))
                    canvas.rect(0, 0, width, height, fill=1, stroke=0)
                    canvas.setFillColor(HexColor('#062B40'))
                    canvas.rect(0, height-58, width, 58, fill=1, stroke=0)
                    canvas.setFillColor(HexColor('#FFFFFF'))
                    canvas.setFont('Helvetica-Bold', 13)
                    canvas.drawString(30, height-34, 'FileFlow  /  '+title[:75])
                    canvas.drawRightString(width-30, height-34, f'{len(items)} itens')
                    y = height-88
                canvas.setFillColor(HexColor('#FFFFFF' if rank%2 else '#F0F5FA'))
                canvas.rect(24, y-6, width-48, 22, fill=1, stroke=0)
                canvas.setFillColor(HexColor('#122D42'))
                canvas.setFont('Helvetica', 10)
                canvas.drawString(86, y, line)
                if index == 0:
                    canvas.drawString(34, y, str(rank))
                    canvas.setFont('Helvetica-Bold', 10)
                    canvas.drawRightString(width-36, y, fmt(value))
                y -= 22


def charts(report, dimension, op, kind):
    values = [v for _, v in report['points']]
    if not values:
        return []
    pie = (op in ('count', 'sum') and report['groups'] <= 12
           and min(values) >= 0 and max(values) > 0)
    if kind in ('bar', 'line', 'pie'):
        return [] if kind == 'pie' and not pie else [kind]
    if (dimension['type'] == 'Data' or 'stats' in dimension) and len(values) > 1 and all(k for k, _ in report['points']):
        return ['line', 'bar']
    return ['bar', 'pie'] if pie and 2 <= len(values) <= 6 else ['bar']


def fmt(n):
    return f'{n:,.4f}'.rstrip('0').rstrip('.').translate(str.maketrans(',.', '.,'))


def palette_for(colors):
    if colors is None:
        return ['#115B82', '#00AC92', '#EBAC42', '#DE6066', '#7764C3', '#489ADC']
    if not isinstance(colors, list) or len(colors) != 6 or not all(
            isinstance(c, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', c) for c in colors):
        raise HTTPException(422, 'Escolha seis cores válidas.')
    return colors


def pdf(report, measure, group, scope, term, colors=None):
    if not report['charts']:
        raise HTTPException(422, 'Não há gráfico disponível para esta seleção.')
    buf = BytesIO()
    c = Canvas(buf, pagesize=(842, 595))
    c.setTitle('FileFlow | Painel de BI')
    ink, blue = '#172950', palette_for(colors)[0]
    palette = [blue, '#009B92', '#9461C7', '#E88739', '#DF5674', '#538BAC',
               '#557936', '#8672E3', '#AD546A', '#3984BF', '#B49630', '#32745B']
    palette[:6] = palette_for(colors)
    points = report['points']
    values = [v for _, v in points]
    count = len(points)

    def label(x, y, value, size=11, color=ink, width=760):
        text = ' '.join(str(value).split())
        lines = simpleSplit(text[:300], 'Helvetica-Bold', size, width)
        text = lines[0] if lines else ''
        if len(lines) > 1 or c.stringWidth(text, 'Helvetica-Bold', size) > width:
            text = text[:int(width / size * 1.3)] + '...'
            while len(text) > 3 and c.stringWidth(text, 'Helvetica-Bold', size) > width:
                text = text[:-4] + '...'
        c.setFillColor(HexColor(color))
        c.setFont('Helvetica-Bold', size)
        c.drawString(x, y, text)

    for page, kind in enumerate(report['charts'], 1):
        c.setFillColor(HexColor(PDF_BACKGROUND))
        c.rect(0, 0, 842, 595, fill=1, stroke=0)
        label(36, 551, 'FILEFLOW    /    ANÁLISE DE DADOS', 12, ink)
        label(36, 510, measure + ' por ' + group, 21)
        label(36, 484, 'Filtro: ' + scope + '  /  ' + (term or 'Todos os valores'))
        label(36, 466, report.get('period', ''), 10, ink)
        for i, (name, value) in enumerate([('Resultado', report['total']), ('Linhas filtradas', report['matched']),
                                          ('Linhas usadas', report['used']), ('Grupos', report['groups'])]):
            x = 36 + i*195
            c.setFillColor(HexColor('#EFF4FF'))
            c.roundRect(x, 390, 182, 68, 9, fill=1, stroke=0)
            label(x+12, 435, name)
            label(x+12, 404, fmt(value), 17, ink, 160)
        low = min(0, *values)
        span = max(0, *values) - low or 1
        step = 460/count
        zero = 110 - low/span*220
        if kind != 'pie':
            c.setStrokeColor(HexColor('#ACBCDD'))
            c.line(36, zero, 496, zero)
        start = 90
        for i, (key, value) in enumerate(points):
            x = 36 + (i+.5)*step
            y = zero + value/span*220
            color = palette[i] if kind == 'pie' else palette[3] if value < 0 else blue
            c.setFillColor(HexColor(color))
            if kind == 'pie':
                angle = 360*value/sum(values)
                if angle:
                    c.wedge(145, 93, 403, 351, start, angle, stroke=0, fill=1)
                start += angle
            elif kind == 'bar':
                c.rect(x-step*.31, min(zero,y), step*.62, abs(y-zero), fill=1, stroke=0)
            else:
                c.setStrokeColor(HexColor(blue))
                c.setLineWidth(2)
                if i:
                    c.line(x-step, zero+values[i-1]/span*220, x, y)
                c.circle(x, y, 4, fill=1, stroke=0)
            if kind != 'pie':
                label(x-4, 87, i+1)
            row = 348-i*22
            label(520, row, str(i+1)+'. '+(key or '(vazio)'), 10, ink, 170)
            label(697, row, fmt(value), 10, ink, 110)
        label(36, 40, f"{count} de {report['groups']} grupos exibidos. Indicadores incluem todos os grupos filtrados.", 10)
        label(750, 40, f"{page} / {len(report['charts'])}")
        if page < len(report['charts']):
            c.showPage()
    detail_pages(c, report.get('details', []), 842, 595)
    c.save()
    return Response(buf.getvalue(), media_type='application/pdf',
                    headers={'Content-Disposition': 'attachment; filename="fileflow-painel.pdf"'})
