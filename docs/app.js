const $ = id => document.getElementById(id);
const S = {regions: [], spools: [], width: 640, height: 420, thumbFrame: null, selected: null, group: [],
  vertex: null, editContour: false, server: false, box: null, dragging: false,
  rotating: false, panning: false, zoom: 1, panX: 0, panY: 0, panStart: null,
  viewMode: 'line', dstPaths: [], dstEvents: [], palette: [], dpr: 1,
  plan: null, machineKey: null, overlayKey: '', renderAbort: null};
// W32: HUD-бейдж — файл, задача, viewBox→мм, слои, последняя ошибка (клик — развернуть)
const HUD = {file: '—', job: '—', jobStatus: '—', err: '', compact: true}; const JOB_POLL_MS = 150;
const demoRegions = [
  {id:1,color:'#38b58b',type:'tatami',angle:-45,bbox:[90,80,550,350],area:3,enabled:true},
  {id:2,color:'#f0bd58',type:'satin_straight',angle:0,bbox:[230,206,306,282],area:1,enabled:true},
  {id:3,color:'#e7edf5',type:'satin_straight',angle:0,bbox:[360,250,450,278],area:2,enabled:true}
];
let renderer = null; // W38: единый нативный Canvas (docs/canvas_render.js)
const $url = text => 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(text)));
const status = t => $('statusText').textContent = t;
async function post(path, body, signal) {
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body), signal});
  const data = await res.json();
  if (!res.ok) { hudSet({err: data.error || `HTTP ${res.status}`}); throw Error(data.error || `HTTP ${res.status}`); }
  return data;
}
// W06: отмена рендера — AbortController на каждый запрос; задача на сервере отменяется через cancel.
function cancelRender() { if (S.renderAbort) { S.renderAbort.abort(); S.renderAbort = null;
  $('techSummary').textContent='Нужен пересчёт'; window.reviewB?.(); } }
function cancelDst() { S.dstPaths = []; S.dstEvents = []; }
async function runJob(op, payload, signal) {
  const job = await post('/api/jobs', {op, payload}, signal); hudSet({job:job.id,jobStatus:job.status,err:''});
  const onAbort = () => fetch(`/api/jobs/${job.id}/cancel`, {method: 'POST'}).catch(() => {});
  signal.addEventListener('abort', onAbort, {once: true});
  try {
    let view = job;
    while (view.status === 'queued' || view.status === 'running') {
      await new Promise(r => setTimeout(r, JOB_POLL_MS));
      if (signal.aborted) throw new DOMException('cancelled', 'AbortError');
      view = await (await fetch(`/api/jobs/${job.id}`, {signal})).json();
      hudSet({jobStatus: view.status});
    }
    if (view.status === 'done') return view.result;
    if (view.status === 'cancelled') throw new DOMException('cancelled', 'AbortError');
    throw Error(view.error || 'задача не выполнена');
  } finally { signal.removeEventListener('abort', onAbort); }
}
function imageSize(url) { return new Promise((resolve, reject) => {
  const img = new Image(); img.onload = () => resolve([img.naturalWidth, img.naturalHeight]);
  img.onerror = reject; img.src = url; }); }
function canvasPoint(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  return {x: (event.clientX-rect.left)*S.width/rect.width,
    y: (event.clientY-rect.top)*S.height/rect.height}; }
function resizeCanvas(canvas, w, h) {
  const d = window.devicePixelRatio || 1; S.dpr = d;
  canvas.style.width = `${w}px`; canvas.style.height = `${h}px`;
  canvas.width = Math.round(w*d); canvas.height = Math.round(h*d);
  canvas.getContext('2d').setTransform(d, 0, 0, d, 0, 0); }
// W38: демо без сервера — собственные контуры и штриховка, без растровых слоёв
function demoStitches() {
  const out = [];
  demoRegions.forEach((r, cid) => {
    const [x0, y0, x1, y1] = r.bbox; let flip = false;
    for (let y = y0 + 2; y <= y1; y += 4, flip = !flip) {
      out.push(['stitch', ...(flip ? [x1, y, x0, y] : [x0, y, x1, y]), cid, r.id]); }
  });
  return out;
}
function demoPlan() {
  return {width: 640, height: 420, palette: ['#38b58b', '#f0bd58', '#e7edf5'],
    source: [{color: '#252b35', fill_rule: 'nonzero', background: true,
      polygons: [[[0, 0], [640, 0], [640, 420], [0, 420]]]}],
    regions: demoRegions.map(r => ({...r})), stitches: demoStitches()};
}
function setPlan(plan, preserveView = false) {
  S.plan = plan; S.palette = plan.palette || []; S.width = plan.width; S.height = plan.height;
  window.reviewB?.();
  renderer.setData(plan, preserveView); $('emptyState').style.display = 'none';
  $('dimensionText').textContent = `${plan.width} × ${plan.height} px`;
  setCurtain(Number($('curtain').value)); syncLayers(); }
