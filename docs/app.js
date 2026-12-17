const $ = id => document.getElementById(id);
const S = {regions: [], spools: [], width: 640, height: 420, selected: null,
  server: false, before: '', after: '', box: null, dragging: false};
const demoSvg = [
  '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420">',
  '<rect width="640" height="420" fill="#252b35"/>',
  '<path fill="#38b58b" d="M90 230 180 80 270 230 360 80 480 230 550 340Z"/>',
  '<path fill="#f0bd58" d="M230 244a38 38 0 1 0 76 0 38 38 0 1 0-76 0"/>',
  '<path fill="#e7edf5" d="M360 250h90v28h-90z"/></svg>'
].join('');
const demoRegions = [
  {id: 1, color: '#38b58b', type: 'tatami', angle: -45,
    bbox: [90, 80, 550, 350], area: 3, enabled: true},
  {id: 2, color: '#f0bd58', type: 'satin_straight', angle: 0,
    bbox: [230, 206, 306, 282], area: 1, enabled: true},
  {id: 3, color: '#e7edf5', type: 'satin_straight', angle: 0,
    bbox: [360, 250, 450, 278], area: 2, enabled: true}
];
const $url = text => 'data:image/svg+xml;base64,' +
  btoa(unescape(encodeURIComponent(text))); const status = t => $('statusText').textContent=t;
