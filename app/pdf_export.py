from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import SimpleDocTemplate, LongTable, TableStyle, Paragraph, PageBreak


def export_table(target, headers, rows, header_row):
    page = landscape(A3 if len(headers) > 10 else A4)
    doc = SimpleDocTemplate(str(target), pagesize=page, title='FileFlow | Dados da planilha',
                            leftMargin=24, rightMargin=24, topMargin=44, bottomMargin=34)
    def footer(canvas, doc):
        canvas.setFillColor(colors.HexColor('#163455'))
        canvas.setFont('Helvetica-Bold', 12)
        canvas.drawString(30, page[1]-30, 'FileFlow    /    Dados da planilha')
        canvas.setFont('Helvetica', 9)
        canvas.drawRightString(page[0]-30, page[1]-30, f'{len(rows)} registros    |    {len(headers)} colunas')
        canvas.drawString(30, 18, 'Valores salvos no Excel. Fórmulas sem resultado salvo ficam em branco. Erros do Excel são preservados.')
        canvas.drawRightString(page[0]-30, 18, f'Página {doc.page}')

    body = ParagraphStyle('body', fontName='Helvetica', fontSize=9, leading=11)
    head = ParagraphStyle('head', parent=body, fontName='Helvetica-Bold', textColor=colors.white)
    widths = []
    for i, name in enumerate(headers):
        lengths = sorted(stringWidth(row[i][:100], 'Helvetica', 9) for row in rows)
        typical = lengths[int(.97*len(lengths))] if lengths else 0
        widths.append(min(245, max(48, typical+12, stringWidth(name,'Helvetica-Bold',9)+12)))
    anchor = next((i for i,h in enumerate(headers) if h.lower() in
                   ('descricao','descrição','produto','nome','pedido','id')), 0)
    space = doc.width - 54
    groups = [[]]
    for i, width in enumerate(widths):
        group = groups[-1]
        if sum(widths[j] for j in group) + width > space:
            groups.append([anchor] if anchor < i else [])
        groups[-1].append(i)
    story = []
    for k, group in enumerate(groups, 1):
        if story:
            story.append(PageBreak())
        scale = min(1.5, space / sum(widths[i] for i in group))
        data = [[f'Bloco {k} de {len(groups)}   |   Cabeçalho na linha {header_row}'] + ['']*len(group),
                [Paragraph('Linha', head)] + [Paragraph(escape(headers[i]),head) for i in group]]
        for line, row in enumerate(rows, header_row+1):
            data.append([str(line)] + [Paragraph(escape(row[i]),body) if len(row[i]) > 10 or
                         stringWidth(row[i],'Helvetica',9) > widths[i]*scale-9 else row[i] for i in group])
        table = LongTable(data, colWidths=[40]+[widths[i]*scale for i in group],
                          repeatRows=2, splitInRow=1, hAlign='LEFT')
        table.setStyle(TableStyle([
            ('SPAN',(0,0),(-1,0)), ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dbeaf7')),
            ('BACKGROUND',(0,1),(-1,1),colors.HexColor('#19436a')),
            ('ROWBACKGROUNDS',(0,2),(-1,-1),[colors.white,colors.HexColor('#eff5fa')]),
            ('INNERGRID',(0,1),(-1,-1),.25,colors.HexColor('#cbd9e4')),
            ('FONTSIZE',(0,0),(-1,-1),9), ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
            ('LEFTPADDING',(0,0),(-1,-1),4), ('RIGHTPADDING',(0,0),(-1,-1),4)]))
        story.append(table)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