// W41: новый план из последнего расчёта (стежки и контуры с правками) — без сброса S.regions
async function refreshPlan(signal, pendingKey) {
  const res = await fetch('/api/plan_data', {signal}); const plan = await res.json();
  if (!res.ok) throw Error(plan.error || `HTTP ${res.status}`);
  if (signal?.aborted || (pendingKey && machineDataKey() !== pendingKey))
    throw new DOMException('cancelled', 'AbortError');
  const heldFrame = S.thumbFrame;
  // W2D.3: held thumbnails keep the frame they were received in; rescale them
  // exactly once into the new plan frame so S.width and the submitted
  // thumbnail frame never diverge (no double scaling on the next request).
  if (heldFrame && S.regions.length && (heldFrame.width !== plan.width || heldFrame.height !== plan.height)) {
    const fx = plan.width/heldFrame.width, fy = plan.height/heldFrame.height;
    for (const r of S.regions) {
      if (r.thumbnail) r.thumbnail = r.thumbnail.map(ring => ring.map(p => [p[0]*fx, p[1]*fy]));
      if (r.bbox) r.bbox = r.bbox.map((v, i) => v * (i % 2 ? fy : fx));
      if (Number.isFinite(r.area)) r.area *= fx * fy;
      for (const k of ['entry', 'exit']) if (Array.isArray(r[k])) r[k] = [r[k][0]*fx, r[k][1]*fy];
    }
  }
  S.thumbFrame = {width: plan.width, height: plan.height};
  setPlan(plan, true); syncAutoTypes(plan); drawAreas(); }
async function loadDemo() {
  S.regions = demoRegions.map(r => ({...r})); S.spools = [0, 1, 2];
  setPlan(demoPlan()); S.thumbFrame = {width: S.width, height: S.height};
  $('projectName').textContent = 'Dragon · демо';
  $('widthMm').value = '92.8'; $('heightMm').value = '60.9'; bindSize(); drawAreas(); drawSpools();
  $('techSummary').textContent = 'Демо · 3 области'; }
async function detectServer() {
  try { S.server = (await (await fetch('/api/health')).json()).ok; } catch (_) { S.server = false; }
  $('connection').textContent = S.server ? 'Локальный сервер · подключён' : 'Демо · нет сервера';
  if (!S.server) await loadDemo(); }
function bindSize() {
  const w=$('widthMm'), h=$('heightMm'), lock=$('sizeLock');
  let ratio=w.valueAsNumber/h.valueAsNumber, saved=[w.value,h.value];
  lock.checked=true;
  lock.onchange=()=>{ if(lock.checked) ratio=w.valueAsNumber/h.valueAsNumber; };
  for (const field of [w,h]) {
    field.oninput=()=>{ S.box=null; drawOverlay(); };
    field.onchange=()=>{
      if (lock.checked) (field===w?h:w).value=(field===w?w.valueAsNumber/ratio:h.valueAsNumber*ratio).toFixed(1);
      if (![w,h].every(f=>f.value && f.validity.valid)) {
        [w.value,h.value]=saved; return status('Проверьте размеры в мм, минимум 1 мм');
      }
      saved=[w.value,h.value]; renderHud(); renderNow().catch(e=>status(e.message));
    };
  }
}
function resetCanvas() {
  Object.assign(S, {regions: [], spools: [], selected: null, group: [], box: null, hovered: null, plan: null,
    thumbFrame: null, machineKey: null, viewMode: 'line', editContour: false, vertex: null, resize: null});
  $('allAreas').classList.remove('active');
  markMode('line');
  document.body.classList.remove('dst-view'); $('overlay').style.visibility = 'visible';
  $('areaList').replaceChildren(); $('spoolOrder').replaceChildren();
  window.reviewB?.();
  $('emptyState').style.display = 'flex'; $('techSummary').textContent = 'Загрузите макет';
  renderer.setMode('line'); renderer.setData({width: 1, height: 1, palette: [], source: [], stitches: []});
  setCurtain(0); drawOverlay(); drawDial(); }
