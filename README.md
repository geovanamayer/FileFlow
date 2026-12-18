# FileFlow

## 0.9 · Assistente de dados local

Abra Análise de dados, importe [lojas.csv](examples/lojas.csv) e use **Perguntar**. A interpretação combina regras e um modelo local com saída limitada às operações suportadas. A aplicação resolve colunas pelo nome e o Python calcula os resultados. O modelo recebe apenas a pergunta. Confira a medida e o agrupamento exibidos na resposta. As perguntas são independentes e os filtros ativos continuam valendo.

- Quem lidera em quantidade por loja?
- Quais lojas representam 80% da quantidade?
- Detectar anomalias em quantidade
- Resumo executivo
- Compare quantidade de 01/03/2026 a 31/03/2026 com 01/04/2026 a 30/04/2026

O ranking mostra até cinco grupos. Pareto soma os maiores grupos até alcançar 80% e lista até dez nomes. Anomalias usam a regra de 1,5 vezes o intervalo interquartil. A comparação exige uma coluna de data e quatro datas, com o segundo período no painel. Escolha a medida e o cálculo no painel antes de usar atalhos. Uma medida citada pelo nome usa soma por padrão, ou média se solicitada ou para disponibilidade. A classificação pode errar. O botão Gerar gráfico continua usando regras.

### Modelo opcional

Em Python 3.12, na raiz do projeto e no ambiente virtual, execute:

```powershell
python -m pip install -r requirements-ai.txt
python instalar_modelo.py
```

O instalador baixa o [Qwen2.5 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) Q4_K_M (491 MB) e verifica o SHA-256. Reinicie o servidor. O arquivo runtime/qwen.gguf fica fora do Git. A configuração foi testada no Windows x64. Outros sistemas podem exigir compilador. Sem o modelo ou se ele falhar, o assistente usa regras locais para pedidos conhecidos.

Em Análise de dados, escolha uma pasta em **Salvar em** antes de analisar. O perfil registra uma entrada com o original e o resumo PDF inicial. As mudanças de filtro e os downloads personalizados não criam novas entradas. A opção temporária não grava o arquivo no perfil. Pastas são agrupamentos por conta no banco. Os arquivos físicos ficam no armazenamento do servidor.

## 0.8 · Filtros dinâmicos

Escolha Análise de dados no menu do conversor para levar o arquivo selecionado ao painel. Ao alterar os filtros o site recalcula os indicadores automaticamente. Cada atualização de arquivo avulso reenvia o arquivo ao servidor.

Em Relatório interativo, marque as colunas extras e baixe o HTML. Abra o arquivo em um navegador com JavaScript para ajustar a loja, período e busca textual sem conexão. O HTML contém as linhas de todas as lojas e períodos incluídos no recorte de texto inicial, com os campos de agrupamento, medida, lojas, datas e colunas selecionadas. Compartilhe apenas com pessoas autorizadas. O gráfico de barras mantém o agrupamento e o cálculo escolhidos. O PDF continua estático.

Em Análise de dados, combine loja e período antes de baixar o PDF. Loja, filial e unidade usam correspondência exata. Quando há várias colunas com títulos numéricos, selecione uma apenas se ela representar uma loja. Nesse caso o filtro considera linhas com quantidade positiva naquela coluna. Teste [lojas.csv](examples/lojas.csv) com loja 1037 e março de 2026. A soma de Quantidade é 20.

Com **Incluir tabelas completas** marcado, os PDFs incluem anexos para os quadros com mais de seis itens e para o gráfico personalizado com mais de doze grupos. São resultados agrupados com filtros aplicados. Para conservar apenas os gráficos, desmarque a opção.

## 0.7.1 · Cores do painel

Escolha uma das quatro paletas, edite as seis cores ou use Sortear cores. O navegador guarda a preferência localmente. O resumo e os gráficos detalhados usam a seleção nas exportações PDF. A rosca só aparece quando todos os grupos cabem no quadro. Os percentuais consideram os registros válidos da dimensão.

