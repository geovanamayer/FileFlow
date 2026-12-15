"""Resumo automático das linhas que passaram pelos filtros do painel."""
from collections import Counter
from io import BytesIO
from unicodedata import normalize

from fastapi import Response
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor

ERRORS = {'#N/A', '#N/D', '#REF!', '#DIV/0!', '#VALUE!', '#VALOR!', '#NAME?', '#NUM!', '#NULL!'}


def overview(headers, rows):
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
    return dict(cards=cards, panels=panels)


def overview_pdf(data, scope, term, period):
    buf = BytesIO()
    c = Canvas(buf, pagesize=(842, 595))
    c.setTitle('FileFlow | Visão geral')
    ink = '#182D51'
    blue = '#345FDC'

    def label(x, y, text, width, size=10, color=ink):
        text = ' '.join(str(text).split())[:150]
        font = 'Helvetica-Bold'
        if c.stringWidth(text, font, size) > width:
            while text and c.stringWidth(text+'...', font, size) > width:
                text = text[:-1]
            text += '...'
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        c.drawString(x, y, text)

    label(30, 555, 'FileFlow   /   Visão geral', 770, 21, blue)
    label(30, 532, scope + ' · ' + (term or 'Todos os valores') + '   |   ' + (period or 'Todo o período'), 780)
    for i, (title, value) in enumerate(data['cards']):
        x = 30 + i*197
        c.setFillColor(HexColor('#EAF1FF'))
        c.roundRect(x, 452, 186, 60, 8, fill=1, stroke=0)
        label(x+12, 491, title, 165)
        label(x+12, 464, value, 165, 19, blue)
    for i, panel in enumerate(data['panels']):
        x, y = 30 + i%2*396, 418 - i//2*193
        items = panel['items']
        label(x, y, panel['title'], 315, 12)
        label(x+320, y, f"{len(items)}/{panel['size']}", 65, 9, blue)
        if not items:
            label(x, y-32, 'Sem ocorrências', 360)
        for j, (key, value) in enumerate(items):
            line = y-27-j*23
            label(x, line, key, 165, 9)
            c.setFillColor(HexColor('#B64A32' if 'index' not in panel else blue))
            c.roundRect(x+172, line-1, 145*value/max(v for _, v in items), 10, 2, fill=1, stroke=0)
            label(x+326, line, value, 55)
    label(30, 24, 'Até 6 itens por quadro. Contagens por grupo excluem vazios e erros de planilha. Indicadores incluem todas as linhas filtradas.', 785, 9)
    c.save()
    return Response(buf.getvalue(), media_type='application/pdf',
                    headers={'Content-Disposition': 'attachment; filename="fileflow-resumo.pdf"'})
