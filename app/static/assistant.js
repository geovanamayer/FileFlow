// One conversation, tied to the last successfully analysed file.
let botReport = null;
let botBusy = false;

function botInput() {
  return $('analysis').hidden ? $('file') : $('analyzeForm').elements.file;
}

function syncBot() {
  const profile = location.hash === '#perfil';
  $('botLauncher').hidden = profile;
  if (profile) closeAssistant(false);
  const chosen = botInput().files[0];
  const ready = !!botReport && !$('report').hidden &&
    (!$('analysis').hidden || !chosen || chosen === botReport.file);
  $('botContext').textContent = ready ? botReport.name : chosen?.name || 'CSV · XLSX · XLSM';
  $('botIntro').hidden = ready;
  $('botConversation').hidden = !ready;
  $('botRead').disabled = botBusy;
  $('botRead').textContent = botBusy ? 'Analisando…' : chosen ? 'Analisar para conversar' : 'Escolher arquivo';
  $('botTip').textContent = botBusy ? 'Lendo a planilha e preparando os indicadores…' : chosen
    ? 'Vou analisar o arquivo selecionado sem salvar uma cópia na pasta.'
    : 'Escolha uma planilha para consultar totais, comparar lojas ou criar gráficos.';
}

function closeAssistant(focus = true) {
  $('biChat').hidden = true;
  $('botLauncher').setAttribute('aria-expanded','false');
  if (focus) $('botLauncher').focus();
}

function openPanel(chart = false) {
  closeAssistant(false);
  if ($('analysis').hidden) location.hash = 'analise';
  const scroll = () => {
    const target = chart ? $('chartTitle') : $('bi');
    target.focus({preventScroll:true});
    target.scrollIntoView({block:'start'});
  };
  if ($('analysis').hidden) window.addEventListener('hashchange', scroll, {once:true});
  else scroll();
}

document.addEventListener('DOMContentLoaded', () => {
  $('botLauncher').onclick = () => {
    if (!$('biChat').hidden) return closeAssistant();
    syncBot();
    $('biChat').hidden = false;
    $('botLauncher').setAttribute('aria-expanded','true');
    ($('botConversation').hidden ? $('closeBot') : $('askChart').elements[0]).focus();
    $('messages').scrollTop = $('messages').scrollHeight;
  };
  $('closeBot').onclick = () => closeAssistant();
  $('botPanel').onclick = () => openPanel();
  $('hideChart').onclick = () => {
    $('customResult').hidden = $('hideChart').hidden = true;
    $('showChart').focus();
  };
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !$('biChat').hidden) closeAssistant();
  });
  $('file').addEventListener('change', syncBot);
  $('botRead').onclick = async () => {
    const input = botInput();
    const selected = input.files[0];
    if (!selected) return input.click();
    const target = $('analyzeForm').elements;
    if (input !== target.file) {
      target.file.files = input.files;
      target.file.dispatchEvent(new Event('change'));
      target.sheet.value = $('sheet').value || '0';
      target.separator.value = $('separator').value;
      target.header.value = $('operation').value === 'xlsx_to_pdf' ? $('upload').elements.header.value : '0';
    }
    const body = new FormData($('analyzeForm'));
    body.delete('folder');
    await runAnalysis('/api/analysis',selected.name,body);
    if (!botBusy && $('report').hidden) $('botTip').textContent = $('analysisStatus').textContent;
  };
});

// Prepare the converter but leave the destination and final submission to the user.
function prepareFromChat(text, say) {
  if (!/^(?:converter|converta|transformar|transforme|exportar|exporte)\b/.test(text)) return false;
  const source = botReport?.file;
  if (!source) {
    say('Para converter um arquivo salvo, baixe o original e selecione-o no conversor.');
    return true;
  }
  const csv = /\.csv$/i.test(source.name);
  const format = text.split(' ').pop();
  const target = csv ? {excel:'csv_to_xlsx',xlsx:'csv_to_xlsx'}[format]
                     : {csv:'xlsx_to_csv',pdf:'xlsx_to_pdf'}[format];
  if (typeof target !== 'string') {
    say(csv ? 'Para este CSV, peça “Converter para Excel”.' : 'Para esta planilha, peça “Converter para CSV” ou “Converter para PDF”.');
    return true;
  }
  const input = $('file');
  const fields = $('analyzeForm').elements;
  if (input.files[0] && input.files[0] !== source) {
    say('Há outro arquivo no conversor. Selecione a planilha desejada nele antes de continuar.');
    return true;
  }
  if (!input.files.length) {
    input.files = fields.file.files;
    input.dispatchEvent(new Event('change'));
  }
  $('operation').value = target;
  $('operation').dispatchEvent(new Event('input', {bubbles:true}));
  $('operation').dispatchEvent(new Event('change'));
  $('sheet').value = fields.sheet.value;
  if (csv) $('separator').value = fields.separator.value;
  if (target === 'xlsx_to_pdf') $('upload').elements.header.value = fields.header.value;
  $('message').textContent = 'Confira a pasta e as opções. Clique em Processar arquivo para concluir.';
  say('Conversão preparada. Confira as opções no conversor.');
  closeAssistant(false);
  location.hash = 'inicio';
  $('operation').focus();
  return true;
}