## 0.7 · Visão geral automática

Ao analisar um arquivo, os filtros de texto e período atualizam o resumo. A visão geral prioriza até três dimensões categóricas, com até seis grupos por quadro. Vazios e erros reconhecidos do Excel ficam fora das contagens por grupo. O quadro de qualidade lista erros e lacunas em colunas parcialmente preenchidas. A contagem de erros considera células, inclusive quando várias pertencem à mesma linha. Clique nos títulos para explorar as colunas. Baixe o resumo em página única ou os gráficos personalizados em páginas individuais.

## 0.6.1 · Assistente de gráficos e PDF

No painel de BI, experimente “soma de valor por loja de 11/12/2026 a 12/12/2026” com examples/analise.csv. O resultado é 7. O assistente usa regras locais, nomes de colunas e datas DD/MM/AAAA inclusivas. Sem cálculo explícito usa média simples. Uma data isolada seleciona um dia. Confira a interpretação antes de exportar. Filtros anteriores permanecem até a limpeza. Use Contém para buscar trechos em todas as colunas ou em uma delas.

O modo automático sugere linhas e barras para séries ordenadas e acrescenta pizza para poucas categorias aditivas. Baixar gráficos em PDF gera uma página por gráfico com os filtros e os indicadores. Não requer Power BI. O relatório preserva o limite visual de 12 grupos e os indicadores do conjunto filtrado.

## 0.6 · Painel de BI

Em Análise de dados, envie o CSV de exemplo ou clique em Analisar em um arquivo salvo. Agrupe por loja e selecione Soma de valor. O total é 108, incluindo a linha repetida e o grupo sem loja. Filtre loja por Sul e aplique para obter 4. A busca é parcial e ignora maiúsculas.

Alterne entre barras, linhas e pizza sem nova consulta. Cada aplicação dos filtros reprocessa o original (com reenvio para uploads avulsos). Contagem inclui todas as linhas filtradas. As demais operações ignoram medidas vazias. O gráfico mostra até 12 grupos em ordem de data, de número ou por resultado decrescente para categorias. Pizza exige até 12 grupos e soma ou contagem não negativa com total positivo. Os indicadores do painel abrangem todos os grupos filtrados. O relatório CSV de qualidade continua cobrindo o arquivo inteiro.

## 0.5 · Análise exploratória

Após entrar, abra **Análise de dados** e envie CSV UTF-8, XLSX ou XLSM. Também é possível analisar o original de um processamento salvo. O envio sem pasta usa um arquivo temporário. Selecione uma coluna para explorar frequências e estatísticas ou baixe o resumo por coluna em CSV.

Teste com [analise.csv](examples/analise.csv). São 5 linhas, 1 repetição, 1 célula vazia e 95% de preenchimento. A coluna valor tem média 21,6, mediana 2 e um valor atípico (100).

A análise remove espaços nas extremidades e conta repetições além da primeira. Os tipos são inferidos, com proteção para códigos com zeros à esquerda. Ponto ou vírgula simples indica decimal. Fórmulas usam resultados salvos. O desvio padrão é populacional. Com pelo menos quatro números usamos quartis inclusivos e limites de 1,5 vezes o intervalo interquartil. Os valores atípicos permanecem na amostra.

API autenticada — POST /api/analysis (file, separator, sheet, header) e GET /api/jobs/{id}/analysis.

## Projeto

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
| GET | `/api/jobs` | Consultar as execuções da conta |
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

