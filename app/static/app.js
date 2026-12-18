const form = document.querySelector('#upload');
const message = document.querySelector('#message');
const labels = {queued:'Na fila',processing:'Processando',completed:'Concluído',failed:'Falhou'};
const operations = {analysis:'Análise de dados · Resumo PDF',clean:'Limpeza para Excel',csv_to_xlsx:'CSV para Excel',xlsx_to_csv:'Excel para CSV',xlsx_to_pdf:'Excel para PDF',validate:'Validação'};
document.querySelector('#file').addEventListener('change', e => {
  document.querySelector('#file-name').textContent = e.target.files[0]?.name || 'CSV, XLSX ou XLSM';
});
function element(tag, text, className) {
  const node = document.createElement(tag); node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function refresh() {
  try {
    const response = await fetch('/api/jobs');
    if (response.status === 401) return location.reload();
    if (!response.ok) throw new Error('Não foi possível consultar os processamentos.');
    const all = await readResponse(response);
    drawFolders(all);
    if (active === undefined) return;
    const jobs = all.filter(j => active === null || active === j.folder);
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
      const original = element('a','Original');
      original.href = '/api/jobs/' + job.id + '/original';
      const move = document.createElement('select');
      move.setAttribute('aria-label','Mover ' + job.filename);
      fill(move, job.folder);
      move.onchange = async () => {
        try {
          await post('/api/jobs/' + job.id + '/move', new URLSearchParams({folder:move.value}));
          feedback.textContent = 'Arquivo movido para ' + (move.value || 'Sem pasta');
          await refresh();
        } catch(e) { feedback.textContent = e.message; move.value = job.folder; }
      };
      info.append(element('small','Mover para'),move);
      const inspect = element('button','Analisar','secondary');
      inspect.onclick = () => {
        location.hash = 'analise';
        analyzeSaved(job);
      };
      card.append(original, inspect);
      container.append(card);
    }
  } catch (error) { message.textContent = error.message; }
}
form.addEventListener('submit', async event => {
  event.preventDefault(); const button = document.querySelector('#submit'); button.disabled = true;
  message.textContent = 'Enviando arquivo…';
  try {
    const file = document.querySelector('#file').files[0];
    const payload = new FormData(form);
    const choices = [...sample.querySelectorAll('.choices input:checked')];
    if (sample.querySelector('.choices')) {
      if (!choices.length) throw Error('Selecione pelo menos uma coluna.');
      payload.set('columns', choices.map(c => c.value).join(','));
    }
    const progress = $('conversionProgress');
    progress.removeAttribute('value');
    progress.hidden = false;
    const response = await uploadFile('/api/jobs', payload, progress, message, () => true, 'Preparando a conversão…');
    const result = await readResponse(response);
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Confira os campos do formulário.');
    choose(null, true);
    message.textContent = 'Arquivo recebido em '+(payload.get('folder') || 'Sem pasta')+'. Acompanhe o resultado abaixo.'; await refresh();
  } catch (error) { message.textContent = error.message; }
  finally { $('conversionProgress').hidden = true; button.disabled = false; }
});
document.querySelector('#refresh').addEventListener('click',refresh);


const sample = document.querySelector('#sample');
const preview = document.querySelector('#preview');
const {operation, separator, sheet, file} = form.elements;
let revision = 0;

