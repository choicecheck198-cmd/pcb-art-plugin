const fileInput = document.querySelector('#file');
const mask = document.querySelector('#mask');
const removeBackground = document.querySelector('#remove-background');
const styleAnime = document.querySelector('#styleanime');
const replaceOutline = document.querySelector('#replace-outline');
const outlineOptions = document.querySelector('#outline-options');
const target = document.querySelector('#target');
const refresh = document.querySelector('#refresh');
const write = document.querySelector('#write');
const boardStatus = document.querySelector('#board-status');
const status = document.querySelector('#status');
const results = document.querySelector('#results');
const objectUrls = [];
let pending;
let token;
let boards = [];
let imported = false;
let retryPending = false;
let lastTarget;
let restoredSource;
const details = document.getElementById('error-details');

function showError(error) {
  details.hidden = false;
  document.getElementById('reason').textContent = error.message;
  document.getElementById('steps').textContent = error.steps ||
    '检查本地服务和 EDA 的写入状态，确认未写入后点击「刷新目标」再试。';
}

function showPreview(result) {
  for (const id of ['original','regions','matched']) document.getElementById(id).src = result[id];
  removeBackground.checked = Boolean(result.geometry.outlineMm);
  styleAnime.checked = result.report.face_parsing?.status !== 'disabled';
  for (const id of ['regions','matched']) {
    document.getElementById(id).classList.toggle('cutout', removeBackground.checked);
  }
  const palette = result.report.palette;
  const title = `${palette.version} 色卡匹配`;
  document.getElementById('matched-caption').textContent = removeBackground.checked
    ? title + '与板框预览' : title;
  if (result.outlined) document.getElementById('matched').src = result.outlined;
  document.querySelector('#matched-download').href = result.matched;
  setDownload('report-download', result.report);
  setDownload('geometry-download', result.geometry);
  mask.value = palette.key;
  status.textContent = `${palette.name}阻焊 ${palette.version} · ${result.report.merged_regions} 个区域 · ${palette.distinct_colors} 种匹配色 · 平均 ΔE₀₀ ${palette.mean_delta_e.toFixed(2)}`;
  if (result.report.character) status.textContent += ` · 人物板框 ${result.report.character.vertices} 个顶点`;
  if (result.report.face_parsing?.status === 'missing_weights') {
    status.textContent += ' · 未找到作者权重 models/pretrained_anime_parsing.pth，已使用普通分区。';
  } else if (result.report.face_parsing?.status === 'active') {
    status.textContent += ' · 已按 StyleAnime 部件分区';
  }
  token = result.token;
  sessionStorage.setItem('pcb-preview', token);
  results.hidden = false;
  imported = Boolean(result.board);
  retryPending = Boolean(result.failure || result.busy);
  details.hidden = true;
  if (result.board) {
    boardStatus.textContent = `已导入并保存 ${result.board.project} / ${result.board.pcb}`;
    write.textContent = '已导入';
  } else if (result.failure) {
    showError({message:result.failure.error, steps:result.failure.steps});
  } else if (result.busy) {
    boardStatus.textContent = '这份预览正在写入，请稍后刷新页面查看进度。';
  }
}

function setDownload(id, payload) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], {type:'application/json'}));
  objectUrls.push(url);
  document.getElementById(id).href = url;
}

async function analyzeFile() {
  if (fileInput.disabled) return;
  pending?.abort();
  token = null;
  sessionStorage.removeItem('pcb-preview');
  lastTarget = null;
  write.textContent = '一键导入当前 PCB';
  boardStatus.textContent = '';
  write.disabled = true;
  for (const url of objectUrls.splice(0)) URL.revokeObjectURL(url);
  results.hidden = true;
  const file = fileInput.files[0] || restoredSource;
  if (!file) {
    status.textContent = '请选择一张图片。';
    return;
  }
  if (file.size > 12*1024*1024) {
    status.textContent = '图片超过 12 MB。';
    return;
  }
  const request = new AbortController();
  pending = request;
  status.textContent = styleAnime.checked ? '正在解析面部部件、分区并匹配色卡…' : '正在分区并匹配色卡…';
  try {
    const query = new URLSearchParams({
      mask:mask.value, background:removeBackground.checked ? '1' : '0',
      styleanime:styleAnime.checked ? '1' : '0',
    });
    const response = await fetch('/analyze?' + query, {
      method:'POST', headers:{'Content-Type':'application/octet-stream'}, body:file, signal:request.signal,
    });
    const result = await readApiResponse(response);
    if (!response.ok) throw new Error(result.error || '图片分析失败。');
    if (pending !== request) return;
    showPreview(result);
    await refreshTargets();
  } catch (error) {
    if (!request.signal.aborted) {
      status.textContent = error.message;
    }
  }
}