async function post(path, body) {
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)});
  const data = await res.json();
  if (!res.ok) throw Error(data.error || `HTTP ${res.status}`);
  return data;
}
function imageSize(url) { return new Promise((resolve, reject) => {
  const img = new Image(); img.onload = () => resolve([img.naturalWidth, img.naturalHeight]);
  img.onerror = reject; img.src = url;
}); }
function setImages(before, after, width, height) {
  Object.assign(S, {before, after, width, height}); const stage = $('imageStage');
  stage.style.display = 'block';
  stage.style.width = `${width}px`; stage.style.height = `${height}px`;
  [['beforeImage', before], ['afterImage', after]].forEach(([id, src]) => {
    const img = $(id); img.src = src;
    img.style.width = `${width}px`; img.style.height = `${height}px`;
  });
  $('overlay').width = width; $('overlay').height = height;
  $('emptyState').style.display = 'none';
  $('dimensionText').textContent = `${width} × ${height} px`; drawOverlay();
}
async function loadDemo() {
  S.regions = demoRegions.map(r => ({...r})); S.spools = [0, 1, 2];
  setImages($url(demoSvg), $url(demoSvg), 640, 420);
  $('projectName').textContent = 'Dragon · демо';
  $('widthMm').value = '92.8'; $('heightMm').value = '60.9';
  drawAreas(); drawSpools(); $('techSummary').textContent = '3 области · демо-пример';
}
async function detectServer() {
  try { S.server = (await (await fetch('/api/health')).json()).ok; }
  catch (_) { S.server = false; }
  $('connection').textContent = S.server ? 'Локальный сервер · подключён' :
    'Автономное демо · данные локально';
  if (!S.server) await loadDemo();
}
async function loadFile(file) {
  if (!file) return; status('Читаю макет…'); $('projectName').textContent = file.name;
  if (S.server) {
    const form = new FormData(); form.append('file', file);
    const res = await fetch('/api/load', {method: 'POST', body: form});
    const data = await res.json(); if (!res.ok) throw Error(data.error);
    S.regions = data.regions; S.spools = data.palette.map((_, i) => i);
    setImages(data.preview, data.preview, data.width, data.height);
  } else {
    const url = file.type === 'image/png' ? URL.createObjectURL(file) : $url(await file.text());
    const [w, h] = await imageSize(url); setImages(url, url, w, h);
    S.regions = demoRegions.map((r, i) => ({...r, id: i+1, bbox: [0, 0, w, h]}));
    S.spools = [0, 1, 2];
  }
  $('widthMm').value = (S.width * .145).toFixed(1);
  $('heightMm').value = (S.height * .145).toFixed(1);
  drawAreas(); drawSpools(); status('Макет загружен'); await renderNow();
}
function drawAreas() {
  const list = $('areaList'); list.replaceChildren();
  S.regions.forEach(r => {
    const row = document.createElement('button');
    row.className = `area-row ${r.enabled ? 'active' : ''}`;
    const swatch = document.createElement('i'); swatch.className = 'swatch';
    swatch.style.background = r.color; const label = document.createElement('span');
    label.textContent = `Область ${r.id} · ${r.type}`;
    const check = document.createElement('b'); check.textContent = r.enabled ? '✓' : '○';
    row.append(swatch, label, check); row.onclick = () => toggleArea(r.id); list.append(row);
  });
  drawOverlay();
}
function toggleArea(id) {
  const r = S.regions.find(x => x.id === id); if (!r) return;
  r.enabled = !r.enabled; S.selected = id; $('stitchType').value = r.type;
  $('angleValue').textContent = `${r.angle}°`;
  drawAreas(); renderNow();
}
function drawSpools() {
  const list = $('spoolOrder'); list.replaceChildren();
  S.spools.forEach(i => {
    const r = S.regions.find(x => x.color_id === i) || S.regions[i];
    const li = document.createElement('li'); li.className = 'spool-row';
    li.dataset.index = i; li.textContent = `Нить ${i+1}`;
    const sw = document.createElement('i'); sw.className = 'swatch';
    sw.style.background = r?.color || '#7de0b2'; li.prepend(sw);
    li.onclick = () => { document.querySelectorAll('.spool-row').forEach(x =>
      x.classList.remove('selected')); li.classList.add('selected'); };
    list.append(li);
  });
}
function moveSpool(step) {
  const row = document.querySelector('.spool-row.selected'); if (!row) return;
  const i = Number(row.dataset.index), at = S.spools.indexOf(i);
  const to = Math.max(0, Math.min(S.spools.length-1, at+step));
  [S.spools[at], S.spools[to]] = [S.spools[to], S.spools[at]]; drawSpools();
  document.querySelector(`.spool-row[data-index="${i}"]`)?.classList.add('selected');
}
function requestData() {
  return {regions: Object.fromEntries(S.regions.map(r => [String(r.id),
    {enabled: r.enabled, type: r.type, angle: r.angle}])),
    width_mm: Number($('widthMm').value), height_mm: Number($('heightMm').value),
    material: $('material').value, texture: $('texture').value,
    density: Number($('density').value), pull_comp: Number($('pullComp').value),
    spool_order: S.spools};
}
function demoPreview() {
  const count = S.regions.filter(r => r.enabled).length;
  const color = $('material').value === 'metallic' ? '#edc66f' : '#7de0b2';
  return ['<svg xmlns="http://www.w3.org/2000/svg" width="', S.width,
    '" height="', S.height, '"><rect width="100%" height="100%" fill="#202630"/>',
    '<path d="M12 14h85" stroke="', color, '" stroke-width="6" stroke-dasharray="3 2"/>',
    '<text x="18" y="45" fill="', color, '" font-size="18">Демо · ',
    $('material').value, ' · ', $('texture').value, '</text><text x="18" y="72"',
    ' fill="#e7edf5" font-size="13">Включено областей: ', count, '</text></svg>'].join('');
}
async function renderNow() {
  if (!S.regions.length) return; status('Пересчитываю…');
  if (S.server) {
    const result = await post('/api/render', requestData()); S.after = result.preview;
    $('techSummary').textContent = `${result.tech.width_mm} × ${result.tech.height_mm} мм · ` +
      `${result.tech.stitches} стежков · ${result.tech.thread_m} м`;
  } else {
    S.after = $url(demoPreview());
    $('techSummary').textContent = `${S.regions.filter(r => r.enabled).length} области · демо`;
  }
  $('afterImage').src = S.after; status('Предпросмотр готов'); drawOverlay();
}
function drawOverlay() {
  const c = $('overlay'), ctx = c.getContext('2d'); ctx.clearRect(0, 0, c.width, c.height);
  if (S.box) {
    ctx.strokeStyle = '#7de0b2'; ctx.setLineDash([6, 4]);
    ctx.strokeRect(S.box[0], S.box[1], S.box[2]-S.box[0], S.box[3]-S.box[1]);
  }
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  const [x0, y0, x1, y1] = r.bbox; ctx.strokeStyle = r.enabled ? '#ffe37d' : '#ff6f78';
  ctx.setLineDash([7, 4]); ctx.strokeRect(x0, y0, x1-x0, y1-y0); ctx.setLineDash([]);
  const x = (x0+x1)/2, y = (y0+y1)/2, a = r.angle*Math.PI/180;
  ctx.strokeStyle = '#47e4ff'; ctx.lineWidth = 3; ctx.beginPath();
  ctx.moveTo(x-Math.cos(a)*34, y-Math.sin(a)*34);
  ctx.lineTo(x+Math.cos(a)*34, y+Math.sin(a)*34); ctx.stroke();
}
function areaAt(x, y) {
  return S.regions.filter(r => x>=r.bbox[0] && x<=r.bbox[2] && y>=r.bbox[1] && y<=r.bbox[3])
    .sort((a,b) => a.area-b.area)[0];
}
function setAngle(degrees) {
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  r.angle = Math.round(degrees); $('angleValue').textContent = `${r.angle}°`;
  drawOverlay(); drawDial();
}
function angleFromEvent(e, canvas) {
  const rect = canvas.getBoundingClientRect();
  const x = (e.clientX-rect.left)/rect.width, y = (e.clientY-rect.top)/rect.height;
  setAngle(Math.atan2(y-.5, x-.5)*180/Math.PI);
}
function drawDial() {
  const c = $('angleDial'), ctx = c.getContext('2d'); ctx.clearRect(0,0,c.width,c.height);
  ctx.strokeStyle = '#435064'; ctx.lineWidth = 2; ctx.beginPath();
  ctx.arc(75,75,52,0,Math.PI*2); ctx.stroke();
  const r = S.regions.find(x => x.id === S.selected); const a = (r?.angle || 0)*Math.PI/180;
  ctx.strokeStyle = '#7de0b2'; ctx.lineWidth = 4; ctx.beginPath();
  ctx.moveTo(75-Math.cos(a)*38,75-Math.sin(a)*38);
  ctx.lineTo(75+Math.cos(a)*38,75+Math.sin(a)*38); ctx.stroke();
}
function demoPng(){const i=new Image();i.onload=()=>{const c=document.createElement('canvas');
  c.width=S.width;c.height=S.height;c.getContext('2d').drawImage(i,0,0);
  c.toBlob(b=>downloadBlob(b,'demo.png'),'image/png')};i.src=S.after}
