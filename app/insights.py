"""Perguntas locais. O modelo só escolhe uma operação permitida."""
import re
import statistics
import threading
from functools import lru_cache
from pathlib import Path
from unicodedata import normalize

from fastapi import HTTPException

MODEL = Path(__file__).resolve().parents[1] / 'runtime' / 'qwen.gguf'
LOCK = threading.Lock()
INTENTS = ('resumo', 'ranking', 'pareto', 'anomalias', 'comparar', 'desconhecido')


@lru_cache(maxsize=1)
def model():
    from llama_cpp import Llama
    return Llama(model_path=str(MODEL), n_ctx=1024, n_threads=4, verbose=False)


def infer(question):
    from llama_cpp import LlamaGrammar
    grammar = LlamaGrammar.from_string('root ::= ' + ' | '.join(f'"{i}"' for i in INTENTS), verbose=False)
    prompt = ('<|im_start|>system\nClassifique a pergunta em português. Responda uma palavra. '
              'resumo = visão geral dos dados; ranking = maiores ou menores valores por grupo; '
              'pareto = concentração de 80%; anomalias = valores atípicos; comparar = dois períodos; '
              'desconhecido = outras perguntas.<|im_end|>\n<|im_start|>user\n'
              'Faça um resumo executivo<|im_end|>\n<|im_start|>assistant\nresumo<|im_end|>\n<|im_start|>user\n'
              'O que está fora do padrão?<|im_end|>\n<|im_start|>assistant\nanomalias<|im_end|>\n<|im_start|>user\n'
              'Quem lidera em vendas?<|im_end|>\n<|im_start|>assistant\nranking<|im_end|>\n<|im_start|>user\n'
              'Quais os 80% do total?<|im_end|>\n<|im_start|>assistant\npareto<|im_end|>\n<|im_start|>user\n'
              'Compare os dois meses<|im_end|>\n<|im_start|>assistant\ncomparar<|im_end|>\n<|im_start|>user\n'
              'Qual a previsão do tempo?<|im_end|>\n<|im_start|>assistant\ndesconhecido<|im_end|>\n<|im_start|>user\n'
              + question + '<|im_end|>\n<|im_start|>assistant\n')
    with LOCK:
        return model()(prompt, max_tokens=10, temperature=0, grammar=grammar)['choices'][0]['text'].strip()


def norm(text):
    return ' '.join(re.findall(r'[a-z0-9]+', normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()))


def plan(headers, rows, query):
    from .analysis import describe
    question = query['question']
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 300:
        raise HTTPException(422, 'Faça uma pergunta de até 300 caracteres.')
    query.pop('top_n', None)
    dates = re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b', question)
    q = norm(re.sub(r'\b\d{1,2}/\d{1,2}/\d{4}\b', '', question))
    names = [norm(h) for h in headers]
    store = re.search(r'\b(loja|filial|unidade)\s+(\d+)\b', q)
    if store:
        if re.search(r'\b(?:loja|filial|unidade)\s+\d+\b|\b(?:e|ou)\s+\d+\b', q[store.end():]):
            raise HTTPException(422, 'Escolha uma loja por vez.')
        indices = [i for i, name in enumerate(names) if name == store[1]]
        if len(indices) != 1 or not any(r[indices[0]] == store[2] for r in rows):
            raise HTTPException(422, 'Não encontrei esse código de loja. Confira as opções nos filtros.')
        query['store'] = dict(index=indices[0], value=store[2])
        query['question_store'] = True
        q = q[:store.start()] + q[store.end():]
    if re.search(r'\b(ontem|hoje|semana|mes|janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b', q) and not dates:
        raise HTTPException(422, 'Use datas completas em DD/MM/AAAA para definir o período.')
    rules = [('comparar', r'compar|variacao|crescimento|periodo anterior'),
             ('pareto', r'pareto|\b80\b'), ('anomalias', r'anomali|atipic|outlier|fora do padrao'),
             ('resumo', r'resum|visao geral|panorama|como esta a base'),
             ('ranking', r'maior|menor|ranking|lider|melhor|mais|menos|top '),
             ('calculo', r'\b(soma|somar|total|media|minimo|maximo|quantos|quantas|contagem|disponibilidade)\b')]
    intent = next((name for name, pattern in rules if re.search(pattern, q)), '')
    source = 'Regras locais'
    if not intent and MODEL.is_file():
        try:
            intent = infer(question)
            source = 'IA local'
        except Exception:
            intent = ''
    if dates and intent != 'comparar':
        if len(dates) > 2:
            raise HTTPException(422, 'Informe uma data ou um intervalo com início e fim.')
        query.update(start=dates[0], end=dates[-1], question_dates=True)
    if intent == 'ranking':
        top = re.search(r'\btop\s*(\d+)\b', q)
        if top:
            query['top_n'] = min(12, max(1, int(top[1])))
    if intent == 'calculo':
        source = 'Regras locais'
    elif intent not in INTENTS[:-1]:
        raise HTTPException(422, 'Posso resumir, ordenar grupos, investigar anomalias, calcular Pareto ou comparar períodos.')
    if intent == 'resumo':
        return intent, source
    if intent == 'comparar':
        q = re.sub(r'\b[0-9]+\b', '', q)
    words = {w.rstrip('s') for w in q.split()}
    def mentions(name):
        return bool(name) and (f' {name} ' in f' {q} ' or
                               (' ' not in name and name.rstrip('s') in words))
    mentioned = [i for i, n in enumerate(names) if mentions(n)]
    measures = [i for i in mentioned if 'stats' in describe(headers[i], [r[i] for r in rows])
                and names[i] not in ('loja','filial','unidade')]
    dims = [i for i in mentioned if i not in measures]
    if len(dims) == 1:
        query['group'] = dims[0]
    if len(measures) > 1 or len(dims) > 1:
        raise HTTPException(422, 'Indique uma medida e um agrupamento por vez.')
    if intent == 'calculo' and not measures and not re.search(r'\b(contagem|registros|linhas)\b', q):
        raise HTTPException(422, 'Qual coluna numérica devo calcular? Use um dos nomes da planilha.')
    if measures:
        query['metric'] = measures[0]
        query['op'] = ('min' if 'minimo' in q else 'max' if 'maximo' in q else
                       'mean' if 'media' in q or ('disponibilidade' in q and 'soma' not in q) else 'sum')
    elif 'contagem' in q or 'registros' in q or 'linhas' in q:
        query['op'] = 'count'
    elif re.search(r'\b(vendas?|indisponibilidade|disponibilidade|receita|faturamento|estoque|quantidade|lucro)\b', q):
        raise HTTPException(422, 'Não identifiquei essa medida numérica. Use o nome exato da coluna.')
    if intent == 'pareto' and query['op'] not in ('sum','count'):
        raise HTTPException(422, 'Selecione Soma ou Contagem para analisar a concentração.')
    return intent, source


