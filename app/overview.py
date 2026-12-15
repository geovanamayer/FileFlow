"""Resumo automático das linhas que passaram pelos filtros do painel."""
from collections import Counter
from io import BytesIO
from unicodedata import normalize

from fastapi import Response
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor

ERRORS = {'#N/A', '#N/D', '#REF!', '#DIV/0!', '#VALUE!', '#VALOR!', '#NAME?', '#NUM!', '#NULL!'}


def overview(headers, rows, detailed=False):
    from .analysis import number
    names = [normalize('NFKD', h).encode('ascii', 'ignore').decode().lower().strip() for h in headers]
    priority = ['cluster', 'cat', 'categoria', 'produtores', 'fornecedor', 'loja', 'regiao']
    products = ['cod produto', 'codigo produto', 'produto', 'sku']
    cards = [['Registros', len(rows)]]
    candidates, quality, sizes = [], [], {}
    missing = errors = 0
    for i, name in enumerate(names):
        counts = Counter(row[i] for row in rows)
        empty = counts.pop('', 0)
        invalid = sum(counts.pop(key, 0) for key in ERRORS)
        missing += empty
        errors += invalid
        if invalid:
            quality.append([headers[i] + ' · erros', invalid])
        if empty and counts:
            quality.append([headers[i] + ' · vazios', empty])
        if not counts:
            continue
        sizes[name] = len(counts)
        if name in priority:
            rank = priority.index(name)
        else:
            if len(counts) < 2 or len(counts) == len(rows):
                continue
            try:
                number(next(iter(counts)))
                continue
            except ValueError:
                rank = len(priority)
        top = [[k[:100], v] for k, v in counts.most_common(6)]
        candidates.append((rank, len(counts), i, top))
    for key in products:
        if key in sizes:
            cards.append(['Produtos distintos', sizes[key]])
            break
    if 'cluster' in sizes:
        cards.append(['Clusters', sizes['cluster']])
    if len(cards) < 3:
        cards.append(['Células vazias', missing])
    if len(cards) < 3:
        cards.append(['Linhas repetidas', len(rows)-len(set(map(tuple, rows)))])
    cards.append(['Erros de planilha', errors])
    panels = []
    for _, size, i, top in sorted(candidates)[:3]:
        panels.append(dict(title='Registros por ' + headers[i], items=top, size=size, index=i))
    quality.sort(key=lambda x: ('erros' not in x[0], -x[1]))
    panels.append(dict(title='Qualidade · erros e lacunas parciais', items=quality[:6], size=len(quality)))
    result = dict(cards=cards, panels=panels)
    if detailed:
        result['details'] = []
        for panel in panels:
            if panel['size'] <= 6:
                continue
            items = quality
            if 'index' in panel:
                values = (row[panel['index']] for row in rows)
                items = Counter(v for v in values if v and v not in ERRORS).most_common()
            result['details'].append((panel['title'], items))
    return result


