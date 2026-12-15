"""Relatório autônomo com projeção das colunas necessárias ao gráfico."""
import json
from pathlib import Path

from fastapi import Response

from .dashboard import palette_for


def interactive(headers, rows, query, dimension):
    from .analysis import date_value, describe, number, positive, store_options

    group, metric, field = (query[k] for k in ('group', 'metric', 'field'))
    op = query['op']
    term = query['term'].strip().casefold()
    if term:
        rows = [r for r in rows if any(term in v.casefold() for v in (r if field == -1 else [r[field]]))]
    stores = [s for s in store_options(headers, rows) if not s.get('disabled')]
    store_ids = {(s['index'], s.get('value')): i for i, s in enumerate(stores)}
    store_columns = {s['index'] for s in stores}
    dates = [i for i, h in enumerate(headers)
             if rows and describe(h, [r[i] for r in rows])['type'] == 'Data']
    selected = query.get('store') or {}
    fields = [group]
    for i in query.get('fields', []) if isinstance(query.get('fields'), list) else []:
        if type(i) is int and 0 <= i < len(headers) and i not in fields:
            fields.append(i)
    records = []
    for r in rows:
        matches = []
        for i in store_columns:
            key = (i, r[i])
            if key in store_ids:
                matches.append(store_ids[key])
            elif (i, None) in store_ids and positive(r[i]):
                matches.append(store_ids[i, None])
        days = [date_value(r[i]).isoformat() if r[i] else '' for i in dates]
        value = 1 if op == 'count' else number(r[metric]) if r[metric] else None
        key = r[group]
        if key and dimension['type'] == 'Data':
            key = date_value(key).isoformat()
        records.append([matches, days, key, value, [r[i] for i in fields]])
    title = dict(count='Contagem', sum='Soma', mean='Média', min='Mínimo', max='Máximo')[op]
    if op != 'count':
        title += ' de ' + headers[metric]
    date = query.get('dateIndex')
    data = dict(fields=[headers[i] for i in fields], title=title+' por '+headers[group], op=op, rows=records,
                colors=palette_for(query.get('colors')), kind=dimension['type'],
                stores=[s['label'] for s in stores], dates=[headers[i] for i in dates],
                store=store_ids.get((selected.get('index'), selected.get('value')), -1),
                date=dates.index(date) if date in dates else 0,
                start=query.get('start') or '', end=query.get('end') or '',
                fixed=(headers[field] if field >= 0 else 'Todas as colunas')+' · '+term if term else '')
    template = Path(__file__).with_name('interactive.html').read_text(encoding='utf8')
    encoded = json.dumps(data, ensure_ascii=True).replace('<', r'\u003c')
    return Response(template.replace('/*DATA*/', encoded), media_type='text/html',
                    headers={'Content-Disposition': 'attachment; filename="fileflow-interativo.html"'})
