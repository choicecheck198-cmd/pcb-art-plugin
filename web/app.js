const fileInput = document.querySelector('#file');
const mask = document.querySelector('#mask');
const status = document.querySelector('#status');
const results = document.querySelector('#results');
const objectUrls = [];
let pending;

function setDownload(id, payload) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], {type:'application/json'}));
  objectUrls.push(url);
  document.getElementById(id).href = url;
}

async function analyzeFile() {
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
  status.textContent = '正在进行图像分区、色卡匹配及图层转换…';
  try {
    const response = await fetch('/analyze?' + new URLSearchParams({mask:mask.value}), {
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
    results.hidden = false;
  } catch (error) {
    if (!request.signal.aborted) status.textContent = error.message;
  }
}

fileInput.addEventListener('change', analyzeFile);
mask.addEventListener('change', analyzeFile);
