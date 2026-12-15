"""Perfil estatístico dos dados originais sem alterar o arquivo."""
import math
import re
import statistics
from collections import Counter
from datetime import datetime

from fastapi import HTTPException
from .converter import prepare


def number(text):
    value = text.removeprefix('R$').strip()
    if re.fullmatch(r'[+-]?[0-9]{1,3}(?:[.][0-9]{3})+,[0-9]+', value):
        value = value.replace('.', '')
    if not re.fullmatch(r'[+-]?[0-9]+(?:[.,][0-9]+)?', value):
        raise ValueError
    result = float(value.replace(',', '.'))
    if not math.isfinite(result) or abs(result) > 1e100:
        raise ValueError
    return result


def date_value(value):
    if '/' in value:
        return datetime.strptime(value, '%d/%m/%Y').date()
    if not re.match(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        raise ValueError
    return datetime.fromisoformat(value).date()


def describe(name, column):
    counts = Counter(v for v in column if v)
    size = sum(counts.values())
    result = dict(name=name, missing=len(column)-size, unique=len(counts),
                  fill=round(100*size/len(column), 2), type='Vazia', top=[])
    if not size:
        return result
    result['top'] = [[v[:100], n] for v, n in counts.most_common(5)]
    result['type'] = 'Texto'
    if (re.search(r'(?:^|[ _-])(id|cpf|cnpj|cep|sku|c[oó]digo|cod|pedido)(?:$|[ _-])', name.casefold())
            or any(re.fullmatch(r'0[0-9]+|[0-9]{16,}', v) for v in counts)):
        result['type'] = 'Identificador'
        return result
    try:
        parsed = {v: number(v) for v in counts}
    except ValueError:
        try:
            days = [date_value(v) for v in counts]
        except (ValueError, OverflowError):
            return result
        result.update(type='Data', first=min(days).isoformat(), last=max(days).isoformat())
        return result
    values = sorted(parsed[v] for v in column if v)
    result['type'] = 'Inteiro' if all(x.is_integer() for x in values) else 'Decimal'
    stats = dict(min=values[0], max=values[-1], mean=statistics.fmean(values),
                 median=statistics.median(values), std=statistics.pstdev(values), outliers=None)
    if size >= 4:
        q1, _, q3 = statistics.quantiles(values, n=4, method='inclusive')
        margin = 1.5*(q3-q1)
        stats['outliers'] = sum(x < q1-margin or x > q3+margin for x in values)
    result['stats'] = stats
    return result


def analyze(path, separator, sheet, header):
    try:
        headers, rows, metrics = prepare(path, separator, sheet, {'pdf': True, 'header': header, 'trim': True})
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'Confira o formato, a codificação e o separador.') from exc
    if not rows:
        raise HTTPException(422, 'Não há dados abaixo do cabeçalho.')
    duplicates = len(rows) - len(set(map(tuple, rows)))
    columns = [describe(name, col) for name, col in zip(headers, zip(*rows))]
    missing = sum(c['missing'] for c in columns)
    return dict(rows=len(rows), columns=columns, duplicates=duplicates, missing=missing,
                header=metrics['header_row'], fill=round(100*(1-missing/(len(rows)*len(headers))), 2))