function configure(eventSourceIsNewFile = false) {
  revision++;
  sample.hidden = true;
  sample.replaceChildren();
  const pdf = operation.value === 'xlsx_to_pdf';
  preview.textContent = pdf ? 'Pré-visualizar dados e escolher colunas' : 'Pré-visualizar dados';
  document.querySelector('#pdfHeader').hidden = !pdf;
  document.querySelector('#hint').textContent = pdf ?
    'Prévia e PDF usam os valores salvos pelo Excel. Fórmulas sem resultado salvo ficam em branco. Macros não são executadas.' :
    'CSV em UTF-8. Fórmulas são lidas como texto. Macros não são executadas.';
  message.textContent = '';
  const excel = file.files[0]?.name.toLowerCase().match(/\.xls[xm]$/);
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

let previousOperation = operation.value;
operation.addEventListener('change', () => {
  if (operation.value !== 'analysis') {
    previousOperation = operation.value;
    return;
  }
  operation.value = previousOperation;
  const target = document.getElementById('analyzeForm').elements;
  if (file.files.length) {
    target.file.files = file.files;
    target.file.dispatchEvent(new Event('change'));
    target.sheet.value = sheet.value || '0';
    target.separator.value = separator.value;
    target.header.value = previousOperation === 'xlsx_to_pdf' ? form.elements.header.value : '0';
  }
  location.hash = 'analise';
});

form.addEventListener('input', e => {
  if (e.target === operation && operation.value === 'analysis') return;
  if (e.target.id === 'destination') return;
  if (e.target === file) sheet.value = 0;
  configure(e.target === file);
});
configure();
preview.onclick = async () => {
  if (!form.reportValidity()) return;
  if (sample.querySelector('.choices')) {
    sample.scrollIntoView({behavior:'smooth'});
    return;
  }
  const current = revision;
  preview.disabled = true;
  document.querySelector('#submit').disabled = true;
  sample.hidden = false;
  sample.replaceChildren(element('p','Lendo arquivo…'));
  try {
    const response = await fetch('/api/preview',{method:'POST',body:new FormData(form)});
    const data = await readResponse(response);
    if (current !== revision) return;
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Confira as opções.');
    const m = data.metrics;
    const names = {';':'ponto e vírgula', ',':'vírgula', '|':'barra vertical', '\t':'tabulação'};
    sample.replaceChildren(element('strong','Prévia · ' + data.rows.length + ' de ' + m.rows + ' linhas'));
    if (operation.value === 'xlsx_to_pdf') {
      sample.append(element('p','Títulos na linha ' + m.header_row + ' · ' + m.columns + ' colunas · Valores salvos no Excel'));
    }
    if (!separator.disabled) sample.append(element('p','Separador usado — ' + names[m.separator]));
    if (operation.value === 'clean') sample.append(element('p',summary(m)));
    if (m.columns === 1) sample.append(element('p','Uma coluna encontrada. Confira o separador.'));
    const box = element('div','','scroll');
    const table = document.createElement('table');
    [data.headers,...data.rows].forEach((row,i) => {
      const line = table.insertRow();
      if (operation.value === 'xlsx_to_pdf') line.append(element(i ? 'td':'th',i ? m.header_row+i : 'Linha'));
      row.forEach(v => line.append(element(i ? 'td':'th', v)));
    });
    box.append(table);
    sample.append(box);
    if (operation.value === 'xlsx_to_pdf') columnPicker(data.headers, table, box);
  } catch(error) {
    if (current === revision) sample.replaceChildren(element('p',error.message,'error'));
  } finally { preview.disabled = false; document.querySelector('#submit').disabled = false; }
};

async function readResponse(response) {
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw Error('O servidor não conseguiu concluir a operação. Tente novamente. Código ' + response.status);
  }
  return response.json();
}
const $ = id => document.getElementById(id);
const feedback = $('feedback'), destination = $('destination');
let active = null, folders = [];

function fill(select, current) {
  select.replaceChildren(new Option('Sem pasta', ''));
  for (const name of folders) select.add(new Option(name, name));
  select.value = current;
  if (select === destination) {
    select.dataset.previous = select.value;
    const create = new Option('+ Criar nova pasta', '');
    create.dataset.create = 'yes';
    select.add(create);
  }
}

destination.onchange = () => {
  if (!destination.selectedOptions[0]?.dataset.create) {
    destination.dataset.previous = destination.value;
    return;
  }
  destination.value = destination.dataset.previous || '';
  folderDialog('');
};

function folderDialog(current) {
  const dialog = $('renameDialog');
  const editor = $('renameForm');
  dialog.dataset.current = current;
  $('renameTitle').textContent = current ? 'Renomear pasta' : 'Criar nova pasta';
  editor.querySelector('button').textContent = current ? 'Salvar nome' : 'Criar pasta';
  $('renameError').textContent = '';
  editor.elements.name.value = current;
  dialog.showModal();
  editor.elements.name.select();
}

async function post(url, body) {
  const response = await fetch(url, {method:'POST', body});
  const data = await readResponse(response);
  if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Confira os campos.');
  return data;
}