- Demonstração local com cadastro e sessão por usuário. Execute apenas em localhost.
- Sem teto fixo de MB no aplicativo. Limites de processamento: 50.000 linhas e 100 colunas. PDF limitado a 1.000 linhas, em blocos de largura variável.
- CSV deve usar UTF-8. Valores são tratados como texto para preservar identificadores.
- Excel → PDF gera uma tabela: não preserva gráficos, estilos ou layout de impressão. Na prévia de Excel para PDF e no PDF, usamos os resultados salvos no Excel. Fórmulas sem resultado salvo ficam em branco. A linha dos títulos pode ser escolhida manualmente. Linhas anteriores são omitidas.
- CSV exportado neutraliza prefixos de fórmula com apóstrofo, alterando intencionalmente esses valores para uso seguro em planilhas.
- Validação genérica de vazios e duplicatas; não valida ainda regras específicas de vendas.
- Arquivos permanecem em `runtime/` (ou volume Docker) até limpeza manual. Não envie dados sensíveis para esta demonstração.
- O modo local não recupera tarefas interrompidas: elas são marcadas como falhas no reinício. Use uma única instância da API nesse modo.
- Docker/Celery requerem validação de integração no ambiente de destino. Não há promessa de processamento exatamente uma vez.
- Tabelas de histórico são criadas na inicialização. Migrações Alembic e importação de dados de negócio ainda não foram implementadas.

## Próximas entregas

- Importação de vendas no PostgreSQL, com regras de negócio e deduplicação.
- Migrações, retenção automática e limites por usuário.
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

## Perfil e pastas (0.3)

Crie uma conta local com usuário e senha de pelo menos oito caracteres. A sessão dura 24 horas.
Crie pastas pelo perfil, escolha o destino antes de processar ou use Mover para em Meus arquivos.
O link Original baixa o arquivo enviado. A prévia é temporária. Os registros anteriores à versão
0.3 permanecem no armazenamento sem vínculo com contas e não aparecem na listagem.

A API usa cookie de sessão. POST /api/register e /api/login recebem username e password por formulário.
GET /api/profile lista as pastas. POST /api/folders recebe name. POST /api/jobs e
/api/jobs/{id}/move aceitam folder (vazio para remover da pasta). POST /api/logout encerra a sessão.
Não há cota de disco ou expiração de arquivos. Mantenha o serviço local.

XLSM é aceito para leitura dos dados, sem executar macros. A prévia e o envio não têm limite fixo em MB.

Na operação Excel para PDF, clique em Pré-visualizar dados para pesquisar e marcar colunas.
A ordem original é mantida. Na API, envie columns=1,3 para incluir a primeira e terceira
colunas. Omitir o campo inclui todas.

## Acesso e perfil

Use Meu perfil no rodapé para criar pastas ou adicionar um e-mail a uma conta local.
Cadastros por e-mail e alterações de endereço exigem um código enviado por SMTP.
Configure SMTP_HOST, SMTP_PORT (587 STARTTLS ou 465 TLS), SMTP_USER, SMTP_PASSWORD e
SMTP_FROM no .env local e reinicie o servidor. Mantenha SESSION_SECRET estável entre processos.
A primeira requisição retorna 202 quando o envio é aceito. Repita com o campo code
em até 10 minutos. São permitidas cinco tentativas e um reenvio por minuto.
Contas antigas podem confirmar no perfil com a senha atual. Cadastro apenas por usuário continua disponível.
Não há associação automática entre contas locais e provedores externos.

Para ativar o login externo, copie .env.example para .env e configure localmente
o ID e o segredo de cada aplicativo web. Defina SESSION_SECRET com um segredo aleatório.
Cadastre os retornos exatos (use o mesmo endereço de FILEFLOW_URL no navegador):

- Google, cliente OAuth Web: http://127.0.0.1:8000/auth/google/callback
- Microsoft, aplicativo Web para contas pessoais: http://127.0.0.1:8000/auth/microsoft/callback

Para Microsoft, se necessário, registre o retorno HTTP de loopback no manifesto.
Reinicie o servidor. Em Docker, injete as variáveis no serviço api.
Nunca publique o .env. Login externo requer configuração real e validação no provedor.

### Remetente dos códigos