function downloadBlob(blob, name) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = name; a.click(); }
async function exportFile(format) {
  if (!S.server && !['PNG','TXT'].includes(format)) {
    alert('Для машинных файлов включите локальный сервер.'); return;
  }
  if (S.server) {
    const data = await post('/api/export', {...requestData(), format});
    const bytes = Uint8Array.from(atob(data.data), c => c.charCodeAt(0));
    downloadBlob(new Blob([bytes]), data.filename); return;
  }
  if (format === 'PNG') return demoPng();
  downloadBlob(new Blob([`ДЕМО · ${$('techSummary').textContent}\n`]), 'tech-sheet.txt');
}
function bind() {
  document.querySelectorAll('.tab').forEach(b => b.onclick = () => {
    document.querySelectorAll('.tab,.tab-panel').forEach(x => x.classList.remove('active'));
    b.classList.add('active'); $(`tab-${b.dataset.tab}`).classList.add('active');
  });
  ['fileInput','emptyFile'].forEach(id => $(id).onchange = e =>
    loadFile(e.target.files[0]).catch(err => alert(err.message)));
  $('curtain').oninput = e => { $('afterImage').style.clipPath = `inset(0 0 0 ${e.target.value}%)`;
    $('curtainLine').style.left = `${e.target.value}%`; };
  $('zoom').onchange = e => $('imageStage').style.transform = `scale(${e.target.value})`;
  $('fitView').onclick = () => {
    $('zoom').value = '1'; $('imageStage').style.transform = 'scale(1)';
  };
  $('allAreas').onclick = () => {
    S.regions.forEach(r => r.enabled = true); drawAreas(); renderNow();
  };
  $('spoolUp').onclick = () => moveSpool(-1); $('spoolDown').onclick = () => moveSpool(1);
  $('renderNow').onclick = () => renderNow().catch(e => alert(e.message));
  ['widthMm','heightMm','material','texture','density','pullComp'].forEach(id =>
    $(id).onchange = () => renderNow().catch(e => status(e.message)));
  $('stitchType').onchange = () => { const r = S.regions.find(x => x.id === S.selected);
    if (r) { r.type = $('stitchType').value; renderNow(); } };
  $('density').oninput = e => $('densityValue').textContent = `${e.target.value} px`;
  $('pullComp').oninput = e => $('pullValue').textContent = `${e.target.value} мм`;
  $('overlay').onpointerdown = e => {
    const rect = $('overlay').getBoundingClientRect();
    const r = areaAt(e.offsetX*S.width/rect.width, e.offsetY*S.height/rect.height);
    if (r) toggleArea(r.id);
    else { S.dragging = true; S.box = [e.offsetX,e.offsetY,e.offsetX,e.offsetY]; }
  };
  $('overlay').onpointermove = e => {
    if (S.dragging) { S.box[2]=e.offsetX; S.box[3]=e.offsetY; drawOverlay(); }
    else if (e.buttons && S.selected) { angleFromEvent(e,$('overlay')); drawDial(); }
  };
  $('overlay').onpointerup = $('angleDial').onpointerup = () => {S.dragging=false;renderNow()};
  $('angleDial').onpointerdown = e => angleFromEvent(e,e.currentTarget);
  $('angleDial').onpointermove = e => { if (e.buttons) angleFromEvent(e,e.currentTarget); };
  document.querySelectorAll('[data-export]').forEach(b => b.onclick = () =>
    exportFile(b.dataset.export).catch(e => alert(e.message)));
}
bind(); detectServer();