function choose(value, preserve = false) {
  active = value;
  document.querySelector('.history').hidden = value === undefined;
  $('jobs').replaceChildren();
  if (value !== undefined) $('jobs').append(element('p','Carregando arquivos…'));
  fill(destination, preserve ? destination.value : value || '');
}

function drawFolders(all) {
  const nav = $('folders');
  nav.replaceChildren();
  const groups = new Map([[null, all]]);
  for (const name of ['', ...folders]) groups.set(name, []);
  for (const job of all) groups.get(job.folder || '')?.push(job);
  for (const [name, files] of groups) {
    const button = element('button', '', 'folderCard');
    button.setAttribute('aria-pressed', String(name === active));
    const types = new Map();
    for (const file of files) {
      const ext = file.filename.match(/[.]([a-z0-9]+)$/i)?.[1].toUpperCase() || 'Outro';
      types.set(ext, (types.get(ext) || 0) + 1);
    }
    const top = element('span','','folderTop');
    top.append(element('i',''), element('span',files.length + (files.length === 1 ? ' arquivo' : ' arquivos')));
    const tags = element('span',files.length ? '' : 'Pasta vazia','tags');
    for (const [type,count] of types) tags.append(element('small',type + ' · ' + count));
    button.append(top, element('strong', name === null ? 'Todos os arquivos' : name || 'Sem pasta'), tags);
    button.onclick = () => {
      choose(active === name ? undefined : name);
      drawFolders(all);
      if (active !== undefined) refresh();
    };
    const tile = element('div', '', 'folderTile');
    tile.append(button);
    if (name) {
      const edit = element('button', '✎', 'renameFolder');
      edit.title = 'Renomear pasta';
      edit.setAttribute('aria-label', 'Renomear pasta ' + name);
      edit.onclick = () => folderDialog(name);
      tile.append(edit);
    }
    nav.append(tile);
  }
}

function showName(name) {
  $('account').textContent = name;
  const picture = $('initials').querySelector('img');
  $('initials').textContent = name.split(/[. @]+/).filter(Boolean).slice(0,2).map(w => w[0]).join('').toUpperCase();
  if (picture) $('initials').prepend(picture);
}
function setEdit(open) {
  $('editProfile').hidden = !open;
  $('editToggle').setAttribute('aria-expanded',String(open));
  $('editToggle').textContent = open ? 'Fechar edição' : 'Editar perfil';
  if (!open) $('emailForm').elements.password.value = '';
}
$('editToggle').onclick = () => setEdit($('editProfile').hidden);