function showProgress(title, step) {
  $('progressTitle').textContent = title; $('progressStep').textContent = step;
  $('progressOverlay').hidden = false; }
function hideProgress() { $('progressOverlay').hidden = true; }
async function withProgress(title, task) {
  showProgress(title, 'Подождите, интерфейс заблокирован');
  try { return await task(); } finally { hideProgress(); } }
async function loadFile(file) {
  if (!file) return; cancelRender(); cancelDst(); resetCanvas(); status('Читаю макет…');
  $('projectName').textContent = file.name; hudSet({file: file.name, job: '—', jobStatus: '—', err: ''});
  await withProgress('Расчёт стежков…', async () => {
    let physicalSize = null;
    if (S.server) {
      const form = new FormData(); form.append('file', file);
      const res = await fetch('/api/load', {method: 'POST', body: form});
      const data = await res.json(); if (!res.ok) throw Error(data.error);
      physicalSize = [data.width_mm, data.height_mm];
      const planRes = await fetch('/api/plan_data'); const plan = await planRes.json();
      if (!planRes.ok) throw Error(plan.error);
      S.regions = structuredClone(plan.regions); S.spools = plan.palette.map((_, i) => i);
      S.thumbFrame = {width: plan.width, height: plan.height}; setPlan(plan);
      registerEditableFills(plan);
    } else {
      const url = file.type === 'image/png' ? URL.createObjectURL(file) : $url(await file.text());
      const [w, h] = await imageSize(url);
      const regions = demoRegions.map((r, i) => ({...r, id: i+1, bbox: [0, 0, w, h]}));
      S.regions = regions; S.spools = [0, 1, 2]; S.thumbFrame = {width: w, height: h};
      setPlan({...demoPlan(), width: w, height: h, regions});
    }
    $('widthMm').value = (physicalSize?.[0] ?? S.width*.145).toFixed(1);
    $('heightMm').value = (physicalSize?.[1] ?? S.height*.145).toFixed(1);
    bindSize(); drawAreas(); drawSpools(); fitToScreen(); status('Загружен'); await renderNow(); });
}
function drawSpools() {
  const list = $('spoolOrder'); list.replaceChildren(); S.spools.forEach(i => {
    const r = S.regions.find(x => x.color_id === i) || S.regions[i];
    const li = document.createElement('li'); li.className = 'spool-row';
    li.dataset.index = i; li.textContent = `Нить ${i+1}`;
    const sw = document.createElement('i'); sw.className = 'swatch';
    sw.style.background = r?.color || '#7de0b2'; li.prepend(sw);
    li.onclick = () => { document.querySelectorAll('.spool-row').forEach(x =>
      x.classList.remove('selected')); li.classList.add('selected'); }; list.append(li); }); }
function moveSpool(step) {
  const row = document.querySelector('.spool-row.selected'); if (!row) return;
  const i = Number(row.dataset.index), at = S.spools.indexOf(i);
  const to = Math.max(0, Math.min(S.spools.length-1, at+step));
  [S.spools[at], S.spools[to]] = [S.spools[to], S.spools[at]]; drawSpools();
  document.querySelector(`.spool-row[data-index="${i}"]`)?.classList.add('selected');
  window.reviewB?.();
  if (S.viewMode === 'dst') renderNow(true).catch(e => status(e.message)); }
function requestData() {
  return {regions:Object.fromEntries(S.regions.map(r=>[String(r.id),r])),
    thumbnail_frame:S.thumbFrame||undefined,
    width_mm:Number($('widthMm').value),height_mm:Number($('heightMm').value),
    material:$('material').value,texture:$('texture').value,
    density:Number($('density').value),pull_comp:Number($('pullComp').value),
    pull_comp_override:$('pullOverride').checked,thread_width_mm:Number($('threadWidth').value),spool_order:S.spools,
    quality:$('qualityMode')?.value||'fast',layer:currentLayer()}; }
// Only geometry and machine parameters matter for preview freshness, not visual layers.
function machineDataKey(payload = requestData()) {
  const {quality, layer, final_quality, ...machine} = payload;
  return JSON.stringify(machine); }
