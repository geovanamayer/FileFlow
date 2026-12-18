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


def test_store_period_and_top(monkeypatch):
    monkeypatch.setattr(insights, 'infer', lambda _: pytest.fail('Regra conhecida'))
    result = ask('Média de quantidade na loja 1037 de 01/03/2026 a 31/03/2026')
    assert result['total'] == 10 and result['used'] == 2
    assert result['insight']['store']['value'] == '1037'
    assert result['insight']['start'] == '2026-03-01'
    assert ask('Top 1 lojas por quantidade')['points'] == [('1037', 23)]
    assert ask('Quantos registros na loja 1050?')['total'] == 1
    for q in ['Soma de quantidade na loja 9999', 'Média de custo', 'Soma de quantidade em março']:
        with pytest.raises(HTTPException):
            ask(q)


def test_large_panel():
    from uuid import uuid4
    tmp_path = Path('runtime') / uuid4().hex
    tmp_path.mkdir()
    path = tmp_path / 'big.csv'
    path.write_text('Loja;Quantidade\n' + '0001;10\n0002;2\n' * 50000)
    query = dict(group=0, metric=1, field=-1, term='', op='sum')
    report = analyze(path, ';', 0, 0, json.dumps(query))
    path.unlink()
    tmp_path.rmdir()
    assert report['points'] == [('0001', 500000), ('0002', 100000)]
    assert report['total'] == 600000


def test_explain_sheet_with_real_headers(monkeypatch):
    monkeypatch.setattr(insights, 'infer', lambda _: pytest.fail('Regra conhecida'))
    for prompt in ['sobre oque é essa planilha', 'Sobre o que é essa planilha?', 'Me explica essa base']:
        info = ask(prompt)['insight']
        assert info['kind'] == 'explicar'
        assert 'produtos' in info['text'] and 'Rosa' in info['text']
        assert '1037' in info['text'] and 'Maior resultado' not in info['text']
    assert 'Quantidade' in ask('Quais são as colunas?')['insight']['text']
    assert '3 valores diferentes' in ask('Explique a coluna Produto')['insight']['text']
    assert 'segurança' in insights.explain_sheet(['X'], [['42']], 'sobre o que é?')
    text = insights.explain_sheet(['TP','DESCRICAO','CLUSTER','PRODUTORES'],
                                  [['PDV','Rosa','CASH','A'],['PDV','#N/A','CASH','B']], 'explique')
    assert 'CASH' in text and 'Rosa' in text and '#N/A' not in text
