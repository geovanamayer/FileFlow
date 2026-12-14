const form = document.querySelector('#upload');
const message = document.querySelector('#message');
const labels = {queued:'Na fila',processing:'Processando',completed:'Concluído',failed:'Falhou'};
const operations = {clean:'Limpeza para Excel',csv_to_xlsx:'CSV para Excel',xlsx_to_csv:'Excel para CSV',xlsx_to_pdf:'Excel para PDF',validate:'Validação'};
document.querySelector('#file').addEventListener('change', e => {
  document.querySelector('#file-name').textContent = e.target.files[0]?.name || 'CSV ou XLSX · até 10 MB';
});
function element(tag, text, className) {
  const node = document.createElement(tag); node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function refresh() {
  try {
    const response = await fetch('/api/jobs');
    if (!response.ok) throw new Error('Não foi possível consultar os processamentos.');
    const jobs = await readResponse(response);
    const container = document.querySelector('#jobs'); container.replaceChildren();
    if (!jobs.length) container.append(element('p','Nenhum arquivo processado ainda.'));
    for (const job of jobs) {
      const card = element('article','','job'); const info = element('div','','job-info');
      info.append(element('strong',job.filename),element('p',operations[job.operation]));
      if (job.metrics?.rows !== undefined) info.append(element('p',`${job.metrics.rows} linhas · ${job.metrics.columns} colunas${job.metrics.issues !== undefined ? ` · ${job.metrics.issues} ocorrências` : ''}`));
      if (job.operation === 'clean' && job.metrics?.input_rows !== undefined)
        info.append(element('p', summary(job.metrics)));
      if (job.error) info.append(element('p',job.error,'error'));
      card.append(info,element('span',labels[job.status],'status'));
      if (job.download_url) { const link = element('a','Baixar resultado'); link.href = job.download_url; card.append(link); }
      container.append(card);
    }
  } catch (error) { message.textContent = error.message; }
}
form.addEventListener('submit', async event => {
  event.preventDefault(); const button = document.querySelector('#submit'); button.disabled = true;
  message.textContent = 'Enviando arquivo…';
  try {
    const file = document.querySelector('#file').files[0];
    if (file.size > 10 * 1024 * 1024) throw new Error('O arquivo deve ter até 10 MB.');
    const response = await fetch('/api/jobs',{method:'POST',body:new FormData(form)});
    const result = await readResponse(response);
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Confira os campos do formulário.');
    message.textContent = 'Arquivo recebido. Acompanhe o resultado abaixo.'; await refresh();
  } catch (error) { message.textContent = error.message; }
  finally { button.disabled = false; }
});
document.querySelector('#refresh').addEventListener('click',refresh);
refresh(); setInterval(refresh,3000);

const sample = document.querySelector('#sample');
const preview = document.querySelector('#preview');
const {operation, separator, sheet, file} = form.elements;
let revision = 0;

function configure(eventSourceIsNewFile = false) {
  revision++;
  sample.replaceChildren();
  message.textContent = '';
  const excel = file.files[0]?.name.toLowerCase().endsWith('.xlsx');
  const exporting = operation.value === 'xlsx_to_csv';
  const cleaning = document.querySelector('#cleaning');
  cleaning.hidden = cleaning.disabled = operation.value !== 'clean';
  sheet.parentElement.hidden = sheet.disabled = !excel;
  separator.parentElement.hidden = separator.disabled = excel && !exporting;
  separator.options[0].disabled = exporting;
  if (exporting && separator.value === 'auto') separator.value = ';';
  if (!exporting && !excel && eventSourceIsNewFile) separator.value = 'auto';
  if (excel && operation.value === 'csv_to_xlsx')
    message.textContent = 'Para um arquivo Excel, escolha limpeza, validação ou exportação para CSV ou PDF.';
}

function summary(m) {
  return m.trimmed + ' células ajustadas · ' + m.empty + ' linhas vazias removidas · ' +
    m.duplicates + ' duplicadas removidas';
}

form.addEventListener('input', e => {
  if (e.target === file) sheet.value = 0;
  configure(e.target === file);
});
configure();
preview.onclick = async () => {
  if (!form.reportValidity()) return;
  const current = revision;
  preview.disabled = true;
  sample.replaceChildren(element('p','Lendo arquivo…'));
  try {
    if (file.files[0].size > 10485760) throw Error('Limite de 10 MB.');
    const response = await fetch('/api/preview',{method:'POST',body:new FormData(form)});
    const data = await readResponse(response);
    if (current !== revision) return;
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Confira as opções.');
    const m = data.metrics;
    const names = {';':'ponto e vírgula', ',':'vírgula', '|':'barra vertical', '\t':'tabulação'};
    sample.replaceChildren(element('strong','Prévia · ' + data.rows.length + ' de ' + m.rows + ' linhas'));
    if (!separator.disabled) sample.append(element('p','Separador usado — ' + names[m.separator]));
    if (operation.value === 'clean') sample.append(element('p',summary(m)));
    if (m.columns === 1) sample.append(element('p','Uma coluna encontrada. Confira o separador.'));
    const box = element('div','','scroll');
    const table = document.createElement('table');
    [data.headers,...data.rows].forEach((row,i) => {
      const line = table.insertRow();
      row.forEach(v => line.append(element(i ? 'td':'th', v)));
    });
    box.append(table);
    sample.append(box);
  } catch(error) {
    if (current === revision) sample.replaceChildren(element('p',error.message,'error'));
  } finally { preview.disabled = false; }
};

async function readResponse(response) {
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw Error('O servidor não conseguiu concluir a operação. Tente novamente. Código ' + response.status);
  }
  return response.json();
}