// W30: переключатели слоёв → слой серверного рендера (статистика и экспорт)
function currentLayer() {
  const on = id => !!$(id)?.checked;
  if (on('layerTech')) return 'tech';
  if (on('layerFabric') && on('layerStitch')) return 'full';
  if (on('layerFabric')) return 'fabric';
  if (on('layerStitch')) return 'stitch';
  return 'full';
}
// W38: переключение слоёв — только локально, без запросов к серверу
function syncLayers() {
  if (!renderer) return;
  const on = id => !!$(id)?.checked, dst = S.viewMode === 'dst';
  renderer.setLayers({
    fabric: on('layerFabric'), source: on('layerVector') || on('layerSource'),
    underlay: on('layerEmbroidery'), stitches: on('layerEmbroidery') && on('layerStitch'),
    jumps: dst || on('layerTech'), trims: dst || on('layerTech'), needles: on('layerTech')});
  $('curtainLine').hidden = true; }
// Real machine view uses the last matching high-quality B, not the artistic plan A.
async function setViewMode(mode) {
  if (mode === 'dst' && (!S.server || !S.plan)) { status('DST · сначала загрузите макет на сервер'); return; }
  const machineChange = (S.viewMode === 'dst') !== (mode === 'dst');
  S.viewMode = mode;
  markMode(mode);
  document.body.classList.toggle('dst-view', mode === 'dst');
  $('overlay').style.visibility = mode === 'dst' ? 'hidden' : 'visible';
  renderer.setMode(mode === 'realism' ? 'photo' : mode);
  if (machineChange) { setCurtain(Number($('curtain').value)); syncLayers(); }
  drawOverlay();
  if (mode === 'dst' && S.machineKey !== machineDataKey()) { await renderNow(true); return; }
  status(mode === 'dst' ? 'DST · точный машинный план' : mode === 'line' ? 'Линии' : 'Фотореализм'); }
async function renderNow(finalQuality = false) {
  if (!S.regions.length) return; cancelRender(); const ctrl = new AbortController(); S.renderAbort = ctrl;
  const payload = requestData(), pendingKey = machineDataKey(payload);
  const high = finalQuality || S.viewMode === 'dst' || payload.quality === 'high';
  S.machineKey = null; window.reviewB?.(); $('techSummary').textContent='Расчёт…';
  syncAutoTypes({regions:[]}); drawAreas(); status(S.viewMode==='dst'?'Идёт расчёт плана…':'Идёт расчёт стежков...');
  if (S.server) {
    try {
      const result = await runJob('render', {...payload, quality: high ? 'high' : 'fast', final_quality: high}, ctrl.signal);
      await refreshPlan(ctrl.signal, pendingKey);
      if (high && Array.isArray(S.plan?.machine_events)) S.machineKey = machineDataKey();
      window.reviewB?.(S.plan,result.stats?.skipped);
      $('techSummary').textContent = `${result.tech.width_mm} × ${result.tech.height_mm} мм · ` +
        `${result.tech.stitches} стежков · ${result.tech.thread_m} м`;
    } catch (e) {
      if (S.renderAbort===ctrl) $('techSummary').textContent='Нужен пересчёт';
      if (e.name !== 'AbortError') throw e;
      if (!ctrl.signal.aborted && S.renderAbort === ctrl) status('Параметры изменились · нужен пересчёт');
      return;
    } finally { if (S.renderAbort === ctrl) { S.renderAbort=null; window.reviewB?.(); } }
  } else {
    $('techSummary').textContent = `${S.regions.filter(r => r.enabled).length} области · демо`; }
  status(S.viewMode === 'dst' ? (S.machineKey ? 'DST · точный машинный план' : 'DST · машинный план недоступен')
    : high ? 'Финал готов' : 'Превью готов'); }
function worldPoint(e) {
  if (!renderer) return null;
  const r = $('previewCanvas').getBoundingClientRect(), v = renderer.getView();
  return {x: (e.clientX - r.left - v.tx) / v.scale, y: (e.clientY - r.top - v.ty) / v.scale}; }
