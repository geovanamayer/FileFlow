function analyzeSaved(job) {
  $('analyzeForm').reset();
  $('analyzeForm').elements.file.dispatchEvent(new Event('change'));
  runAnalysis('/api/jobs/' + job.id + '/analysis', job.filename);
}

let analysisRequest = 0;
async function runAnalysis(url, filename, body) {
  const id = ++analysisRequest;
  const status = $('analysisStatus');
  $('report').hidden = true;
  status.textContent = 'Analisando ' + filename + '…';
  try {
    const res = await fetch(url, body ? {method:'POST', body} : {});
    const data = await readResponse(res);
    if (id !== analysisRequest) return;
    if (!res.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Confira o arquivo e as opções.');
    status.textContent = 'Títulos na linha ' + data.header + ' · Análise do arquivo original';
    renderAnalysis(data, filename);
  } catch(err) {
    if (id === analysisRequest) status.textContent = err.message;
  }
}

function renderAnalysis(data, filename) {
  const format = n => n == null ? '—' : n.toLocaleString('pt-BR',{maximumFractionDigits:4});
  const metrics = (target, values) => {
    target.replaceChildren();
    for (const [label, value] of values) {
      const box = element('div','','metric');
      box.append(element('small',label),element('strong',format(value)));
      target.append(box);
    }
  };
  $('reportTitle').textContent = filename;
  metrics($('kpis'), [['Linhas',data.rows],['Colunas',data.columns.length],
    ['Células vazias',data.missing],['Linhas duplicadas',data.duplicates],['Preenchimento',format(data.fill)+'%']]);
  const labels = {min:'Mínimo',max:'Máximo',mean:'Média',median:'Mediana',std:'Desvio padrão',outliers:'Atípicos'};
  const detail = c => {
    const panel = $('fieldDetails');
    panel.replaceChildren(element('h2',c.name + ' · ' + c.type));
    if (c.stats) {
      const grid = element('div','','statsGrid');
      metrics(grid, Object.entries(labels).map(([key,label])=>[label,c.stats[key]]));
      panel.append(grid);
    }
    if (c.first) panel.append(element('p','Período de ' + c.first + ' a ' + c.last));
    panel.append(element('h3', c.top.length ? 'Valores mais frequentes' : 'Sem valores preenchidos'));
    for (const [value,count] of c.top) {
      const row = element('div','','frequency');
      const bar = document.createElement('progress');
      bar.max = data.rows-c.missing;
      bar.value = count;
      bar.setAttribute('aria-label',value);
      row.append(element('span',value),bar,element('strong',format(count)));
      panel.append(row);
    }
  };
  const filter = $('findField');
  filter.value = '';
  filter.oninput = () => {
    const tbody = $('fields');
    tbody.replaceChildren();
    const visible = data.columns.filter(c=>c.name.toLowerCase().includes(filter.value.trim().toLowerCase()));
    $('fieldDetails').hidden = !visible.length;
    if (!visible.length) {
      const cell = tbody.insertRow().insertCell();
      cell.colSpan = 6;
      cell.textContent = 'Nenhuma coluna encontrada.';
      return;
    }
    for (const c of visible) {
      const row = tbody.insertRow();
      const btn = element('button',c.name,'secondary');
      row.insertCell().append(btn);
      for (const value of [c.type,c.missing,c.unique,format(c.fill)+'%',c.stats?.outliers]) row.insertCell().textContent = format(value);
      row.onclick = () => {
        for (const r of tbody.rows) r.classList.toggle('selectedField',r===row);
        detail(c);
      };
    }
    tbody.rows[0].click();
  };
  filter.oninput();
  $('exportReport').onclick = () => {
    const rows = [['Coluna','Tipo','Vazios','Distintos','Preenchimento (%)',...Object.values(labels),'Início','Fim']];
    for (const c of data.columns) rows.push([c.name,c.type,c.missing,c.unique,c.fill,
      ...Object.keys(labels).map(k=>c.stats?.[k]),c.first,c.last]);
    const quote = v => {
      let text = typeof v === 'number' ? String(v).replace('.',',') : String(v ?? '');
      if (typeof v === 'string' && /^[=+@-]/.test(text.trimStart())) text = "'" + text;
      return '"' + text.replaceAll('"','""') + '"';
    };
    const csv = rows.map(row=>row.map(quote).join(';')).join('\r\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
    a.download = 'fileflow-analise.csv';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  $('report').hidden = false;
}

document.addEventListener('DOMContentLoaded', () => {
  const form = $('analyzeForm');
  form.elements.file.onchange = () => {
    const excel = /[.]xls[xm]$/i.test(form.elements.file.files[0]?.name || '');
    $('excelOption').hidden = form.elements.sheet.disabled = !excel;
    $('csvOption').hidden = form.elements.separator.disabled = excel;
    form.elements.sheet.value = 0;
    $('report').hidden = true;
    $('analysisStatus').textContent = '';
    analysisRequest++;
  };
  form.elements.file.onchange();
  form.onsubmit = e => {
    e.preventDefault();
    runAnalysis('/api/analysis',form.elements.file.files[0].name,new FormData(form));
  };
});
