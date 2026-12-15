import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from app import insights
from app.analysis import analyze


def ask(question):
    query = dict(group=2, metric=3, field=-1, dateIndex=0, term='', op='sum', smart=True, question=question)
    return analyze(Path('examples/lojas.csv'), 'auto', 0, 0, json.dumps(query))


def test_local_analysis(monkeypatch):
    monkeypatch.setattr(insights, 'MODEL', Path('missing-file'))
    assert ask('Resumo executivo')['insight']['text'].startswith('4 registros')
    assert ask('Quem lidera em quantidade por loja?')['points'][0] == ('1037', 23)
    assert '85,1852%' in ask('Quais lojas representam 80% da quantidade?')['insight']['text']
    assert 'IQR' in ask('Anomalias em quantidade')['insight']['text']
    report = ask('Compare quantidade de 01/03/2026 a 31/03/2026 com 01/04/2026 a 30/04/2026')
    assert 'Diferença: -21' in report['insight']['text']
    assert report['total'] == 3
    for question in ['Compare dois meses', 'Maior receita por loja', '']:
        with pytest.raises(HTTPException):
            ask(question)


def test_model_selects_only_allowed_action(monkeypatch):
    monkeypatch.setattr(insights, 'MODEL', Path(__file__))
    monkeypatch.setattr(insights, 'infer', lambda _: 'ranking')
    assert ask('Qual o destaque?')['insight']['source'] == 'IA local'
    monkeypatch.setattr(insights, 'infer', lambda _: 'invalid')
    with pytest.raises(HTTPException):
        ask('Qual o destaque?')
