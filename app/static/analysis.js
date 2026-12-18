function analyzeSaved(job) {
  $('analyzeForm').reset();
  $('analyzeForm').elements.file.dispatchEvent(new Event('change'));
  runAnalysis('/api/jobs/' + job.id + '/analysis', job.filename);
}

let analysisRequest = 0;

function uploadFile(url, body, progress, status, current, nextStep) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url);
    xhr.upload.onprogress = e => {
      if (!current() || !e.lengthComputable) return;
      progress.value = e.loaded / e.total;
      status.textContent = 'Enviando planilha · ' + Math.floor(progress.value * 100) + '%';
    };
    xhr.upload.onload = () => {
      if (!current()) return;
      progress.removeAttribute('value');
      status.textContent = nextStep;
    };
    xhr.onload = () => resolve(new Response(xhr.responseText, {
      status:xhr.status, headers:{'Content-Type':xhr.getResponseHeader('Content-Type') || ''}
    }));
    xhr.onerror = xhr.onabort = () => reject(new Error('Falha ao enviar a planilha.'));
    xhr.send(body);
  });
}

async function runAnalysis(url, filename, body) {
  const id = ++analysisRequest;
  const sourceFile = $('analyzeForm').elements.file.files[0];
  botBusy = true;
  botReport = null;
  $('customResult').hidden = $('hideChart').hidden = true;
  syncBot();
  const status = $('analysisStatus');
  $('report').hidden = true;
  status.textContent = 'Analisando ' + filename + '…';
  try {
    const progress = $('analysisProgress');
    progress.removeAttribute('value');
    progress.hidden = false;
    const res = await (body ? uploadFile(url, body, progress, status, () => id === analysisRequest, 'Calculando indicadores da planilha…') : fetch(url));
    const data = await readResponse(res);
    if (id !== analysisRequest) return;
    if (!res.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Confira o arquivo e as opções.');
    status.textContent = 'Títulos na linha ' + data.header + ' · Análise do arquivo original';
    if (data.saved_id) {
      status.textContent += ' · Original e resumo PDF salvos em '+data.folder+'.';
      url = '/api/jobs/'+data.saved_id+'/analysis';
      body = undefined;
    }
    renderAnalysis(data, filename, url, body, id);
    botReport = {file:sourceFile, name:filename};
  } catch(err) {
    if (id === analysisRequest) status.textContent = err.message;
  } finally {
    if (id === analysisRequest) {
      $('analysisProgress').hidden = true;
      botBusy = false;
      syncBot();
    }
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
  $('qualityDetails').open = false;
  $('qualityCaption').textContent = format(data.rows)+' linhas · '+data.columns.length+' colunas';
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
    $('fieldDetails').hidden = true;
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
        $('fieldDetails').hidden = false;
        detail(c);
      };
    }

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
  dashboard(data.columns, url, body, id, metrics, format, data.stores || [], data.analysis_token);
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
    $('analysisProgress').hidden = true;
    analysisRequest++;
    botBusy = false;
    botReport = null;
    syncBot();
  };
  form.elements.file.onchange();
  $('analysisFolder').onchange = e => fill(destination,e.target.value);
  form.onsubmit = async e => {
    e.preventDefault();
    const submit = $('analyzeSubmit');
    if (submit.disabled) return;
    submit.disabled = true;
    try {
      await runAnalysis('/api/analysis',form.elements.file.files[0].name,new FormData(form));
    } finally { submit.disabled = false; }
  };
});

