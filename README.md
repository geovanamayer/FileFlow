# FileFlow

Plataforma de conversão e validação de arquivos, com Python e FastAPI. Primeira versão de um projeto de portfólio focado em backend, automação e dados.

## Funcionalidades implementadas

- Site responsivo em português com upload e acompanhamento de execuções.
- CSV → Excel, Excel → CSV e Excel → PDF tabular.
- Seleção de separador CSV e aba Excel (índice iniciado em zero).
- Relatório Excel (.xlsx) de células vazias e linhas duplicadas, com abas Ocorrências e Resumo.
- Histórico persistido, consulta de status e download via API.
- Modo local com SQLite e executor em segundo plano; configuração Docker com PostgreSQL, Redis e Celery.

## Executar localmente

Requer Python 3.12. No Windows, execute na pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

No Linux/macOS, substitua `.venv\Scripts\python` por `.venv/bin/python`.

Acesse http://127.0.0.1:8000 e a documentação em http://127.0.0.1:8000/docs.
Use `examples/vendas.csv` com separador ponto e vírgula para experimentar. A validação deve encontrar uma linha duplicada e um campo vazio.

## Executar com Docker

```sh
docker compose up --build
```

Essa configuração usa API, worker Celery, PostgreSQL e Redis, com volumes para dados e arquivos. As credenciais do Compose são apenas para demonstração local; não publique essa configuração na internet. Docker deve estar instalado e em execução.

## API

| Método | Rota | Finalidade |
|---|---|---|
| POST | `/api/jobs` | Enviar arquivo multipart com `file`, `operation`, `separator` e `sheet` |
| GET | `/api/jobs` | Consultar as últimas 20 execuções |
| GET | `/api/jobs/{id}` | Consultar status e métricas |
| GET | `/api/jobs/{id}/download` | Baixar resultado concluído |
| GET | `/health` | Verificar o processo da API |

Operações: `csv_to_xlsx`, `xlsx_to_csv`, `xlsx_to_pdf`, `validate`.

## Arquitetura

Upload → armazenamento local → registro de execução → executor/worker → conversor → resultado e métricas.

`app/converter.py` contém as regras de conversão; `app/main.py` contém a API e a persistência; `app/worker.py` integra a fila; `app/static/` contém o site.

## Testes

```sh
python -m pytest -q
```

## Limitações desta versão

- Demonstração de usuário único, sem autenticação. Execute apenas em localhost.
- Upload de até 10 MB; 50.000 linhas e 100 colunas. PDF limitado a 1.000 linhas e 12 colunas.
- CSV deve usar UTF-8. Valores são tratados como texto para preservar identificadores.
- Excel → PDF gera uma tabela: não preserva gráficos, estilos ou layout de impressão. Fórmulas são exportadas como texto e não são calculadas.
- CSV exportado neutraliza prefixos de fórmula com apóstrofo, alterando intencionalmente esses valores para uso seguro em planilhas.
- Validação genérica de vazios e duplicatas; não valida ainda regras específicas de vendas.
- Arquivos permanecem em `runtime/` (ou volume Docker) até limpeza manual. Não envie dados sensíveis para esta demonstração.
- O modo local não recupera tarefas interrompidas: elas são marcadas como falhas no reinício. Use uma única instância da API nesse modo.
- Docker/Celery requerem validação de integração no ambiente de destino. Não há promessa de processamento exatamente uma vez.
- Tabelas de histórico são criadas na inicialização. Migrações Alembic e importação de dados de negócio ainda não foram implementadas.

## Próximas entregas

- Importação de vendas no PostgreSQL, com regras de negócio e deduplicação.
- Migrações, autenticação, retenção automática e limites por usuário.
- Idempotência e recuperação de execuções interrompidas.
- Word → PDF e avaliação de PDF → Word/OCR.
- Sugestão de mapeamento de colunas por IA, sujeita a confirmação.

## Prévia e limpeza (0.2)

Escolha Limpar dados e baixar Excel. Marque as regras desejadas e clique em Pré-visualizar dados.
A prévia envia o arquivo ao servidor local, descarta a cópia após a leitura e mostra até 10 linhas.
O processamento usa o arquivo inteiro. Primeiro corta espaços nas extremidades dos valores,
depois remove linhas totalmente vazias e por último elimina repetições exatas, mantendo a primeira.
Cada regra é opcional. A saída é uma nova planilha de texto da aba selecionada.

POST /api/preview aceita os mesmos campos de /api/jobs. Use operation=clean com os booleanos
trim, drop_empty e deduplicate. Para CSV, separator=auto considera ponto e vírgula, vírgula,
barra vertical e tabulação. Se houver ambiguidade, selecione manualmente.
