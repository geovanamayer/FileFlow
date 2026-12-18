import csv
from pathlib import Path
from itertools import chain, islice
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils import get_column_letter
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
MAX_ROWS = 50000
MAX_COLUMNS = 100
ANALYSIS_ROWS = 500_000
ANALYSIS_CELLS = 3_000_000


def read_table(path: Path, separator: str, sheet: int = 0, cached=False, analysis=False):
    limit = ANALYSIS_ROWS if analysis else MAX_ROWS

    def check(height, width):
        if height > limit or width > MAX_COLUMNS:
            if analysis:
                raise ValueError('Análise limitada a 500.000 linhas e 100 colunas.')
            raise ValueError('Limite: 50.000 linhas e 100 colunas.')
        if analysis and height * width > ANALYSIS_CELLS:
            raise ValueError('A análise comporta até 3 milhões de células. Selecione menos colunas.')

    pool = {}
    def compact(row):
        if analysis and len(pool) < 30000:
            return [pool.setdefault(v, v) if len(v) <= 64 else v for v in row]
        return row

    if path.suffix == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.reader(stream, delimiter=separator, strict=True)
            headers = next(reader, [])
            rows = []
            for row in islice(reader, limit + 1):
                if len(row) > len(headers):
                    raise ValueError('Mais campos que cabeçalhos. Confira o separador.')
                check(len(rows)+1, len(headers))
                rows.append(compact(row + [''] * (len(headers) - len(row))))
    else:
        stream = path.open('rb')
        try:
            workbook = load_workbook(stream, read_only=True, data_only=cached)
        except Exception:
            stream.close()
            raise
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
                width = max(width, end)
                check(index, width)
                records.extend([] for _ in range(index - len(records)))
                records.append(compact(['' if v is None else str(v) for v in row[:end]]))
            for record in records:
                record.extend([''] * (width - len(record)))
            headers = records[0] if records else []
            rows = records[1:]
        finally:
            workbook.close()
            stream.close()
    if not headers:
        raise ValueError('Arquivo vazio ou sem cabeçalho.')
    check(len(rows), len(headers))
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
    pdf = options.get('pdf', False)
    headers, rows = read_table(source, separator, sheet, cached=pdf, analysis=options.get('analysis', False))
    start = 0
    if pdf:
        records = [headers, *rows]
        if options.get('header'):
            start = options['header'] - 1
            if not 0 <= start < len(records):
                raise ValueError('Linha de cabeçalho inexistente.')
        else:
            counts = [sum(bool(v.strip()) for v in row) for row in records[:15]]
            if counts[0] * 2 < max(counts):
                start = next(i for i, n in enumerate(counts) if n >= max(counts) * .8)
        headers = [v.strip() or f'Coluna {i}' for i, v in enumerate(records[start], 1)]
        rows = records[start+1:]
        columns = options.get('columns')
        if columns is not None:
            if not columns or min(columns) < 0 or max(columns) >= len(headers):
                raise ValueError('Selecione colunas existentes na aba.')
            headers = [headers[i] for i in columns]
            rows = [[row[i] for i in columns] for row in rows]
    stats = dict(header_row=start+1, input_rows=len(rows), duplicates=0, empty=0, trimmed=0)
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


def literal(ws, value):
    cell = WriteOnlyCell(ws, value=value)
    cell.data_type = 's'
    return cell


def convert(source: Path, target: Path, operation: str, separator: str, sheet: int, options=None):
    headers, rows, stats = prepare(source, separator, sheet, {**(options or {}), 'pdf': operation == 'xlsx_to_pdf'})
    separator = stats['separator']
    if operation in ('csv_to_xlsx', 'clean'):
        workbook = Workbook(write_only=True)
        ws = workbook.create_sheet('Dados')
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{len(rows)+1}'
        for row in chain([headers], rows):
            ws.append([literal(ws, v) if v.startswith(('=', '#')) else v for v in row])
        workbook.save(target)
    elif operation == 'xlsx_to_csv':
        with target.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, delimiter=separator)
            writer.writerows([safe_csv(v) for v in row] for row in chain([headers], rows))
    elif operation == 'xlsx_to_pdf':
        if len(rows) > 1000:
            raise ValueError('PDF: limite de 1.000 linhas.')
        from app.pdf_export import export_table
        export_table(target, headers, rows, stats['header_row'])
    elif operation == 'validate':
        workbook = Workbook(write_only=True)
        ws = workbook.create_sheet('Ocorrências')
        ws.freeze_panes = 'A2'
        for column, width in [('A', 12), ('B', 30), ('C', 45)]:
            ws.column_dimensions[column].width = width
        titles = [literal(ws, v) for v in ('linha', 'coluna', 'problema')]
        for cell in titles:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='243E8D')
        ws.append(titles)
        issues = 0
        alignment = Alignment(vertical='top', wrap_text=True)

        def report(line, column, problem):
            nonlocal issues
            cells = [WriteOnlyCell(ws, value=line), literal(ws, column), literal(ws, problem)]
            for cell in cells:
                cell.alignment = alignment
            ws.append(cells)
            issues += 1

        for index, header in enumerate(headers):
            if not header.strip():
                report(1, str(index + 1), 'Cabeçalho vazio')
        seen = set()
        for number, row in enumerate(rows, 2):
            key = tuple(row)
            if key in seen:
                report(number, '*', 'Linha duplicada')
            seen.add(key)
            for column, value in zip(headers, row):
                if not value.strip():
                    report(number, column, 'Valor vazio')
        ws.auto_filter.ref = f'A1:C{issues+1}'
        summary = workbook.create_sheet('Resumo')
        summary.column_dimensions['A'].width = 28
        summary.column_dimensions['B'].width = 40
        summary.append(['Indicador', 'Resultado'])
        summary.append(['Linhas verificadas', len(rows)])
        summary.append(['Colunas verificadas', len(headers)])
        summary.append(['Ocorrências', issues])
        summary.append(['Status', 'Problemas encontrados' if issues else 'Nenhuma ocorrência encontrada'])
        workbook.save(target)
        workbook.close()
        return {'rows': len(rows), 'columns': len(headers), 'issues': issues}
    return stats