function dashboard(columns, url, original, id, metrics, format, stores, token) {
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
  const storeChoice = controls.elements.storeChoice;
  storeChoice.replaceChildren(new Option('Todas as lojas','-1'));
  stores.forEach((item,i)=>{
    const option = new Option(item.label+(item.disabled?' · sem quantidade':'') ,i);
    option.disabled = !!item.disabled;
    storeChoice.add(option);
  });
  storeChoice.disabled = !stores.length;
  const hints = [];
  if (!stores.length) hints.push('Nenhuma coluna de loja identificada.');
  if (stores.some(s=>s.value == null)) hints.push('Se os códigos numéricos representam lojas, selecione um para considerar só quantidades positivas.');
  if (stores.length && stores.every(s=>s.disabled)) hints.push('Nenhuma loja com quantidade positiva nesta aba.');
  dateIndex.disabled = start.disabled = end.disabled = dateIndex.length === 1;
  if (dateIndex.disabled) hints.push('Período indisponível. Nenhuma coluna de data reconhecida.');
  $('storeHint').textContent = hints.join(' ');
  start.value = end.value = '';
  const messages = $('messages');
  messages.replaceChildren();
  const chat = $('askChart');
  chat.reset();
  const say = text => {
    messages.append(element('p',text,text.startsWith('Você · ') ? 'userBubble' : 'botBubble'));
    messages.scrollTop = messages.scrollHeight;
  };
  $('botIdeas').open = true;
  $('askLocal').disabled = false;
  say('Posso explicar a planilha, comparar resultados ou montar um gráfico. Vou usar os filtros do painel.');
  const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  const suggestions = $('suggestions');
  suggestions.replaceChildren();
  const measure = columns.find(c => c.stats && !/^(loja|filial|unidade|id|cod)$/i.test(c.name));
  const category = columns.find(c => /^(loja|produto|filial|categoria|cluster)$/i.test(c.name) && c !== measure)
    || columns.find(c => c.type === 'Texto' && c !== measure);
  const shop = stores.find(s => /^\d+$/.test(s.value) && /^(loja|filial|unidade)$/i.test(columns[s.index].name));
  const prompts = [];
  if (category && measure) {
    prompts.push('Top 5 ' + category.name + ' por ' + measure.name);
    prompts.push('Gráfico de barras de soma de ' + measure.name + ' por ' + category.name);
  }
  if (measure) prompts.push('Média de ' + measure.name);
  if (shop) prompts.push('Quantos registros na ' + columns[shop.index].name + ' ' + shop.value + '?');
  const selectedFile = $('analyzeForm').elements.file.files[0];
  if (selectedFile) {
    if (/\.csv$/i.test(selectedFile.name)) prompts.push('Converter para Excel');
    else prompts.push('Converter para PDF', 'Converter para CSV');
  }
  for (const prompt of prompts.filter(p => p.length <= 300)) {
    const button = element('button', prompt, 'secondary');
    button.type = 'button';
    suggestions.append(button);
  }
  $('quickQuestions').onclick = e => {
    if (e.target.tagName !== 'BUTTON') return;
    chat.elements[0].value = e.target.textContent;
    chat.requestSubmit($('askLocal'));
  };
  chat.onsubmit = e => {
    e.preventDefault();
    const question = chat.elements[0].value.trim();
    if (!question) return;
    $('botIdeas').open = false;
    say('Você · '+question);
    if (prepareFromChat(normalize(question), say)) {
      chat.reset();
      return;
    }
    if (!/^(?:(?:gerar?|criar?|mostrar?) (?:um )?)?grafico\b/.test(normalize(question))) {
      if (!controls.reportValidity()) return;
      chat.reset();
      updateDashboard(question);
      return;
    }
    const requestText = normalize(question.replace(/\b\d{1,2}\/\d{1,2}\/\d{4}\b/g, ''));
    const storeCodes = [...requestText.matchAll(/\b(loja|filial|unidade)\s+(\d+)\b/g)];
    if (storeCodes.length > 1) return say('Escolha uma loja por vez.');
    let selectedShop = -1;
    if (storeCodes.length) {
      const [,name,code] = storeCodes[0];
      selectedShop = stores.findIndex(s => normalize(columns[s.index].name) === name && s.value === code);
      if (selectedShop < 0) return say('Confira o código da loja nos filtros.');
    }
    const q = storeCodes.length ? requestText.replace(storeCodes[0][0], '').trim() : requestText;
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
    if (selectedShop >= 0) storeChoice.value = String(selectedShop);
    if (dates.length || selectedShop >= 0) $('chartFilters').open = true;
    if (dates.length) {
      start.value = dates[0];
      end.value = dates[1] || dates[0];
    }
    kind.value = q.includes('pizza') ? 'pie' : q.includes('barras') ? 'bar' : q.includes('linhas') ? 'line' : 'auto';
    chat.reset();
    say('Seleção · '+op.selectedOptions[0].text+(operation==='count'?'':' de '+metric.selectedOptions[0].text)+' por '+group.selectedOptions[0].text+
        (start.value || end.value ? ' · '+start.value+' até '+end.value : ' · Todo o período')+
        (stores[+storeChoice.value] ? ' · '+stores[+storeChoice.value].label : '')+
        (term.value ? ' · Contém '+term.value : '')+'. Para filtrar produtos específicos, use Contém.');
    controls.requestSubmit($('showChart'));
  };
  const download = $('biPdf');
  const summary = $('summaryPdf');
  const offline = $('offline');
  const extras = $('extraFields');
  extras.replaceChildren();
  columns.forEach((c,i)=>{
    const label = document.createElement('label');
    const check = document.createElement('input');
    check.type = 'checkbox';
    check.value = i;
    label.append(check,document.createTextNode(c.name));
    extras.append(label);
  });
  const labels = new Map([[offline,'Baixar painel interativo'],[download,'Baixar gráficos em PDF'],[summary,'Baixar resumo em PDF']]);
  function loading(button, busy) {
    button.textContent = busy ? 'Baixando Resultados' : labels.get(button);
    button.setAttribute('aria-live','polite');
    if (busy) button.setAttribute('aria-busy','true');
    else button.removeAttribute('aria-busy');
    button.disabled = busy;
  }
  const palettes = [
    ['#e8ad06','#169b85','#e37043','#9372ce','#b44676','#77a143'],
    ['#115b82','#00ac92','#ebac42','#de6066','#7764c3','#489adc'],
    ['#146957','#65b66a','#bbbe53','#df7340','#4897a1','#918568'],
    ['#b84937','#ff985b','#dda62b','#a63573','#8554ab','#40759f'],
    ['#6845ce','#4989ee','#23adae','#e55393','#c886e3','#efaf55']
  ];
  const picker = $('paletteName');
  const swatches = $('swatches');
  let colors = palettes[0].slice();
  try {
    const saved = JSON.parse(localStorage.getItem('fileflow.palette'));
    if (Array.isArray(saved) && saved.length===6 && saved.every(c=>typeof c==='string' && /^#[0-9a-f]{6}$/i.test(c))) colors=saved.join() === palettes[1].join() && !localStorage.getItem('fileflow.solar') ? palettes[0].slice() : saved;
  } catch {}
  swatches.replaceChildren();
  function repaint() {
    const index = palettes.findIndex(p=>p.join()===colors.join());
    picker.selectedIndex = index < 0 ? palettes.length : index;
    colors.forEach((c,i)=>swatches.children[i].value=c);
    try { localStorage.setItem('fileflow.solar','1'); localStorage.setItem('fileflow.palette',JSON.stringify(colors)); } catch {}
    if (result) {
      overview(result.overview);
      draw();
    }
  }
  colors.forEach((c,i)=>{
    const input = document.createElement('input');
    input.type='color';
    input.title='Editar cor '+(i+1);
    input.setAttribute('aria-label',input.title);
    input.oninput=()=>{ colors[i]=input.value; repaint(); };
    swatches.append(input);
  });
  picker.onchange=()=>{
    if (picker.selectedIndex===palettes.length) {swatches.firstChild.focus(); return;}
    colors=palettes[picker.selectedIndex].slice();
    repaint();
  };
  $('shuffleColors').onclick=()=>{
    const seed=Math.random()*6;
    colors=colors.map((_,i)=>{
      const h=(seed+i*2.29)%6;
      const channel=n=>{
        const k=(h+n)%6;
        return Math.round(255*(0.48-0.32*Math.max(-1,Math.min(k,4-k,1)))).toString(16).padStart(2,'0');
      };
      return '#'+channel(0)+channel(4)+channel(2);
    });
    repaint();
  };
  repaint();
  function overview(data) {
    if (!data) return;
    $('overview').hidden = false;
    summary.disabled = summary.hasAttribute('aria-busy');
    metrics($('summaryCards'),data.cards);
    const panels = $('summaryPanels');
    panels.replaceChildren();
    Array.from($('summaryCards').children).forEach((box,i)=>box.style.borderLeft='5px solid '+colors[i]);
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
          controls.requestSubmit($('showChart'));
        };
        box.append(explore);
      } else {
        box.append(element('h3',label));
        if (!panel.items.length) box.append(element('p','Sem ocorrências'));
      }
      if (panel.index == null && panel.items.length) {
        const table = element('table','');
        const head = table.createTHead().insertRow();
        for (const name of ['Coluna','Ocorrência','Células']) head.append(element('th',name));
        const body = table.createTBody();
        for (const [key,n] of panel.items) {
          const row=body.insertRow();
          const pos=key.lastIndexOf(' · ');
          const issue=key.slice(pos+3);
          row.insertCell().textContent=key.slice(0,pos);
          const cell=row.insertCell();
          cell.textContent=issue;
          cell.style.borderLeft='4px solid '+colors[issue==='erros'?3:2];
          row.insertCell().textContent=format(n);
        }
        box.append(table);
      } else if (panel.index != null) {
        const total=panel.items.reduce((n,p)=>n+p[1],0);
        const donut = !panels.children.length && panel.items.length===panel.size;
        const chart=element('div','',donut?'ringChart':'rankChart');
        const legend=element('div','','rankList');
        const stops=[];
        let offset=0;
        panel.items.forEach(([key,n],i)=>{
          const color=colors[panels.children.length>1?0:i];
          const row=element('div','','rankRow');
          row.append(element('span',key));
          if (donut) {
            const percent=n/total*100;
            stops.push(color+' '+offset+'% '+(offset+percent)+'%');
            offset+=percent;
            row.style.borderLeft='6px solid '+color;
            row.append(element('strong',format(n)),element('span',percent.toFixed(1).replace('.',',')+'%'));
          } else {
            const track=element('div','','rankTrack');
            const bar=element('div','');
            bar.style.width=(100*n/panel.items[0][1])+'%';
            bar.style.backgroundColor=color;
            track.append(bar);
            row.append(track,element('strong',format(n)));
          }
          legend.append(row);
        });
        if (donut) {
          const ring=element('div','','summaryRing');
          ring.style.background='conic-gradient('+stops.join(',')+')';
          ring.append(element('strong',format(total)));
          chart.append(ring);
        }
        chart.append(legend);
        box.append(chart);
      }
      panels.append(box);
    }
  }
  for (const button of [download,summary,offline]) {
    loading(button,false);
    button.disabled = true;
  }
  function draw() {
    plot.replaceChildren();
    if (!result?.points.length) return;
    const points = result.points;
    const values = points.map(p => p[1]);
    const sum = values.reduce((a,b)=>a+b,0);
    download.disabled = download.hasAttribute('aria-busy') || !result.charts.length;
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
        fill:'none',stroke:colors[0],'stroke-width':3}));
    }
    let offset = 0;
    points.forEach(([key,v],i)=>{
      const color = pie ? (colors[i] || ['#557936','#8672e3','#ad546a','#3984bf','#b49630','#32745b'][i-6]) : v<0 ? colors[3] : colors[0];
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
    for (const button of [download,summary,offline]) loading(button,false);
    download.disabled = true;
    syncMetric();
    title.textContent = 'Resultado';
    plot.replaceChildren();
    $('biMetrics').replaceChildren();
    offline.disabled = true;
    status.textContent = 'Atualizando filtros…';
  }
  async function queryPanel({body, signal}) {
    if (token) {
      body.set('token', token);
      const response = await fetch('/api/analysis/query', {method:'POST', body, signal});
      if (response.status !== 410) return response;
      token = null;
      body.delete('token');
    }
    if (original) for (const [k,v] of original) body.append(k,v);
    return fetch(url, {method:'POST', body, signal});
  }
  function payload(extra = {}) {
    const body = new FormData();

    const query = {group:+group.value,metric:+metric.value,field:+field.value,op:op.value,
      store:stores[+storeChoice.value] || null,dateIndex:+dateIndex.value,start:start.value,end:end.value,term:term.value,smart:true,colors,kind:kind.value,...extra};
    body.set('dashboard',JSON.stringify(query));
    return body;
  }
  const title = $('chartTitle');
  const showResult = () => {
    $('customResult').hidden = $('hideChart').hidden = false;
    openPanel(true);
  };
  chat.elements[0].placeholder = 'Gráfico de contagem por ' + group.selectedOptions[0].text;
  function syncMetric() {
    metric.disabled = op.value === 'count';
    metric.closest('label').hidden = metric.disabled;
  }
  let delay, pending;
  controls.oninput = e => {
    clearTimeout(delay);
    pending?.abort();
    clear();
    delay = setTimeout(()=>{
      if (id === analysisRequest) controls.requestSubmit();
    },e.target===term ? 500 : 300);
  };
  field.onchange = async () => {
    const selected = field.value;
    term.value = '';
    const list = $('biValues');
    list.replaceChildren();
    if (selected === '-1') return;
    try {
      const response = await queryPanel({body:payload({choices:true})});
      const data = await readResponse(response);
      if (!response.ok || id !== analysisRequest || selected !== field.value) return;
      const fragment = document.createDocumentFragment();
      for (const v of data.choices) fragment.append(new Option('',v));
      list.replaceChildren(fragment);
    } catch { /* A busca por texto continua disponível. */ }
  };
  $('biReset').onclick = () => {
    storeChoice.value = '-1';
    field.value = '-1';
    start.value = end.value = '';
    field.onchange();
    controls.requestSubmit();
  };
  offline.onclick = () => exportReport(offline);
  download.onclick = () => exportReport(download);
  summary.onclick = () => exportReport(summary);
  async function exportReport(button) {
    if (button.disabled) return;
    const brief = button === summary;
    const interactive = button === offline;
    const fields = Array.from(extras.querySelectorAll(':checked'),c=>+c.value);
    const current = seq;
    loading(button,true);
    try {
      const response = await queryPanel({body:payload({interactive,fields,summaryPdf:brief,pdf:button===download,details:$('pdfDetails').checked})});
      if (!response.ok || !response.headers.get('content-type')?.startsWith(interactive?'text/html':'application/pdf')) throw Error();
      const blob = await response.blob();
      if (id !== analysisRequest || current !== seq) return;
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = interactive ? 'fileflow-interativo.html' : brief ? 'fileflow-resumo.pdf' : 'fileflow-painel.pdf';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    } catch {
      if (current === seq && id === analysisRequest) status.textContent = 'Não foi possível gerar o relatório. Tente novamente.';
    } finally {
      if (current === seq && id === analysisRequest) {
        loading(button,false);
      }
    }
  };
  $('biValues').replaceChildren();
  controls.onsubmit = e => {
    e.preventDefault();
    updateDashboard();
    if (e.submitter) showResult();
  };
  async function updateDashboard(question) {
    clearTimeout(delay);
    pending?.abort();
    pending = new AbortController();
    clear();
    const current = seq;
    const body = payload(question ? {question} : {});
    const ask = $('askLocal');
    ask.disabled = !!question;
    ask.textContent = question ? 'Analisando…' : 'Enviar';
    status.textContent = 'Calculando indicadores…';
    try {
      const response = await queryPanel({body,signal:pending.signal});
      const data = await readResponse(response);
      if (current !== seq || id !== analysisRequest) return;
      if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Erro ao calcular o painel.');
      if (data.insight) {
        const info = data.insight;
        group.value = info.group;
        op.value = info.op;
        if (info.op !== 'count') metric.value = info.metric;
        syncMetric();
        if (info.store) {
          storeChoice.value = String(stores.findIndex(s => s.index === info.store.index && s.value === info.store.value));
        }
        if (info.store || info.start) $('chartFilters').open = true;
        if (info.start) {
          start.value = info.start;
          end.value = info.end;
        }
        const scope = [data.period,term.value && 'Contém '+term.value].filter(Boolean).join(' · ');
        say(info.kind === 'explicar' ? [scope,info.text].filter(Boolean).join('\n\n')
          : [info.title,scope,info.text].filter(Boolean).join(' · '));
      }
      result = data;
      offline.disabled = false;
      overview(data.overview);
      const label = op.selectedOptions[0].text + (metric.disabled ? '' : ' de '+metric.selectedOptions[0].text);
      title.textContent = label + ' por ' + group.selectedOptions[0].text;
      metrics($('biMetrics'),[[label,data.total],['Linhas filtradas',data.matched],['Linhas usadas',data.used],['Grupos',data.groups]]);
      status.textContent = data.used ? (data.period ? data.period+' · ' : '')+ (term.value ? field.selectedOptions[0].text+' contém “'+term.value+'” · ' : '')+data.points.length+' de '+data.groups+' grupos exibidos. Indicadores incluem todos os grupos filtrados.' : 'Nenhum valor para esta seleção.';
      draw();
    } catch(err) {
      if (current === seq && id === analysisRequest) {
        status.textContent = err.message;
        if (question) say(err.message);
      }
    } finally {
      if (current === seq && id === analysisRequest) {
        ask.disabled = false;
        ask.textContent = 'Enviar';
      }
    }
  };
  controls.requestSubmit();
}