// Оверлей выбора рисуется в тех же мировых координатах, что и Canvas (единое пространство)
function drawOverlay() {
  const c = $('overlay'), ctx = c.getContext('2d');
  const v = renderer ? renderer.getView() : {scale: 1, tx: 0, ty: 0}, d = S.dpr || 1;
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, c.width, c.height);
  ctx.setTransform(d*v.scale, 0, 0, d*v.scale, d*v.tx, d*v.ty);
  if (S.viewMode === 'dst') return;
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  const [x0, y0, x1, y1] = r.bbox;
  drawSelectedContour(ctx, r);
  const x = (x0+x1)/2, y = (y0+y1)/2, a = r.angle*Math.PI/180;
  ctx.strokeStyle = '#47e4ff'; ctx.lineWidth = 1.5/(d*v.scale); ctx.beginPath();
  ctx.moveTo(x-Math.cos(a)*34, y-Math.sin(a)*34);
  ctx.lineTo(x+Math.cos(a)*34, y+Math.sin(a)*34); ctx.stroke();
  ctx.beginPath(); ctx.arc(x+Math.cos(a)*34, y+Math.sin(a)*34, 4/(d*v.scale), 0, Math.PI*2);
  ctx.fillStyle = '#47e4ff'; ctx.fill(); }
function areaAt(x, y) {
  const inside = p => p.reduce((v, a, i) => { const b = p[(i+1)%p.length];
    return v + Number((a[1] > y) !== (b[1] > y) && x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1]) + a[0]); }, 0) % 2;
  const hit = r => !r.is_background && (r.thumbnail?.length ?
    r.thumbnail.reduce((n, p) => n + inside(p), 0) % 2 === 1 :
    x >= r.bbox[0] && x <= r.bbox[2] && y >= r.bbox[1] && y <= r.bbox[3]);
  return S.regions.filter(hit).sort((a, b) => (b.shape_id ?? b.id) - (a.shape_id ?? a.id) ||
    a.area - b.area || a.id - b.id)[0]; }
function setAngle(degrees) {
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  r.angle = Math.round(degrees); $('angleValue').textContent = `${r.angle}°`;
  drawOverlay(); drawDial(); }
function handleHit(p, r) {
  const x = (r.bbox[0]+r.bbox[2])/2 + Math.cos(r.angle*Math.PI/180)*34;
  const y = (r.bbox[1]+r.bbox[3])/2 + Math.sin(r.angle*Math.PI/180)*34;
  return Math.hypot(p.x-x, p.y-y) <= 12*S.width/$('overlay').getBoundingClientRect().width; }
function dialHit(e) {
  const rect = e.currentTarget.getBoundingClientRect();
  const x = (e.clientX-rect.left)*150/rect.width, y = (e.clientY-rect.top)*150/rect.height;
  const radius = Math.hypot(x-75, y-75); return radius >= 34 && radius <= 68; }
function angleFromPoint(x, y) {
  const r = S.regions.find(v => v.id === S.selected); if (!r) return;
  const cx = (r.bbox[0]+r.bbox[2])/2, cy = (r.bbox[1]+r.bbox[3])/2;
  setAngle(Math.atan2(y-cy, x-cx)*180/Math.PI); }
function angleFromEvent(e, canvas) {
  const rect = canvas.getBoundingClientRect();
  angleFromPoint((e.clientX-rect.left)*150/rect.width, (e.clientY-rect.top)*150/rect.height); }
function drawDial() {
  const c = $('angleDial'); resizeCanvas(c, 150, 150);
  const ctx = c.getContext('2d'); ctx.clearRect(0, 0, 150, 150);
  ctx.strokeStyle = '#435064'; ctx.lineWidth = 1.5/S.dpr; ctx.beginPath();
  ctx.arc(75, 75, 52, 0, Math.PI*2); ctx.stroke();
  const r = S.regions.find(x => x.id === S.selected), a = (r?.angle || 0)*Math.PI/180;
  ctx.strokeStyle = '#7de0b2'; ctx.beginPath();
  ctx.moveTo(75-Math.cos(a)*38, 75-Math.sin(a)*38);
  ctx.lineTo(75+Math.cos(a)*38, 75+Math.sin(a)*38); ctx.stroke(); }
function demoPng() { $('previewCanvas').toBlob(b => downloadBlob(b, 'demo.png'), 'image/png'); }
function downloadBlob(blob, name) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = name; a.click(); }
async function exportFile(format) {
  if (!S.server && !['PNG','TXT'].includes(format)) {
    alert('Нужен сервер для экспорта.'); return; }
  if (S.server) {
    if (S.viewMode === 'dst' && ['DST','EXP','PES'].includes(format) && S.machineKey !== machineDataKey()) {
      await renderNow(true);
      if (S.machineKey !== machineDataKey()) throw Error('Машинный план устарел · повторите пересчёт');
    }
    const data = await post('/api/export', {...requestData(), format});
    const bytes = Uint8Array.from(atob(data.data), c => c.charCodeAt(0));
    downloadBlob(new Blob([bytes]), data.filename); return; }
  if (format === 'PNG') return demoPng();
  downloadBlob(new Blob([`ДЕМО · ${$('techSummary').textContent}\n`]), 'tech-sheet.txt'); }