async function start(profile) {
  if (!profile) {
    $('notice').textContent = 'Abrindo seu perfil…';
    const response = await fetch('/api/profile');
    if (!response.ok) throw Error('Não foi possível abrir o perfil. Entre novamente.');
    profile = await readResponse(response);
  }
  $('notice').textContent = '';
  folders = profile.folders;
  fill(destination, destination.value);
  showPhoto(profile.avatar);


  $('identity').textContent = (profile.provider === 'local' ? 'Conta local' : 'Login via ' + profile.provider) +
    (profile.email ? ' · ' + profile.email + (profile.verified ? ' · E-mail confirmado' : ' · Confirmação pendente') : '');
  $('handle').textContent = profile.handle ? '@' + profile.handle : '';
  if (profile.linked?.includes('google')) $('identity').textContent += ' · Google vinculado';
  const fields = $('emailForm').elements;
  $('nameForm').elements.display_name.defaultValue = profile.username;
  fields.email.defaultValue = profile.email || '';

  $('localFields').hidden = profile.provider !== 'local';
  const confirmed = profile.provider === 'local' && profile.verified;
  $('confirmedAddress').hidden = !confirmed;
  $('emailForm').hidden = confirmed;
  $('changeAddress').onclick = () => {
    $('emailForm').hidden = false;
    $('confirmedAddress').hidden = true;
    fields.email.focus();
  };
  $('emailForm').onreset = () => {
    $('confirmedAddress').hidden = !confirmed;
    $('emailForm').hidden = confirmed;
    setEdit(false);
    $('editError').textContent = '';
  };
  route();
  $('auth').reset();
  $('auth').elements.password.value = '';
  $('access').hidden = true;
  $('analysisLink').hidden = false;
  $('profileLink').hidden = false;
  document.querySelector('main').hidden = false;
  showName(profile.username);
  await refresh();
}
for (const input of document.querySelectorAll('input[type=password]')) {
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'passwordToggle';
  const label = input.closest('label');
  input.id ||= input.form.id + 'Password';
  label.htmlFor = input.id;
  const wrap = element('div', '', 'passwordField');
  label.after(wrap);
  wrap.append(input, toggle);
  toggle.setAttribute('aria-controls', input.id);
  toggle.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><g class="eyeShape"><path d="M2 12Q12 -3 22 12Q12 27 2 12Z"/><circle cx="12" cy="12" r="3.3"/></g><path class="eyeSlash" d="M3 3L21 21"/></svg>';
  const setVisible = visible => {
    input.type = visible ? 'text' : 'password';
    toggle.title = visible ? 'Ocultar senha' : 'Mostrar senha';
    toggle.setAttribute('aria-label', toggle.title);
    toggle.setAttribute('aria-pressed', String(visible));
  };
  setVisible(false);
  toggle.onclick = () => setVisible(input.type === 'password');
  toggle.onmousedown = event => event.preventDefault();
  if (input.form.id === 'auth') $('authMode').addEventListener('click', () => setVisible(false));
  if (input.form.id === 'emailForm') $('editToggle').addEventListener('click', () => setVisible(false));
  input.form.addEventListener('reset', () => setVisible(false));
  input.form.addEventListener('submit', () => setVisible(false));
  document.addEventListener('visibilitychange', () => { if (document.hidden) setVisible(false); });
}
$('authMode').onclick = () => {
  const register = $('confirmBox').hidden;
  $('confirmBox').hidden = !register;
  $('repeatPassword').required = register;
  $('repeatPassword').value = '';
  $('authSubmit').value = register ? 'register' : 'login';
  $('authSubmit').textContent = register ? 'Criar conta' : 'Entrar';
  $('authMode').textContent = register ? 'Voltar ao login' : 'Criar conta';
  const pass = $('auth').elements.password;
  pass.value = '';
  pass.autocomplete = register ? 'new-password' : 'current-password';
  $('notice').textContent = '';
  pass.focus();
};
$('auth').onsubmit = async e => {
  e.preventDefault();
  try {
    const action = $('authSubmit').value;
    if (action === 'register' && $('repeatPassword').value !== e.target.elements.password.value)
      throw Error('As senhas não coincidem.');
    $('authMode').disabled = $('authSubmit').disabled = true;
    $('notice').textContent = action === 'login' ? 'Entrando…' : 'Criando conta…';
    await submitAccount('/api/' + action,new FormData(e.target));
  } catch(err) { $('notice').textContent = err.message; }
  finally { $('authMode').disabled = $('authSubmit').disabled = false; }
};
$('logout').onclick = async () => { await post('/api/logout'); location.reload(); };
$('newfolder').onsubmit = async e => {
  e.preventDefault();
  try {
    const {name} = await post('/api/folders',new FormData(e.target));
    folders.push(name);
    choose(name);
    e.target.reset();
    feedback.textContent = 'Pasta criada. Os próximos arquivos serão salvos aqui.';
    await refresh();
  } catch(err) { feedback.textContent = err.message; }
};
async function initializeAccess() {
  const mode = new URLSearchParams(location.search).get('login');
  // A previous cookie on its own must never open an account on page load.
  const key = 'fileflow.oauth.started';
  const intent = Number(sessionStorage.getItem(key));
  sessionStorage.removeItem(key);
  if (mode) history.replaceState(null, '', '/' + location.hash);
  if (mode === 'failed') $('notice').textContent = 'Login cancelado ou indisponível. Tente novamente.';
  if (mode === 'complete' || mode === 'link') {
    const elapsed = Date.now() - intent;
    if (!intent || elapsed < 0 || elapsed > 600000) {
      $('notice').textContent = 'Inicie o login novamente nesta aba.';
      return;
    }
    if (mode === 'complete') return start();
  }
  if (mode === 'link') {
    const info = await readResponse(await fetch('/auth/link'));
    if (info.email) {
      $('linkText').textContent = 'Já existe uma conta com o endereço ' + info.email + '.';
      $('linkDialog').showModal();
      $('linkForm').onsubmit = async event => {
        event.preventDefault();
        try {
          await post('/auth/link', new FormData(event.target));
          $('linkDialog').close();
          event.target.reset();
          history.replaceState(null, '', '/#perfil');
          await start();
        } catch (error) {
          event.target.reset();
          $('linkError').textContent = error.message;
        }
      };
      return;
    }
  }
  if (mode === 'conflict') $('notice').textContent = 'E-mail já cadastrado. Use o método de acesso original.';
}
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
initializeAccess().catch(err => $('notice').textContent = err.message);
setInterval(() => {
  if ($('analysis').hidden && !document.querySelector('main').hidden && !document.querySelector('#jobs select:focus') &&
      [...document.querySelectorAll('.status')].some(el => ['Na fila','Processando'].includes(el.textContent))) refresh();
},3000);

