'''Compare equivalent CSV grouping and integer sums. Run with python benchmark_large.py.'''
import csv
from collections import defaultdict
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import duckdb
import polars as pl


def basic(path):
    result = defaultdict(int)
    with path.open() as stream:
        reader = csv.reader(stream, delimiter=';')
        next(reader)
        for store, product, value in reader:
            result[store] += int(value)
    return dict(result)


def polar(path):
    return dict(pl.read_csv(path, separator=';', infer_schema=False)
                .group_by('Loja').agg(pl.col('Valor').cast(pl.Int64).sum()).rows())


def sql(path):
    return dict(duckdb.execute(
        "SELECT Loja, sum(cast(Valor as bigint)) FROM read_csv(?, delim=';', all_varchar=true) GROUP BY Loja",
        [str(path)]).fetchall())


if __name__ == '__main__':
    for size in (100000, 500000):
        path = Path(f'benchmark-{uuid4().hex}.csv')
        try:
            with path.open('w') as stream:
                print('Loja;Produto;Valor', file=stream)
                for i in range(size):
                    print(f'{i%50:04};Item{i%300};{i%101}', file=stream)
            for fn in (basic, polar, sql):
                start = perf_counter()
                result = fn(path)
                print(size, fn.__name__, round(perf_counter()-start, 4), flush=True)
                if fn is basic:
                    expected = result
                assert result == expected and len(result) == 50
        finally:
            path.unlink(missing_ok=True)
