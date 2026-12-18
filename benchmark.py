"""Run with python benchmark.py. Synthetic data only, no database or HTTP."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from app.analysis import analyze, summarize
from app.analysis_cache import forget, lookup
from app.converter import convert


def measure(label, func, *args, **kwargs):
    start = perf_counter()
    result = func(*args, **kwargs)
    print(f'{label}: {perf_counter() - start:.3f}s', flush=True)
    return result


def run(folder):
    csv = folder / 'lojas.csv'
    excel = folder / 'lojas.xlsx'
    with csv.open('w', encoding='utf8') as out:
        print('Loja;Produto;' + ';'.join(f'Valor{i}' for i in range(10)), file=out)
        for i in range(50000):
            print(i % 20 + 100, f'Item{i % 300}', *range(i, i + 10), sep=';', file=out)
    measure('CSV para XLSX', convert, csv, excel, 'csv_to_xlsx', ';', 0)
    query = json.dumps(dict(group=0, metric=2, field=-1, op='sum', term='', smart=True))
    for source in (csv, excel):
        report = measure(f'Perfil {source.suffix}', analyze, source, ';', 0, 0, session_key='bench')
        headers, rows = lookup('bench', report['analysis_token'])
        assert len(rows) == 50000 and len(headers) == 12
        cached = measure('Painel em memória', summarize, rows, headers, query)
        fresh = measure('Painel com releitura', analyze, source, ';', 0, 0, query)
        assert cached == fresh and cached['total'] == sum(range(50000))
        forget('bench')
    output = folder / 'retorno.csv'
    measure('XLSX para CSV', convert, excel, output, 'xlsx_to_csv', ';', 0)
    assert output.read_text('utf-8-sig') == csv.read_text('utf8')
    csv.write_text('Item;Valor\n' + 'A;\n' * 50000, encoding='utf8')
    result = measure('Validação', convert, csv, excel, 'validate', ';', 0)
    assert result['issues'] == 99999


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        run(Path(directory))