function columnPicker(headers, table, box) {
  const panel = element('fieldset', '');
  const count = element('legend', '');
  const list = element('div', '', 'choices');
  const search = document.createElement('input');
  search.type = 'search';
  search.placeholder = 'Buscar coluna';
  search.setAttribute('aria-label', search.placeholder);
  panel.append(count, search);
  const checks = headers.map((name, i) => {
    const label = element('label', '');
    const check = document.createElement('input');
    check.type = 'checkbox';
    check.checked = true;
    check.value = i + 1;
    label.append(check, ' ' + (i+1) + '. ' + name);
    list.append(label);
    return check;
  });
  function update() {
    const n = checks.filter(c => c.checked).length;
    count.textContent = 'Colunas do PDF · ' + n + ' de ' + checks.length;
    for (const row of table.rows) {
      checks.forEach((c,i) => row.cells[i+1].hidden = !c.checked);
    }
    box.hidden = !n;
    exportButton.disabled = !n;
  }
  for (const [name, value] of [['Marcar todas', true], ['Desmarcar todas', false]]) {
    const btn = element('button', name, 'secondary');
    btn.type = 'button';
    btn.onclick = () => { checks.forEach(c => c.checked = value); update(); };
    panel.append(btn);
  }
  search.oninput = () => {
    for (const label of list.children)
      label.hidden = !label.textContent.toLowerCase().includes(search.value.toLowerCase());
  };
  list.onchange = update;
  panel.append(list);
  box.before(panel);
  const exportButton = element('button','Gerar PDF com a seleção');
  exportButton.onclick = () => {
    if (!document.querySelector('#submit').disabled) {
      form.requestSubmit();
      message.scrollIntoView({block:'center'});
    }
  };
  box.after(exportButton);
  update();
}

function route() {
  const profileView = location.hash === '#perfil';
  const analysisView = location.hash === '#analise';
  $('analysis').hidden = !analysisView;
  syncBot();
  $('profile').hidden = !profileView;
  document.querySelector('.layout').hidden = profileView || analysisView;
  if (analysisView) {
    const select = $('analysisFolder');
    fill(select, destination.value);
    select.options[0].text = 'Somente analisar (temporário)';
    document.querySelector('.history').hidden = true;
    window.scrollTo(0,0);
    return;
  }
  choose(profileView ? undefined : null, true);
  if ($('access').hidden) refresh();
  window.scrollTo(0,0);
}
window.addEventListener('hashchange', route);
$('nameForm').onsubmit = async e => {
  e.preventDefault();
  const input = e.target.elements.display_name;
  try {
    await post('/api/profile/email',new FormData(e.target));
    showName(input.value.trim());
    $('nameStatus').textContent = 'Nome atualizado.';
  } catch(err) { $('nameStatus').textContent = err.message; }
};
$('emailForm').onsubmit = async e => {
  e.preventDefault();
  $('saveEmail').disabled = true;
  $('editError').textContent = 'Enviando código…';
  try {
    await submitAccount('/api/profile/email',new FormData(e.target));
    $('editError').textContent = '';
  } catch(err) { $('editError').textContent = err.message; }
  finally { $('saveEmail').disabled = false; }
};

