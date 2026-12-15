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
    renderAnalysis(data, filename, url, body, id);
  } catch(err) {
    if (id === analysisRequest) status.textContent = err.message;
  }
}

function renderAnalysis(data, filename, url, body, id) {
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
  dashboard(data.columns, url, body, id, metrics, format);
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

function dashboard(columns, url, original, id, metrics, format) {
  const controls = $('biControls');
  const {group, metric, field, op, term} = controls.elements;
  const kind = $('chartKind');
  const plot = $('biPlot');
  const status = $('biStatus');
  const numeric = columns.some(c => c.stats);
  for (const select of [group, metric, field]) {
    select.replaceChildren();
    columns.forEach((c, i) => {
      if (select !== metric || c.stats) select.add(new Option(c.name, i));
    });
  }
  for (const option of op.options) option.disabled = !numeric && option.value !== 'count';
  group.selectedIndex = Math.max(0, columns.findIndex(c => c.type === 'Texto' || c.type === 'Data'));
  field.value = group.value;
  op.value = 'count';
  term.value = '';
  kind.selectedIndex = 0;
  let seq = 0;
  let result;
  function draw() {
    plot.replaceChildren();
    if (!result?.points.length) return;
    const points = result.points;
    const values = points.map(p => p[1]);
    const sum = values.reduce((a,b)=>a+b,0);
    const pie = kind.selectedIndex === 2;
    if (pie && (!['sum','count'].includes(op.value) || Math.min(...values)<0 || sum<=0 || result.groups>12)) {
      plot.append(element('p','Para pizza, use contagem ou soma com valores não negativos, total positivo e até 12 grupos. Ajuste o filtro ou escolha outro gráfico.'));
      return;
    }
    const svgNode = (tag, attrs) => {
      const node = document.createElementNS('http://www.w3.org/2000/svg',tag);
      for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
      return node;
    };
    const svg = svgNode('svg',{viewBox:'0 0 560 270','aria-hidden':'true'});
    const list = element('ol','','biLegend');
    const low = Math.min(0,...values);
    const span = Math.max(0,...values)-low || 1;
    const y = v => 230-205*(v-low)/span;
    const step = 530/points.length;
    const x = i => 15+(i+0.5)*step;
    if (!pie) svg.append(svgNode('path',{d:'M10 '+y(0)+' h540',stroke:'currentColor',opacity:.5}));
    if (kind.selectedIndex === 1) {
      svg.append(svgNode('polyline',{points:values.map((v,i)=>x(i)+','+y(v)).join(' '),
        fill:'none',stroke:'#5289ed','stroke-width':3}));
    }
    let offset = 0;
    points.forEach(([key,v],i)=>{
      const color = pie ? 'hsl('+((215+i*137.5)%360)+' 65% 54%)' : v<0 ? '#e27765' : '#5085ea';
      let shape;
      if (pie) {
        const length = 100*v/sum;
        shape = svgNode('circle',{cx:280,cy:135,r:60,fill:'none',stroke:color,'stroke-width':120,
          pathLength:100,'stroke-dasharray':length+' '+(100-length),'stroke-dashoffset':-offset,transform:'rotate(-90 280 135)'});
        offset += length;
      } else {
        shape = kind.selectedIndex === 1 ? svgNode('circle',{cx:x(i),cy:y(v),r:5,fill:color})
          : svgNode('rect',{x:x(i)-step*.32,y:Math.min(y(v),y(0)),width:step*.64,height:Math.abs(y(v)-y(0)),rx:4,fill:color});
        const tick = svgNode('text',{x:x(i),y:255,fill:'currentColor','text-anchor':'middle'});
        tick.textContent = i+1;
        svg.append(tick);
      }
      const label = key || '(vazio)';
      const value = format(v)+(pie ? ' · '+format(100*v/sum)+'%' : '');
      const title = svgNode('title',{});
      title.textContent = label+' · '+value;
      shape.append(title);
      svg.append(shape);
      const item = element('li','');
      item.style.borderLeft = '5px solid '+color;
      item.append(element('span',(i+1)+'. '+label),element('strong',value));
      list.append(item);
    });
    plot.append(svg,list);
  }
  function clear() {
    seq++;
    result = null;
    metric.disabled = op.value === 'count';
    plot.replaceChildren();
    $('biMetrics').replaceChildren();
    status.textContent = 'Aplique os filtros para atualizar o painel.';
  }
  kind.onchange = draw;
  controls.oninput = clear;
  controls.onsubmit = async e => {
    e.preventDefault();
    clear();
    const current = seq;
    const body = new FormData();
    if (original) for (const [k,v] of original) body.append(k,v);
    body.set('dashboard',JSON.stringify({group:+group.value,metric:+metric.value,field:+field.value,op:op.value,term:term.value}));
    status.textContent = 'Calculando indicadores…';
    try {
      const response = await fetch(url,{method:'POST',body});
      const data = await readResponse(response);
      if (current !== seq || id !== analysisRequest) return;
      if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Erro ao calcular o painel.');
      result = data;
      const label = op.selectedOptions[0].text + (metric.disabled ? '' : ' de '+metric.selectedOptions[0].text);
      metrics($('biMetrics'),[[label,data.total],['Linhas filtradas',data.matched],['Linhas usadas',data.used],['Grupos',data.groups]]);
      status.textContent = data.used ? 'Por '+group.selectedOptions[0].text+' · '+data.points.length+' de '+data.groups+' grupos exibidos. Indicadores incluem todos os grupos filtrados.' : 'Nenhum valor para esta seleção.';
      draw();
    } catch(err) {
      if (current === seq && id === analysisRequest) status.textContent = err.message;
    }
  };
  controls.requestSubmit();
}