def overview_pdf(data, scope, term, period, colors=None):
    from .dashboard import PDF_BACKGROUND, palette_for, detail_pages
    colors = palette_for(colors)
    buf = BytesIO()
    c = Canvas(buf, pagesize=(960, 640))
    c.setTitle('FileFlow | Visão geral')
    ink, muted, navy = '#122D42', '#48647A', '#062B40'

    def box(x, y, w, h, color='#FFFFFF', radius=9):
        c.setFillColor(HexColor(color))
        c.roundRect(x, y, w, h, radius, fill=1, stroke=0)

    def label(x, y, text, width, size=11, color=ink, bold=True, right=False):
        text = ' '.join(str(text).split())[:180]
        font = 'Helvetica-Bold' if bold else 'Helvetica'
        if c.stringWidth(text, font, size) > width:
            while text and c.stringWidth(text+'...', font, size) > width:
                text = text[:-1]
            text += '...'
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        (c.drawRightString if right else c.drawString)(x, y, text)

    box(0, 0, 960, 640, PDF_BACKGROUND, 0)
    box(0, 578, 960, 62, navy, 0)
    box(22, 599, 5, 21, colors[1], 2)
    label(36, 601, 'FileFlow   /   Visão geral', 400, 20, '#FFFFFF')
    label(938, 608, period or 'Todo o período', 460, 11, '#FFFFFF', right=True)
    label(938, 591, scope+'  /  '+(term or 'Todos os valores'), 460, 10, '#CDE2F2', False, True)
    for i, (title, value) in enumerate(data['cards']):
        x = 20 + i*233
        box(x, 490, 221, 74)
        box(x+14, 507, 5, 40, colors[i], 2)
        label(x+30, 540, title, 182, 11, muted)
        label(x+30, 505, f'{value:,}'.replace(',', '.'), 182, 25)

    panels = data['panels']
    positions = {
        1: [(20, 150, 920, 300)],
        2: [(20, 150, 454, 300), (486, 150, 454, 300)],
        3: [(20, 260, 454, 216), (486, 260, 454, 216), (20, 32, 920, 216)],
        4: [(20, 260, 454, 216), (486, 260, 454, 216),
            (20, 32, 454, 216), (486, 32, 454, 216)]
    }
    for i, (panel, pos) in enumerate(zip(panels, positions[len(panels)])):
        x, y, w, h = pos
        items = panel['items']
        box(x, y, w, h)
        label(x+16, y+h-25, panel['title'], w-110, 13)
        label(x+w-16, y+h-25, f"{len(items)} de {panel['size']}", 75, 10, muted, right=True)
        middle = y+(h-30)/2
        if not items:
            label(x+16, middle, 'Sem erros ou lacunas parciais', w-32, 12, muted)
        elif 'index' not in panel:
            box(x+14, y+h-63, w-28, 24, navy, 3)
            for dx, title in [(24, 'Coluna'), (w-201, 'Ocorrência'), (w-97, 'Células')]:
                label(x+dx, y+h-55, title, 90, 10, '#FFFFFF')
            for j, (key, n) in enumerate(items):
                line = y+h-82-j*21
                name, _, issue = key.rpartition(' · ')
                if j%2 == 0:
                    box(x+14, line-5, w-28, 21, '#EFF4F8', 0)
                label(x+24, line, name, w-240, 10)
                box(x+w-200, line, 7, 7, colors[3 if issue == 'erros' else 2], 2)
                label(x+w-187, line, issue, 85, 10, muted)
                label(x+w-36, line, n, 64, 11, right=True)
        elif i == 0 and len(items) == panel['size']:
            total = sum(n for _, n in items)
            cx, angle = x+98, 90
            for j, (key, n) in enumerate(items):
                extent = 360*n/total
                c.setFillColor(HexColor(colors[j]))
                c.wedge(cx-71, middle-71, cx+71, middle+71, angle, -extent, fill=1, stroke=0)
                angle -= extent
                line = middle+(len(items)-1)*12-j*24-4
                box(x+192, line, 9, 9, colors[j], 3)
                label(x+208, line, key, w-314, 10)
                label(x+w-73, line, n, 42, 10, right=True)
                label(x+w-15, line, f'{100*n/total:.1f}%'.replace('.', ','), 50, 10, muted, right=True)
            c.setFillColor(HexColor('#FFFFFF'))
            c.circle(cx, middle, 47, fill=1, stroke=0)
            c.setFillColor(HexColor(ink))
            c.setFont('Helvetica-Bold', 21)
            c.drawCentredString(cx, middle, str(total))
            c.setFont('Helvetica', 10)
            c.drawCentredString(cx, middle-15, 'registros')
        else:
            peak = max(n for _, n in items)
            for j, (key, n) in enumerate(items):
                line = middle+(len(items)-1)*12-j*24-4
                label(x+15, line, key, w*.45-26, 10)
                width = w*.55-65
                box(x+w*.45, line-1, width, 10, '#EAF0F6', 3)
                length = max(1, width*n/peak)
                box(x+w*.45, line-1, length, 10, colors[j] if i == 1 else colors[0], min(3,length/2))
                label(x+w-16, line, n, 42, 11, right=True)
    label(20, 12, 'Até 6 itens por quadro. Grupos excluem vazios e erros. Indicadores consideram todas as linhas filtradas.', 920, 9, muted)
    detail_pages(c, data.get('details', []), 960, 640)
    c.save()
    return Response(buf.getvalue(), media_type='application/pdf',
                    headers={'Content-Disposition': 'attachment; filename="fileflow-resumo.pdf"'})
