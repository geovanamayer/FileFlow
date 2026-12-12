const form = document.querySelector('#upload');
const message = document.querySelector('#message');
const labels = {queued:'Na fila',processing:'Processando',completed:'Concluído',failed:'Falhou'};
const operations = {csv_to_xlsx:'CSV para Excel',xlsx_to_csv:'Excel para CSV',xlsx_to_pdf:'Excel para PDF',validate:'Validação'};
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
    const jobs = await response.json();
    const container = document.querySelector('#jobs'); container.replaceChildren();
    if (!jobs.length) container.append(element('p','Nenhum arquivo processado ainda.'));
    for (const job of jobs) {
      const card = element('article','','job'); const info = element('div','','job-info');
      info.append(element('strong',job.filename),element('p',operations[job.operation]));
      if (job.metrics?.rows !== undefined) info.append(element('p',`${job.metrics.rows} linhas · ${job.metrics.columns} colunas${job.metrics.issues !== undefined ? ` · ${job.metrics.issues} ocorrências` : ''}`));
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
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Confira os campos do formulário.');
    message.textContent = 'Arquivo recebido. Acompanhe o resultado abaixo.'; await refresh();
  } catch (error) { message.textContent = error.message; }
  finally { button.disabled = false; }
});
document.querySelector('#refresh').addEventListener('click',refresh);
refresh(); setInterval(refresh,3000);