fetch('/auth/providers').then(r => r.json()).then(enabled => {
  for (const name of ['google','microsoft']) {
    $(name).disabled = !enabled.includes(name);
    $(name).onclick = () => {
      sessionStorage.setItem('fileflow.oauth.started', String(Date.now()));
      location.assign('/auth/' + name);
    };
  }
  if (enabled.length < 2) $('providerStatus').textContent = 'As opções desativadas aguardam configuração do provedor.';
});

let pendingRequest;
const dialog = $('verifyDialog');
async function submitAccount(url, data) {
  const response = await post(url, data);
  if (!response.pending) {
    if (dialog.open) dialog.close();
    pendingRequest = null;
    $('verifyForm').reset();
    $('emailForm').elements.password.value = '';
    if (url === '/api/profile/email') setEdit(false);
    return start(response.profile);
  }
  $('notice').textContent = '';
  pendingRequest = {url, data};
  $('verifyForm').reset();
  $('sentTo').textContent = 'Enviamos um código para ' + response.email;
  $('verifyError').textContent = '';
  if (!dialog.open) dialog.showModal();
}
$('verifyForm').onsubmit = async event => {
  event.preventDefault();
  const {url, data} = pendingRequest;
  data.set('code', event.target.elements.code.value);
  try { await submitAccount(url, data); }
  catch (error) { $('verifyError').textContent = error.message; }
};
$('resend').onclick = async () => {
  const {url, data} = pendingRequest;
  data.delete('code');
  try { await submitAccount(url, data); }
  catch (error) { $('verifyError').textContent = error.message; }
};
$('cancelCode').onclick = () => dialog.close();
dialog.onclose = () => { pendingRequest = null; $('emailForm').elements.password.value = ''; };


$('cancelRename').onclick = () => $('renameDialog').close();
$('renameForm').onsubmit = async event => {
  event.preventDefault();
  const dialog = $('renameDialog');
  const current = dialog.dataset.current;
  const data = new FormData(event.target);
  data.set('current', current);
  const submit = event.target.querySelector('button');
  submit.disabled = true;
  try {
    const {name} = await post(current ? '/api/folders/rename' : '/api/folders', data);
    if (current) {
      folders = folders.map(f => f === current ? name : f);
      if (active === current) active = name;
      fill(destination, destination.value === current ? name : destination.value);
      feedback.textContent = 'Pasta renomeada para ' + name + '.';
    } else {
      folders.push(name);
      fill(destination, name);
    }
    dialog.close();
    await refresh();
  } catch (err) { $('renameError').textContent = err.message; }
  finally { submit.disabled = false; }
};

function showPhoto(url) {
  $('removePhoto').hidden = !url;
  for (const target of [$('initials'), $('profileLink')]) {
    target.querySelector('img')?.remove();
    target.classList.toggle('withPhoto', !!url);
    if (url) {
      const img = document.createElement('img');
      img.alt = '';
      img.src = url;
      target.prepend(img);
    }
  }
}
async function savePhoto(file) {
  const input = $('photo');
  input.disabled = $('removePhoto').disabled = true;
  $('photoStatus').textContent = 'Salvando…';
  try {
    const data = new FormData();
    if (file) data.append('photo', file);
    const response = await fetch('/api/profile/avatar', file ? {method:'POST',body:data} : {method:'DELETE'});
    const result = await readResponse(response);
    if (!response.ok) throw Error(result.detail || 'Não foi possível atualizar a foto.');
    showPhoto(result.avatar);
    $('photoStatus').textContent = file ? 'Foto atualizada.' : 'Foto removida.';
  } catch(err) { $('photoStatus').textContent = err.message; }
  finally { input.value = ''; input.disabled = $('removePhoto').disabled = false; }
}
$('photo').onchange = e => { if (e.target.files.length) savePhoto(e.target.files[0]); };
$('removePhoto').onclick = () => savePhoto(null);

function theme(dark) {
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('theme').textContent = dark ? '☀ Modo claro' : '☾ Modo noturno';
  $('theme').setAttribute('aria-label', $('theme').textContent.slice(2));
}
theme(document.documentElement.dataset.theme === 'dark');
$('theme').onclick = () => {
  theme(document.documentElement.dataset.theme !== 'dark');
  try { localStorage.setItem('fileflow.theme',document.documentElement.dataset.theme); } catch {}
};