def fmt(value):
    return f'{value:,.4f}'.rstrip('0').rstrip('.').translate(str.maketrans(',.', '.,'))


def answer(intent, source, query, headers, report, points, rows, values, previous=None):
    op = query['op']
    measure = dict(count='Contagem', sum='Soma', mean='Média', min='Mínimo', max='Máximo')[op]
    if op != 'count':
        measure += ' de ' + headers[query['metric']]
    title = measure + ' por ' + headers[query['group']]
    info = dict(source=source, title=title, group=query['group'], metric=query['metric'], op=op)
    ordered = sorted(points, key=lambda p: -p[1])
    if intent == 'comparar':
        def display(r):
            return fmt(r['total']) if r['total'] is not None else 'sem dados'
        text = f"{previous['period']}: {display(previous)}. {report['period']}: {display(report)}."
        if previous['total'] is not None and report['total'] is not None:
            delta = report['total']-previous['total']
            text += f' Diferença: {fmt(delta)}.'
            if previous['total'] > 0:
                text += f" Variação: {fmt(100*delta/previous['total'])}%."
    elif not rows:
        text = 'Nenhuma linha corresponde aos filtros.'
    elif intent == 'resumo':
        empty = sum(not value for row in rows for value in row)
        repeats = len(rows)-len(set(map(tuple, rows)))
        text = (f'{len(rows)} registros em {len(headers)} colunas. {empty} células vazias e '
                f'{repeats} linhas repetidas além da primeira.')
        if ordered:
            text += f" Maior resultado: {ordered[0][0] or '(vazio)'} ({fmt(ordered[0][1])})."
    elif not values:
        text = 'A medida está vazia nesta seleção.'
    elif intent == 'calculo':
        text = f"{measure} = {fmt(report['total'])} em {report['used']} registros."
        if len(ordered) > 1:
            text += ' ' + ' · '.join(f"{k or '(vazio)'}: {fmt(v)}" for k,v in ordered[:5])
    elif intent == 'anomalias':
        info['title'] = measure if op == 'count' else headers[query['metric']]
        if op == 'count' or len(values)<4:
            text = 'Selecione uma medida numérica com pelo menos quatro valores preenchidos.'
        else:
            q1, _, q3 = statistics.quantiles(values,n=4,method='inclusive')
            margin = 1.5*(q3-q1)
            unusual = [v for v in values if v<q1-margin or v>q3+margin]
            text = f'{len(unusual)} de {len(values)} valores fora do intervalo de {fmt(q1-margin)} a {fmt(q3+margin)} (regra de 1,5 × IQR).'
            if unusual:
                text += ' Exemplos: '+', '.join(map(fmt, unusual[:5]))+'.'
    elif intent == 'pareto':
        if min(values)<0 or report['total']<=0:
            text = 'Pareto exige valores não negativos e total positivo.'
        else:
            cumulative = 0
            for n, (_, value) in enumerate(ordered, 1):
                cumulative += value
                if cumulative >= report['total']*.8:
                    break
            text = f"{n} de {len(ordered)} grupos representam {fmt(100*cumulative/report['total'])}% do total. "
            text += ', '.join(key or '(vazio)' for key,_ in ordered[:min(n,10)])+('…' if n>10 else '.')
            report['points'] = ordered[:12]
    else:
        if re.search('menor|menos|pior', norm(query['question'])):
            ordered.reverse()
        report['points'] = ordered[:query.get('top_n', 12)]
        text = ' · '.join(f"{k or '(vazio)'}: {fmt(v)}" for k,v in ordered[:query.get('top_n', 5)])
    report['insight'] = dict(info, text=text)
