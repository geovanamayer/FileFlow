import csv
from io import BytesIO
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from itertools import islice
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph

MAX_ROWS = 50000
MAX_COLUMNS = 100


def read_table(path: Path, separator: str, sheet: int = 0):
    if path.suffix == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.reader(stream, delimiter=separator, strict=True)
            headers = next(reader, [])
            rows = []
            for row in islice(reader, MAX_ROWS + 1):
                if len(row) > len(headers):
                    raise ValueError('Mais campos que cabeçalhos. Confira o separador.')
                rows.append(row + [''] * (len(headers) - len(row)))
    else:
        with zipfile.ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 100 * 1024 * 1024:
                raise ValueError('Planilha descompactada excede 100 MB.')
        workbook = load_workbook(BytesIO(path.read_bytes()), read_only=True, data_only=False)
        try:
            if sheet >= len(workbook.worksheets):
                raise ValueError('A aba selecionada não existe. A primeira aba é 0.')
            ws = workbook.worksheets[sheet]
            ws.reset_dimensions()
            records = []
            width = 0
            for index, row in enumerate(ws.iter_rows(values_only=True)):
                # Ignore trailing formatted cells but preserve interior gaps.
                end = next((i for i in range(len(row), 0, -1)
                            if row[i - 1] is not None and row[i - 1] != ''), 0)
                if not end:
                    continue
                if index > MAX_ROWS or end > MAX_COLUMNS:
                    raise ValueError('Limite: 50.000 linhas e 100 colunas.')
                width = max(width, end)
                records.extend([] for _ in range(index - len(records)))
                records.append(['' if v is None else str(v) for v in row[:end]])
            for record in records:
                record.extend([''] * (width - len(record)))
            headers = records[0] if records else []
            rows = records[1:]
        finally:
            workbook.close()
    if not headers:
        raise ValueError('Arquivo vazio ou sem cabeçalho.')
    if len(rows) > MAX_ROWS or len(headers) > MAX_COLUMNS:
        raise ValueError('Limite: 50.000 linhas e 100 colunas.')
    return headers, rows


def safe_csv(value):
    value = str(value)
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value


SEPARATORS = (';', ',', '|', '\t')


def detect(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        sample = stream.read(65536)
    candidates = []
    for sep in SEPARATORS:
        try:
            reader = csv.reader(sample.splitlines(True), delimiter=sep, strict=True)
            width = len(next(reader, []))
            if width > 1:
                sizes = [len(r) for r in islice(reader, 50) if r]
                candidates.append((sizes.count(width), sep))
        except csv.Error:
            continue
    if not candidates:
        return ';'
    winners = [sep for score, sep in candidates if score == max(candidates)[0]]
    if len(winners) > 1:
        raise ValueError('Separador ambíguo. Escolha manualmente.')
    return winners[0]


def prepare(source, separator, sheet, options):
    if separator == 'auto':
        separator = detect(source) if source.suffix == '.csv' else ';'
    headers, rows = read_table(source, separator, sheet)
    stats = dict(input_rows=len(rows), duplicates=0, empty=0, trimmed=0)
    seen, result = set(), []
    for row in rows:
        if options.get('trim'):
            clean = [v.strip() for v in row]
            stats['trimmed'] += sum(a != b for a, b in zip(row, clean))
            row = clean
        if options.get('drop_empty') and not any(v.strip() for v in row):
            stats['empty'] += 1
            continue
        if options.get('deduplicate'):
            key = tuple(row)
            if key in seen:
                stats['duplicates'] += 1
                continue
            seen.add(key)
        result.append(row)
    stats.update(rows=len(result), columns=len(headers), separator=separator)
    return headers, result, stats


def convert(source: Path, target: Path, operation: str, separator: str, sheet: int, options=None):
    headers, rows, stats = prepare(source, separator, sheet, options or {})
    separator = stats['separator']
    if operation in ('csv_to_xlsx', 'clean'):
        workbook = Workbook()
        ws = workbook.active
        ws.title = 'Dados'
        for i, row in enumerate([headers, *rows], 1):
            for j, value in enumerate(row, 1):
                ws.cell(i, j, value).data_type = 's'
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = ws.dimensions
        workbook.save(target)
    elif operation == 'xlsx_to_csv':
        with target.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, delimiter=separator)
            writer.writerows([[safe_csv(v) for v in row] for row in [headers, *rows]])
    elif operation == 'xlsx_to_pdf':
        if len(headers) > 12 or len(rows) > 1000:
            raise ValueError('PDF: limite de 12 colunas e 1.000 linhas para manter a legibilidade.')
        style = getSampleStyleSheet()['BodyText']
        style.fontSize, style.leading = 8, 10
        cells = [[Paragraph(escape(str(v)), style) for v in row] for row in [headers, *rows]]
        document = SimpleDocTemplate(str(target), pagesize=landscape(A4),
                                     leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
        table = Table(cells, repeatRows=1, colWidths=[document.width / len(headers)] * len(headers))
        table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dce8ff')),
                                  ('GRID', (0, 0), (-1, -1), .3, colors.HexColor('#cbd5e1')),
                                  ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        document.build([table])
    elif operation == 'validate':
        issues = []
        for index, header in enumerate(headers):
            if not header.strip():
                issues.append((1, str(index + 1), 'Cabeçalho vazio'))
        seen = set()
        for number, row in enumerate(rows, 2):
            key = tuple(row)
            if key in seen:
                issues.append((number, '*', 'Linha duplicada'))
            seen.add(key)
            for column, value in zip(headers, row):
                if not str(value).strip():
                    issues.append((number, column, 'Valor vazio'))
        workbook = Workbook()
        ws = workbook.active
        ws.title = 'Ocorrências'
        ws.append(['linha', 'coluna', 'problema'])
        for number, column, problem in issues:
            ws.append([number, column, problem])
            # Treat uploaded column names as text, never executable formulas.
            ws.cell(ws.max_row, 2).data_type = 's'
        for cell in ws[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='243E8D')
        for column, width in [('A', 12), ('B', 30), ('C', 45)]:
            ws.column_dimensions[column].width = width
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical='top', wrap_text=True)
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = ws.dimensions
        summary = workbook.create_sheet('Resumo')
        summary.append(['Indicador', 'Resultado'])
        summary.append(['Linhas verificadas', len(rows)])
        summary.append(['Colunas verificadas', len(headers)])
        summary.append(['Ocorrências', len(issues)])
        summary.append(['Status', 'Problemas encontrados' if issues else 'Nenhuma ocorrência encontrada'])
        summary.column_dimensions['A'].width = 28
        summary.column_dimensions['B'].width = 40
        workbook.save(target)
        workbook.close()
        return {'rows': len(rows), 'columns': len(headers), 'issues': len(issues)}
    return stats
