const fileInput = document.querySelector('#file');
const mask = document.querySelector('#mask');
const autoWrite = document.querySelector('#auto-write');
const status = document.querySelector('#status');
const results = document.querySelector('#results');
const objectUrls = [];
let pending;

function setDownload(id, payload) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], {type:'application/json'}));
  objectUrls.push(url);
  document.getElementById(id).href = url;
}

async function analyzeFile(imported) {
  if (fileInput.disabled) return;
  pending?.abort();
  for (const url of objectUrls.splice(0)) URL.revokeObjectURL(url);
  results.hidden = true;
  const file = fileInput.files[0];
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
  const write = imported && autoWrite.checked;
  const controls = [fileInput, mask, autoWrite];
  if (write) controls.forEach(control => control.disabled = true);
  status.textContent = write ? '正在分区、匹配色卡并写入 EDA，请等待工程打开…' : '正在生成预览…';
  try {
    const query = new URLSearchParams({mask:mask.value, write:write ? '1' : '0'});
    const response = await fetch('/analyze?' + query, {
      method:'POST', headers:{'Content-Type':'application/octet-stream'}, body:file, signal:request.signal,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '图片分析失败。');
    if (pending !== request) return;
    for (const id of ['original','regions','matched']) document.getElementById(id).src = result[id];
    document.querySelector('#matched-download').href = result.matched;
    setDownload('report-download', result.report);
    setDownload('geometry-download', result.geometry);
    const palette = result.report.palette;
    status.textContent = `${palette.name}阻焊 · ${result.report.merged_regions} 个区域 · ${palette.distinct_colors} 种匹配色 · 平均 ΔE₀₀ ${palette.mean_delta_e.toFixed(2)}`;
    if (write) {
      status.textContent += result.board.error
        ? ' · ' + result.board.error
        : ` · 已保存工程 ${result.board.project}，已打开 3D 预览`;
    }
    results.hidden = false;
  } catch (error) {
    if (!request.signal.aborted) {
      status.textContent = write ? `写板结果未确认，请检查 EDA 窗口。 ${error.message}` : error.message;
    }
  } finally {
    if (write) controls.forEach(control => control.disabled = false);
  }
}

fileInput.addEventListener('change', () => analyzeFile(true));
mask.addEventListener('change', () => analyzeFile(false));