Escolha um remetente no .env local. Os destinatários podem usar Gmail ou Outlook em ambos os casos.
- MAIL_PROVIDER=gmail usa smtp.gmail.com e SMTP_PORT=587. Configure SMTP_USER com o Gmail remetente e SMTP_PASSWORD com uma senha de app do Google.
- MAIL_PROVIDER=outlook usa Microsoft Graph com consentimento delegado Mail.Send e offline_access. Configure OUTLOOK_CLIENT_ID, OUTLOOK_CLIENT_SECRET e OUTLOOK_REFRESH_TOKEN. Renove o token quando expirar ou for revogado.
- MAIL_PROVIDER=smtp mantém a configuração SMTP personalizada.

Reinicie o servidor após configurar. Não compartilhe segredos ou publique o .env.

## Migrar do SQLite para Supabase no Windows

Use um projeto Supabase novo. Mantenha o esquema fileflow fora da API pública.
Aguarde os trabalhos terminarem e pare a API e os workers. Abra migrar-supabase.bat,
confira as contagens e digite MIGRAR. Cole a URI do Session pooler na porta 5432,
sem parâmetros, mantendo [YOUR-PASSWORD] para digitar a senha separadamente.
O programa faz backup em runtime, copia para o esquema fileflow em uma transação,
confere os registros e grava DATABASE_URL em .env. Guarde esse arquivo em segredo.
Se a gravação falhar depois da cópia, configure DATABASE_URL com a mesma URI e
senha codificada para URL. O programa recusa um destino preenchido.

Reabra iniciar.bat e entre de novo. Sessões e códigos pendentes ficam de fora.
Os arquivos e a configuração de Gmail continuam locais. Para voltar à cópia
anterior, pare a API e retire DATABASE_URL de .env. Alterações posteriores no
PostgreSQL não serão sincronizadas com o SQLite.

## Login social e envio de códigos no Windows

Execute configurar-login.bat no computador do servidor. O assistente usa a
proteção DPAPI da conta Windows e grava runtime/server.dpapi. A configuração
local tem precedência sobre as variáveis de cada provedor cadastrado.
O servidor precisa rodar com o mesmo usuário Windows. No Linux, use as
variáveis de ambiente de .env.example. Nunca publique .env ou runtime.

1. Google Cloud — crie um cliente OAuth Web, cadastre a URL exibida e informe
   ID e segredo no assistente. Se estiver em modo de teste, inclua as contas de teste.
2. Microsoft Entra — registre um aplicativo Web para contas pessoais e informe
   o ID do aplicativo e o valor do segredo. Use o retorno exato exibido.
3. Gmail — escolha o remetente e informe uma senha de aplicativo do Google.
   A conexão SMTP é testada sem enviar mensagens.

Reinicie o servidor. Teste cada login em janela privada e confirme o recebimento
do código no perfil. Logins sociais têm identidades separadas das contas locais.

## FileFlow 0.11 — análise de arquivos grandes

A análise de CSV, XLSX e XLSM aceita até 500 mil linhas, 100 colunas e 3 milhões de células por tabela. As conversões continuam com os limites anteriores. O processamento mantém as linhas em memória. O cache por sessão expira após 10 minutos e pode ser dispensado se a tabela não couber no orçamento de 128 MiB por processo.

Polars agrupa contagens e somas de inteiros de até 1 bilhão em módulo a partir de 50 mil linhas, exceto agrupamentos por data. Os demais casos usam Python. A leitura de Excel continua com openpyxl.

Em Análise de dados, use o assistente com os cabeçalhos de `examples/lojas.csv` e selecione Data como referência.

- Top 2 lojas por quantidade
- Média de quantidade na loja 1037 de 01/03/2026 a 31/03/2026
- Gráfico de barras de soma de quantidade por produto na loja 1037

O ranking limita a exibição a 12 grupos. Os indicadores abrangem todo o recorte filtrado. Limpe os filtros para consultar a base inteira.

Para comparar leitura de CSV e soma por loja em Python, Polars e DuckDB, instale as dependências do projeto e execute `python -m pip install duckdb` e `python benchmark_large.py`. DuckDB é opcional e usado apenas pelo teste. O script compara os resultados para 100 mil e 500 mil linhas sintéticas, sem acessar o banco.