// W38: вписать — встроенная функция рендерера, без пересчёта данных
function fitToScreen() { if (renderer) renderer.fit(); }
// W22/W38: шторка Before/After — параметр рендерера (0..100), в DST-виде шторки нет
function setCurtain(p) {
  p = Math.max(0, Math.min(100, p));
  $('curtain').value = String(p);
  renderer?.setSplit(S.viewMode === 'dst' ? null : p / 100); }
// W38: синхронизация оверлея и подписи масштаба с видом рендерера (каждый кадр, если вид сменился)
function syncView() {
  S.dpr = window.devicePixelRatio || 1;
  const frame = $('canvasFrame');
  if (renderer && frame.clientWidth) {
    const v = renderer.getView();
    const key = [v.scale, v.tx, v.ty, frame.clientWidth, frame.clientHeight].join('|');
    if (key !== S.overlayKey) {
      S.overlayKey = key; S.zoom = v.scale;
      const c = $('overlay'), W = Math.round(frame.clientWidth*S.dpr), H = Math.round(frame.clientHeight*S.dpr);
      if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
      const ratio = Math.min(8, Math.max(0.1, Math.round(v.scale/v.fit*10)/10));
      $('zoom').value = ratio.toFixed(1);
      drawOverlay(); } }
  requestAnimationFrame(syncView); }
function markMode(mode) {
  for (const name of ['line','realism','dst']) {
    const button = $(name+'Mode');
    button.classList.toggle('active', mode === name);
    button.setAttribute('aria-pressed', String(mode === name));
  }
}
function bindPullControl() {
  const slider=$('pullComp'),manual=$('pullOverride'),label=$('pullValue');
  const sync=()=>label.textContent=manual.checked?`${slider.value} мм`:'По ткани';
  slider.oninput=()=>{manual.checked=true;sync();};
  manual.onchange=()=>{sync();renderNow().catch(e=>status(e.message));};sync();}
function bind() {
  document.querySelector('.panel-note span:last-child').textContent =
    'Клик по области на холсте выделяет объект.';
  const lines = document.createElement('button');
  lines.id = 'lineMode'; lines.className = 'mode'; lines.type = 'button';
  lines.textContent = 'Линии'; lines.title = 'Редактирование · тонкие линии стежков';
  lines.onclick = () => setViewMode('line');
  $('realismMode').before(lines);
  $('realismMode').textContent = 'Нить';
  $('realismMode').title = 'Фотореалистичный вид нити';
  markMode('line'); setCurtain(0);
  $('realismMode').onclick = () => setViewMode('realism');
  $('dstMode').onclick = () => setViewMode('dst').catch(e => status(e.message));
  $('threadWidth').oninput = e => $('threadWidthValue').textContent = `${e.target.value} мм`;
  $('threadWidth').onchange = () => renderNow().catch(e => status(e.message));
  document.querySelectorAll('.tab').forEach(b => b.onclick = () => {
    document.querySelectorAll('.tab,.tab-panel').forEach(x => x.classList.remove('active'));
    b.classList.add('active'); $(`tab-${b.dataset.tab}`).classList.add('active'); });
  ['fileInput', 'emptyFile'].forEach(id => $(id).onchange = e =>
    loadFile(e.target.files[0]).catch(err => alert(err.message)));
  const frame = $('canvasFrame');
  frame.ondragover = e => { e.preventDefault(); frame.classList.add('drop-target'); };
  frame.ondragleave = () => frame.classList.remove('drop-target');
  frame.ondrop = e => { e.preventDefault(); frame.classList.remove('drop-target');
    const file = e.dataTransfer.files[0]; if (file) loadFile(file).catch(err => alert(err.message)); };
  $('curtain').oninput = e => setCurtain(Number(e.target.value));
  $('zoom').replaceChildren(...Array.from({length: 80}, (_, i) =>
    new Option(`${(i+1)*10}%`, ((i+1)/10).toFixed(1))));
  $('zoom').onchange = e => { if (!renderer) return; const v = renderer.getView();
    renderer.zoomBy(Number(e.target.value)*v.fit/v.scale); };
  $('fitView').title = 'Вписать в окно'; $('fitView').onclick = fitToScreen;
  initObjectPicker();
  $('allAreas').onclick = () => { renderer.cancelPointer(); S.editContour = !S.editContour; drawOverlay();
    $('allAreas').classList.toggle('active', S.editContour); };
  $('spoolUp').onclick = () => moveSpool(-1); $('spoolDown').onclick = () => moveSpool(1);
  $('renderNow').onclick = () => { $('qualityMode').value = 'high';
    withProgress('Пересчёт стежков…', () => renderNow(true)).catch(e => alert(e.message)); };
  bindSize();
  ['material', 'texture', 'density', 'pullComp'].forEach(id =>
    $(id).onchange = () => renderNow().catch(e => status(e.message)));
  $('stitchType').onchange = () => { const r = S.regions.find(x => x.id === S.selected);
    if (setStitchType(r,$('stitchType').value)) { drawAreas(); renderNow(); } else drawAreas(); };
  $('density').oninput = e => $('densityValue').textContent = `${e.target.value} px`;
  bindPullControl();
  window.addEventListener('pagehide', cancelRender);
  bindCanvasPointer(); initQualityControl();
  document.querySelectorAll('[data-export]').forEach(b => b.onclick = () =>
    exportFile(b.dataset.export).catch(e => alert(e.message)));
  ['layerVector', 'layerEmbroidery', 'layerSource', 'layerFabric', 'layerStitch', 'layerTech']
    .forEach(id => $(id).addEventListener('change', syncLayers)); }
