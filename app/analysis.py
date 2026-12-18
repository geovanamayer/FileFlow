"""Perfil estatístico dos dados originais sem alterar o arquivo."""
import json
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


def store_options(headers, rows):
    options = []
    codes = [i for i, h in enumerate(headers) if re.fullmatch(r'[0-9]{1,8}', h)]
    for i, name in enumerate(headers):
        if re.search(r'(?:^|[ _.-])(loja|filial|unidade)(?:$|[ _.-])', name.casefold()):
            for value in sorted({r[i] for r in rows if r[i]}, key=str.casefold):
                options.append(dict(index=i, value=value, label=f'{name} · {value}'))
        elif len(codes) >= 2 and i in codes:
            active = any(positive(row[i]) for row in rows)
            options.append(dict(index=i, label=f'Coluna {name}', disabled=not active))
    return options


def positive(value):
    try:
        return number(value) > 0
    except ValueError:
        return False


def summarize(rows, headers, options):
    try:
        query = json.loads(options)
        group, metric, field = (query[k] for k in ('group', 'metric', 'field'))
        op, term = query['op'], query['term'].strip().casefold()
        if (any(type(i) is not int or not 0 <= i < len(headers) for i in (group, metric))
                or type(field) is not int or not -1 <= field < len(headers)
                or op not in ('count', 'sum', 'mean', 'min', 'max')):
            raise ValueError
    except (KeyError, AttributeError, TypeError, ValueError, RecursionError) as exc:
        raise HTTPException(422, 'Confira as opções do painel.') from exc

    if 'question' in query and any(query.get(k) for k in ('interactive','summaryPdf','pdf','choices')):
        raise HTTPException(422, 'Envie a pergunta separadamente da exportação.')
    if query.get('choices'):
        if field == -1:
            return {'choices': []}
        return {'choices': sorted({r[field] for r in rows if r[field]}, key=str.casefold)}
    previous = None
    if 'question' in query:
        from .insights import plan, answer
        query.pop('question_dates', None)
        query.pop('question_store', None)
        intent, source = plan(headers, rows, query)
        group, metric, op = query['group'], query['metric'], query['op']
        if intent == 'comparar':
            dates = re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b', query['question'])
            if len(dates) != 4:
                raise HTTPException(422, 'Informe dois períodos com início e fim em DD/MM/AAAA e selecione a data de referência.')
            earlier = dict(query, start=dates[0], end=dates[1], smart=False)
            earlier.pop('question')
            previous = summarize(rows, headers, json.dumps(earlier))
            query.update(start=dates[2], end=dates[3])
    dimension = describe(headers[group], [r[group] for r in rows])
    if op != 'count' and 'stats' not in describe(headers[metric], [r[metric] for r in rows]):
        raise HTTPException(422, 'Selecione uma medida numérica.')
    start, end = query.get('start'), query.get('end')
    date_index = query.get('dateIndex')
    period = ''
    if start or end:
        if type(date_index) is not int or not 0 <= date_index < len(headers):
            raise HTTPException(422, 'Escolha uma coluna de data.')
        try:
            lower = date_value(start) if start else datetime.min.date()
            upper = date_value(end) if end else datetime.max.date()
            if lower > upper:
                raise ValueError
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise HTTPException(422, 'Confira as datas inicial e final.') from exc
        period = f"{headers[date_index]} de {start or 'início'} até {end or 'fim'}"
    store = query.get('store')
    store_label = ''
    if store is not None:
        if not isinstance(store, dict) or type(store.get('index')) is not int or not 0 <= store['index'] < len(headers):
            raise HTTPException(422, 'Escolha uma loja válida.')
        idx = store['index']
        exact = store.get('value')
        store_label = headers[idx] + (' · ' + str(exact) if exact is not None else ' > 0')
    if query.get('interactive'):
        from .interactive import interactive
        return interactive(headers, rows, query, dimension)
    # Bound integer sums so they remain exact with both engines.
    fast = len(rows) >= 50000 and dimension['type'] != 'Data' and op in ('count', 'sum')
    buckets = {}
    keys, values = [], []
    selected = []
    for row in rows:
        if store is not None and (row[idx] != exact if exact is not None else not positive(row[idx])):
            continue
        if term and not any(term in v.casefold() for v in (row if field == -1 else [row[field]])):
            continue
        if period:
            if not row[date_index]:
                continue
            try:
                if not lower <= date_value(row[date_index]) <= upper:
                    continue
            except (ValueError, OverflowError) as exc:
                raise HTTPException(422, 'A coluna contém datas inválidas.') from exc
        selected.append(row)
        if op != 'count' and not row[metric]:
            continue
        key = row[group]
        if key and dimension['type'] == 'Data':
            key = date_value(key).isoformat()
        value = 1 if op == 'count' else number(row[metric])
        if fast and op == 'sum' and (not value.is_integer() or abs(value) > 10**9):
            fast = False
        keys.append(key)
        values.append(value)
    aggregate = dict(count=len, sum=math.fsum, mean=statistics.fmean, min=min, max=max)[op]
    if fast and keys:
        import polars as pl
        frame = pl.DataFrame({'group': keys, 'value': values})
        points = frame.group_by('group', maintain_order=True).agg(pl.col('value').sum()).rows()
    else:
        for key, value in zip(keys, values):
            buckets.setdefault(key, []).append(value)
        points = [(key, aggregate(bucket)) for key, bucket in buckets.items()]
    if dimension['type'] == 'Data':
        points.sort(key=lambda pair: pair[0] or '9999-99')
    elif 'stats' in dimension:
        points.sort(key=lambda pair: number(pair[0]) if pair[0] else math.inf)
    else:
        points.sort(key=lambda pair: -pair[1])
    period = '  |  '.join(filter(None, [store_label, period]))
    report = dict(period=period, matched=len(selected), used=len(values), groups=len(points),
                total=aggregate(values) if values else None, points=points[:12])
    if 'question' in query:
        answer(intent, source, query, headers, report, points, selected, values, previous)
        if query.get('question_store'):
            report['insight']['store'] = query['store']
        if (previous is not None or query.get('question_dates')):
            report['insight']['start'] = lower.isoformat()
            report['insight']['end'] = upper.isoformat()
    if query.get('smart') and selected:
        from .overview import overview, overview_pdf
        report['overview'] = overview(headers, selected, query.get('summaryPdf') and query.get('details'))
        if query.get('summaryPdf'):
            scope = 'Todas as colunas' if field == -1 else headers[field]
            return overview_pdf(report['overview'], scope, query['term'].strip(), period, query.get('colors'))
    if query.get('smart') or query.get('pdf'):
        from .dashboard import charts, pdf
        report['charts'] = charts(report, dimension, op, query.get('kind', 'auto'))
        if query.get('pdf'):
            calc = dict(count='Contagem', sum='Soma', mean='Média', min='Mínimo', max='Máximo')[op]
            measure = calc if op == 'count' else calc + ' de ' + headers[metric]
            scope = 'Todas as colunas' if field == -1 else headers[field]
            if query.get('details') and len(points) > 12:
                report['details'] = [(measure+' por '+headers[group], points)]
            return pdf(report, measure, headers[group], scope, query['term'].strip(), query.get('colors'))
    return report


def analyze(path, separator, sheet, header, dashboard='', summary_path=None, session_key=None):
    try:
        headers, rows, metrics = prepare(path, separator, sheet, {'pdf': True, 'header': header, 'trim': True, 'analysis': True})
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, 'Confira o formato, a codificação e o separador.') from exc
    if not rows:
        raise HTTPException(422, 'Não há dados abaixo do cabeçalho.')
    if dashboard:
        return summarize(rows, headers, dashboard)
    if summary_path is not None:
        from .overview import overview, overview_pdf
        summary_path.write_bytes(overview_pdf(overview(headers, rows, True), 'Todas as colunas', '', '').body)
    duplicates = len(rows) - len(set(map(tuple, rows)))
    columns = [describe(name, [r[i] for r in rows]) for i, name in enumerate(headers)]
    missing = sum(c['missing'] for c in columns)
    report = dict(stores=store_options(headers, rows), rows=len(rows), columns=columns, duplicates=duplicates, missing=missing,
                header=metrics['header_row'], fill=round(100*(1-missing/(len(rows)*len(headers))), 2))
    if session_key:
        from .analysis_cache import remember
        report['analysis_token'] = remember(session_key, headers, rows)
    return report
