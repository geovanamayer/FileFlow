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
  field.add(new Option('Todas as colunas', '-1'), 0);
  field.value = '-1';
  op.value = 'count';
  term.value = '';
  kind.selectedIndex = 0;
  let seq = 0;
  let result;
  const {dateIndex,start,end} = controls.elements;
  dateIndex.replaceChildren(new Option('Escolha a data','-1'));
  columns.forEach((c,i)=>{
    if (c.type === 'Data') dateIndex.add(new Option(c.name,i));
  });
  if (dateIndex.length === 2) dateIndex.selectedIndex = 1;
  start.value = end.value = '';
  const messages = $('messages');
  messages.replaceChildren();
  const chat = $('askChart');
  chat.reset();
  const say = text => {
    messages.append(element('p',text));
    messages.scrollTop = messages.scrollHeight;
  };
  const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  chat.onsubmit = e => {
    e.preventDefault();
    const question = chat.elements[0].value.trim();
    if (!question) return;
    say('Você · '+question);
    const q = normalize(question);
    const dates = [...question.matchAll(/\b(\d{1,2})\/(\d{1,2})\/(\d{4})\b/g)]
      .map(([,d,m,y])=>y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0'));
    if (dates.length > 2 || dates.some(d=>isNaN(Date.parse(d)) || new Date(d).toISOString().slice(0,10)!==d)
        || (!dates.length && /\b(janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|ontem|hoje|semana|mes|20\d\d)\b/.test(q))) {
      return say('Informe uma data ou duas datas completas em DD/MM/AAAA.');
    }
    const names = columns.map(c=>normalize(c.name));
    const mentioned = names.map((name,i)=>({name,i})).filter(({name})=>name && (' '+q+' ').includes(' '+name+' '));
    const metricsFound = mentioned.filter(({i})=>columns[i].stats);
    const dateFound = mentioned.filter(({i})=>columns[i].type==='Data');
    const chosenDate = dateFound.length===1 ? dateFound[0].i : +dateIndex.value;
    if (dates.length && chosenDate<0) return say('Escolha a data de referência no painel. Se não houver opções, confira o formato da coluna.');
    const operation = /\b(contagem|quantos|quantas|conte)\b/.test(q) ? 'count'
      : /\b(soma|somar|total)\b/.test(q) ? 'sum' : /\b(maximo|maior|maxima)\b/.test(q) ? 'max'
      : /\b(minimo|menor|minima)\b/.test(q) ? 'min' : 'mean';
    const match = q.match(/\bpor (.+)/);
    let dimension = chosenDate >= 0 ? chosenDate : +group.value;
    if (match) {
      const target = match[1];
      const found = mentioned.filter(({name})=>(target+' ').startsWith(name+' ')).sort((a,b)=>b.name.length-a.name.length);
      if (found.length) dimension = found[0].i;
      else if (!/^dia\b/.test(target) || chosenDate<0) return say('Após “por”, use o nome de uma coluna da planilha.');
    }
    const measures = metricsFound.filter(({i})=>i!==dimension || !match);
    if (operation !== 'count' && measures.length!==1) return say('Informe uma única medida numérica pelo nome. Opções: '+(Array.from(metric.options,o=>o.text).join(', ') || 'nenhuma. Peça uma contagem.'));
    if (operation !== 'count') metric.value = measures[0].i;
    op.value = operation;
    group.value = dimension;
    dateIndex.value = chosenDate;
    if (dates.length) {
      start.value = dates[0];
      end.value = dates[1] || dates[0];
    }
    kind.value = q.includes('pizza') ? 'pie' : q.includes('barras') ? 'bar' : q.includes('linhas') ? 'line' : 'auto';
    chat.reset();
    say('Seleção · '+op.selectedOptions[0].text+(operation==='count'?'':' de '+metric.selectedOptions[0].text)+' por '+group.selectedOptions[0].text+
        (start.value || end.value ? ' · '+start.value+' até '+end.value : ' · Todo o período')+
        (term.value ? ' · Contém '+term.value : '')+'. Para filtrar produtos específicos, use Contém.');
    controls.requestSubmit();
  };
  const download = $('biPdf');
  const summary = $('summaryPdf');
  function overview(data) {
    if (!data) return;
    $('overview').hidden = false;
    summary.disabled = false;
    metrics($('summaryCards'),data.cards);
    const panels = $('summaryPanels');
    panels.replaceChildren();
    for (const panel of data.panels) {
      const box = element('article','');
      const label = panel.title+' · '+panel.items.length+' de '+panel.size;
      if (panel.index != null) {
        const explore = element('button',label,'secondary');
        explore.type = 'button';
        explore.onclick = () => {
          group.value = panel.index;
          op.value = 'count';
          kind.value = 'auto';
          controls.requestSubmit();
          $('biMetrics').scrollIntoView({block:'center'});
        };
        box.append(explore);
      } else {
        box.append(element('h3',label));
        if (!panel.items.length) box.append(element('p','Sem ocorrências'));
      }
      const max = Math.max(...panel.items.map(pair=>pair[1]));
      for (const [key,value] of panel.items) {
        const row = element('div','','frequency');
        const bar = document.createElement('progress');
        bar.max = max;
        bar.value = value;
        bar.setAttribute('aria-label',key);
        row.append(element('span',key),bar,element('strong',format(value)));
        box.append(row);
      }
      panels.append(box);
    }
  }
  for (const button of [download,summary]) {
    button.removeAttribute('aria-busy');
    button.disabled = true;
  }
  function draw() {
    plot.replaceChildren();
    if (!result?.points.length) return;
    const points = result.points;
    const values = points.map(p => p[1]);
    const sum = values.reduce((a,b)=>a+b,0);
    download.disabled = !result.charts.length;
    if (!result.charts.length) {
      plot.append(element('p','Para pizza, use contagem ou soma com valores não negativos, total positivo e até 12 grupos.'));
      return;
    }
    for (const type of result.charts) {
      plot.append(element('h3', {bar:'Comparação por grupo',line:'Evolução por grupo',pie:'Participação no total'}[type]));
      drawChart(type,points,values,sum);
    }
  }
  function drawChart(type, points, values, sum) {
    const pie = type === 'pie';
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
    if (type === 'line') {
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
        shape = type === 'line' ? svgNode('circle',{cx:x(i),cy:y(v),r:5,fill:color})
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
    $('overview').hidden = true;
    for (const button of [download,summary]) button.removeAttribute('aria-busy');
    download.disabled = true;
    metric.disabled = op.value === 'count';
    plot.replaceChildren();
    $('biMetrics').replaceChildren();
    status.textContent = 'Aplique os filtros para atualizar o painel.';
  }
  function payload(extra = {}) {
    const body = new FormData();
    if (original) for (const [k,v] of original) body.append(k,v);
    const query = {group:+group.value,metric:+metric.value,field:+field.value,op:op.value,
      dateIndex:+dateIndex.value,start:start.value,end:end.value,term:term.value,smart:true,kind:kind.value,...extra};
    body.set('dashboard',JSON.stringify(query));
    return body;
  }
  kind.onchange = () => controls.requestSubmit();
  controls.oninput = clear;
  field.onchange = async () => {
    const selected = field.value;
    term.value = '';
    const list = $('biValues');
    list.replaceChildren();
    if (selected === '-1') return;
    try {
      const response = await fetch(url,{method:'POST',body:payload({choices:true})});
      const data = await readResponse(response);
      if (!response.ok || id !== analysisRequest || selected !== field.value) return;
      const fragment = document.createDocumentFragment();
      for (const v of data.choices) fragment.append(new Option('',v));
      list.replaceChildren(fragment);
    } catch { /* A busca por texto continua disponível. */ }
  };
  $('biReset').onclick = () => {
    field.value = '-1';
    start.value = end.value = '';
    field.onchange();
    controls.requestSubmit();
  };
  download.onclick = () => exportPdf(download);
  summary.onclick = () => exportPdf(summary);
  async function exportPdf(button) {
    if (button.disabled) return;
    const brief = button === summary;
    const current = seq;
    button.disabled = true;
    button.setAttribute('aria-busy','true');
    try {
      const response = await fetch(url,{method:'POST',body:payload(brief ? {summaryPdf:true} : {pdf:true})});
      if (!response.ok || !response.headers.get('content-type')?.startsWith('application/pdf')) throw Error();
      const blob = await response.blob();
      if (id !== analysisRequest || current !== seq) return;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = brief ? 'fileflow-resumo.pdf' : 'fileflow-painel.pdf';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    } catch {
      if (current === seq && id === analysisRequest) status.textContent = 'Não foi possível gerar o PDF. Tente novamente.';
    } finally {
      if (current === seq && id === analysisRequest) {
        button.removeAttribute('aria-busy');
        button.disabled = false;
      }
    }
  };
  $('biValues').replaceChildren();
  controls.onsubmit = async e => {
    e.preventDefault();
    clear();
    const current = seq;
    const body = payload();
    status.textContent = 'Calculando indicadores…';
    try {
      const response = await fetch(url,{method:'POST',body});
      const data = await readResponse(response);
      if (current !== seq || id !== analysisRequest) return;
      if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Erro ao calcular o painel.');
      result = data;
      overview(data.overview);
      const label = op.selectedOptions[0].text + (metric.disabled ? '' : ' de '+metric.selectedOptions[0].text);
      metrics($('biMetrics'),[[label,data.total],['Linhas filtradas',data.matched],['Linhas usadas',data.used],['Grupos',data.groups]]);
      status.textContent = data.used ? (data.period ? data.period+' · ' : '')+'Por '+group.selectedOptions[0].text+' · '+data.points.length+' de '+data.groups+' grupos exibidos. Indicadores incluem todos os grupos filtrados.' : 'Nenhum valor para esta seleção.';
      draw();
    } catch(err) {
      if (current === seq && id === analysisRequest) status.textContent = err.message;
    }
  };
  controls.requestSubmit();
}