async function readApiResponse(response) {
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error(`工作台返回了非预期内容（HTTP ${response.status}），请刷新页面后重试，若仍失败请重启工作台。`);
  }
  return response.json();
}

async function requestEDA(path, body, signal) {
  const response = await fetch(path, {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body), signal,
  });
  const data = await readApiResponse(response);
  if (!response.ok) throw Object.assign(new Error(data.error), {steps:data.steps});
  return data;
}

function updateWriteButton() {
  const board = boards[target.value];
  const needsReplace = removeBackground.checked && board?.outlineId && !imported;
  outlineOptions.hidden = !needsReplace;
  write.disabled = !token || imported || retryPending || !board || refresh.disabled ||
    (needsReplace && !replaceOutline.checked);
}

async function refreshTargets(manual = false) {
  const request = pending;
  const previous = boards[target.value] || lastTarget;
  replaceOutline.checked = false;
  boards = [];
  refresh.disabled = true;
  write.disabled = true;
  target.replaceChildren(new Option('正在读取当前 PCB…', ''));
  if (!imported) boardStatus.textContent = '';
  try {
    const result = await requestEDA('/targets', {}, request.signal);
    if (request !== pending) return;
    boards = result.targets;
    target.replaceChildren(new Option(boards.length ? '请选择目标 PCB' : '请在 EDA 中打开 PCB', ''));
    boards.forEach((board, index) => target.add(new Option(`${board.project} / ${board.name}`, index)));
    const index = boards.findIndex(b => b.session === previous?.session && b.tab === previous?.tab);
    if (index >= 0) target.value = String(index);
    else if (boards.length === 1) target.value = '0';
    if (!boards.length && !imported) boardStatus.textContent = '打开 PCB 标签后点击「刷新目标」。';
    if (manual && boards.length && retryPending) {
      const current = await requestEDA('/preview', {token}, request.signal);
      if (pending !== request) return;
      imported = Boolean(current.board);
      retryPending = Boolean(current.busy);
      if (imported) {
        details.hidden = true;
        write.textContent = '已导入';
        boardStatus.textContent = `已导入并保存 ${current.board.project} / ${current.board.pcb}`;
      } else if (!retryPending) {
        boardStatus.textContent = '目标已刷新，确认修正后可再次导入。';
      }
    }
  } catch (error) {
    if (request !== pending) return;
    target.replaceChildren(new Option('未读取到 PCB', ''));
    showError(error);
  } finally {
    if (request === pending) {
      refresh.disabled = false;
      updateWriteButton();
    }
  }
}

async function importBoard() {
  if (write.disabled || !token) return;
  const controls = [fileInput, mask, target, refresh, write, removeBackground, styleAnime, replaceOutline];
  controls.forEach(control => control.disabled = true);
  lastTarget = boards[target.value];
  details.hidden = true;
  boardStatus.textContent = '正在写入并保存当前 PCB…';
  try {
    const board = await requestEDA('/import', {token, target:lastTarget, replaceOutline:replaceOutline.checked});
    imported = true;
    write.textContent = '已导入';
    boardStatus.textContent = `已导入并保存 ${board.project} / ${board.pcb}`;
  } catch (error) {
    retryPending = true;
    boardStatus.textContent = '导入未完成';
    showError(error);
  } finally {
    controls.forEach(control => control.disabled = false);
    updateWriteButton();
  }
}

fileInput.addEventListener('change', () => {
  restoredSource = null;
  analyzeFile();
});
mask.addEventListener('change', analyzeFile);
removeBackground.addEventListener('change', analyzeFile);
styleAnime.addEventListener('change', analyzeFile);
replaceOutline.addEventListener('change', updateWriteButton);
target.addEventListener('change', () => {
  replaceOutline.checked = false;
  updateWriteButton();
});
refresh.addEventListener('click', () => refreshTargets(true));
write.addEventListener('click', importBoard);

async function restorePreview() {
  const saved = sessionStorage.getItem('pcb-preview');
  if (!saved) return;
  const request = new AbortController();
  pending = request;
  try {
    const result = await requestEDA('/preview', {token:saved}, request.signal);
    if (pending !== request) return;
    restoredSource = await (await fetch(result.original, {signal:request.signal})).blob();
    if (pending !== request) return;
    showPreview(result);
    await refreshTargets(true);
  } catch (error) {
    if (pending !== request) return;
    sessionStorage.removeItem('pcb-preview');
    status.textContent = `${error.message} ${error.steps || '请重新选择图片。'}`;
  }
}
restorePreview();