// W32: HUD-бейдж в нижней статусной строке
function hudSet(patch) { Object.assign(HUD, patch); renderHud(); }
function renderHud() {
  const el = $('hud'); if (!el) return;
  const px = S.width || 0, mm = Number($('widthMm')?.value) || 0;
  const scale = px ? (mm / px).toFixed(4) : '—';
  const head = `файл: ${HUD.file} · задача: ${HUD.job} ${HUD.jobStatus}`;
  el.textContent = HUD.compact ? head : [head,
    `viewBox→mm: ${px}px → ${mm.toFixed(1)}мм (×${scale})`,
    `слои: ${currentLayer()}`, `ошибка: ${HUD.err || '—'}`].join('\n'); }
$('hud')?.addEventListener('click', () => { HUD.compact = !HUD.compact; renderHud(); });
renderer = DetProfCanvas.createRenderer($('previewCanvas'), {mode: 'line'});
$('overlay').style.pointerEvents = 'none';
bind(); syncView(); renderHud(); detectServer();
const reviewScript=document.createElement('script');
reviewScript.src='preflight.js?v=1';
reviewScript.onerror=()=>{ $('diagnosticsPanel').textContent='Проверка недоступна'; };
document.head.append(reviewScript);
function resizeBox(r) {
  if (!r?.enabled || S.editContour || S.group?.length!==1 || S.group[0]!==r ||
      S.viewMode==='dst' || !editableFills.has(r)) return null;
  const ring=S.resize?.region===r ? S.resize.ring : r.thumbnail[0];
  const xs=ring.map(q=>q[0]),ys=ring.map(q=>q[1]);
  const x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
  return w>0 && h>0 ? {x,y,w,h,ring} : null;
}
function drawResize(ctx) {
  const box=resizeBox(S.regions.find(r=>r.id===S.selected));
  if (!box) return;
  const {x,y,w,h,ring}=box,k=1/renderer.getView().scale;
  ctx.save();ctx.strokeStyle='#47e4ff';ctx.lineWidth=k;ctx.fillStyle='#132735';
  ctx.setLineDash([5*k,3*k]);ctx.strokeRect(x,y,w,h);ctx.setLineDash([]);
  ctx.beginPath();ctx.arc(x,y,4*k,0,Math.PI*2);ctx.fill();ctx.stroke();
  ctx.fillRect(x+w-6*k,y+h-6*k,12*k,12*k);ctx.strokeRect(x+w-6*k,y+h-6*k,12*k,12*k);
  if (S.resize) {
    ctx.lineWidth=2*k;ctx.beginPath();
    ring.forEach(([u,v],i)=>i?ctx.lineTo(u,v):ctx.moveTo(u,v));ctx.closePath();ctx.stroke();
  }
  ctx.restore();
}
