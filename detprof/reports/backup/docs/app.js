const $ = id => document.getElementById(id);
const S = {regions: [], spools: [], width: 640, height: 420, selected: null,
  vertex: null, editContour: false,
  server: false, before: '', after: '', box: null, dragging: false,
  rotating: false, panning: false, zoom: 1, panX: 0, panY: 0, panStart: null,
  viewMode: 'realism', dstPaths: [], dstEvents: [], palette: [], dpr: 1}; const demoSvg = [
  '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420">',
  '<rect width="640" height="420" fill="#252b35"/>',
  '<path fill="#38b58b" d="M90 230 180 80 270 230 360 80 480 230 550 340Z"/>',
  '<path fill="#f0bd58" d="M230 244a38 38 0 1 0 76 0 38 38 0 1 0-76 0"/>',
  '<path fill="#e7edf5" d="M360 250h90v28h-90z"/></svg>'
].join(''); const demoRegions = [
  {id:1,color:'#38b58b',type:'tatami',angle:-45,bbox:[90,80,550,350],area:3,enabled:true},
  {id:2,color:'#f0bd58',type:'satin_straight',angle:0,bbox:[230,206,306,282],area:1,enabled:true},
  {id:3,color:'#e7edf5',type:'satin_straight',angle:0,bbox:[360,250,450,278],area:2,enabled:true}
]; const $url = text => 'data:image/svg+xml;base64,' +
  btoa(unescape(encodeURIComponent(text))); const status = t => $('statusText').textContent=t;
async function post(path, body, signal) {
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body), signal}); const data = await res.json();
  if (!res.ok) { hudSet({err: data.error || `HTTP ${res.status}`}); throw Error(data.error || `HTTP ${res.status}`); } return data; }
// W06: отмена рендера — AbortController на каждый запрос; задача на сервере отменяется через cancel.
const JOB_POLL_MS = 150;
function cancelRender() { if (S.renderAbort) { S.renderAbort.abort(); S.renderAbort = null; } }
// W29: отмена DST-запроса и очистка его буферов — иначе остатки прошлого файла остаются на холсте
function cancelDst() { if (S.dstAbort) { S.dstAbort.abort(); S.dstAbort = null; } S.dstPaths = []; S.dstEvents = []; }
async function runJob(op, payload, signal) {
  const job = await post('/api/jobs', {op, payload}, signal); hudSet({job: job.id, jobStatus: job.status, err: ''});
  const onAbort = () => fetch(`/api/jobs/${job.id}/cancel`, {method: 'POST'}).catch(() => {});
  signal.addEventListener('abort', onAbort, {once: true});
  try {
    let view = job;
    while (view.status === 'queued' || view.status === 'running') {
      await new Promise(r => setTimeout(r, JOB_POLL_MS));
      if (signal.aborted) throw new DOMException('cancelled', 'AbortError');
      view = await (await fetch(`/api/jobs/${job.id}`, {signal})).json(); hudSet({jobStatus: view.status});
    }
    if (view.status === 'done') return view.result;
    if (view.status === 'cancelled') throw new DOMException('cancelled', 'AbortError');
    throw Error(view.error || 'задача не выполнена');
  } finally { signal.removeEventListener('abort', onAbort); }
}
function imageSize(url) { return new Promise((resolve, reject) => {
  const img = new Image(); img.onload = () => resolve([img.naturalWidth, img.naturalHeight]);
  img.onerror = reject; img.src = url; }); } function canvasPoint(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  return {x: (event.clientX-rect.left)*S.width/rect.width,
    y: (event.clientY-rect.top)*S.height/rect.height}; }
function resizeCanvas(canvas,w,h) {
  const d=window.devicePixelRatio||1; S.dpr=d;
  canvas.style.width=`${w}px`; canvas.style.height=`${h}px`;
  canvas.width=Math.round(w*d); canvas.height=Math.round(h*d);
  canvas.getContext('2d').setTransform(d,0,0,d,0,0);
}
function setImages(before, after, width, height) {
  Object.assign(S, {before, after, width, height}); const stage = $('imageStage');
  stage.style.display = 'block';
  stage.style.width = `${width}px`; stage.style.height = `${height}px`;
  [['beforeImage', before], ['afterImage', after]].forEach(([id, src]) => {
    const img = $(id); img.src = src;
    img.style.width = `${width}px`; img.style.height = `${height}px`; });
  resizeCanvas($('overlay'),width,height); $('emptyState').style.display = 'none';
  setCurtain(50);
  $('curtainLine').style.width='1.5px';
  $('dimensionText').textContent = `${width} × ${height} px`; drawOverlay(); }
async function loadDemo() {
  S.regions = demoRegions.map(r => ({...r})); S.spools = [0, 1, 2];
  setImages($url(demoSvg),$url(demoSvg),640,420);fitToScreen();
  $('projectName').textContent='Dragon · демо';
  $('widthMm').value = '92.8'; $('heightMm').value = '60.9'; drawAreas(); drawSpools();
$('techSummary').textContent='Демо · 3 области';}async function detectServer(){
  try { S.server = (await (await fetch('/api/health')).json()).ok; } catch (_) { S.server = false; }
  $('connection').textContent = S.server ? 'Локальный сервер · подключён' :
  'Демо · нет сервера'; if(!S.server)await loadDemo(); } function resetCanvas() {
  Object.assign(S, {regions: [], spools: [], selected: null, box: null, hovered: null,
    before: '', after: '', zoom: 1, panX: 0, panY: 0, dragging: false,
    rotating:false,panning:false,panStart:null,viewMode:'realism',dstPaths:[]});
  $('beforeImage').style.visibility=$('afterImage').style.visibility='visible';
  $('curtainLine').style.display='block'; $('realismMode')?.classList.add('active');
  $('dstMode')?.classList.remove('active'); S.editContour=false; S.vertex=null;
  ['beforeImage','afterImage'].forEach(id => { $(id).removeAttribute('src'); });
  $('zoom').value = '1'; $('imageStage').style.transform = 'translate(0px,0px) scale(1)';
  setCurtain(50); $('curtain').value = '50';
  $('curtainLine').style.left = '50%'; $('areaList').replaceChildren();
  $('spoolOrder').replaceChildren(); $('emptyState').style.display = 'flex';
  $('imageStage').style.display = 'none';
  $('techSummary').textContent = 'Загрузите макет'; drawOverlay(); drawDial(); }
async function loadFile(file) {
  if (!file) return; cancelRender(); cancelDst(); resetCanvas(); status('Читаю макет…');
  $('projectName').textContent = file.name; hudSet({file: file.name, job: '—', jobStatus: '—', err: ''}); let physicalSize = null; if (S.server) {
    const form = new FormData(); form.append('file', file);
    const res = await fetch('/api/load', {method: 'POST', body: form});
    const data = await res.json(); if (!res.ok) throw Error(data.error);
    S.regions = data.regions; S.palette = data.palette;
    S.spools = data.palette.map((_, i) => i);
    physicalSize = [data.width_mm, data.height_mm];
    setImages(data.preview, data.preview, data.width, data.height); } else {
    const url = file.type === 'image/png' ? URL.createObjectURL(file) : $url(await file.text());
    const [w, h] = await imageSize(url); setImages(url, url, w, h);
    S.regions = demoRegions.map((r, i) => ({...r, id: i+1, bbox: [0, 0, w, h]}));
    S.spools = [0, 1, 2]; } $('widthMm').value = (physicalSize?.[0] ?? S.width*.145).toFixed(1);
  $('heightMm').value = (physicalSize?.[1] ?? S.height*.145).toFixed(1);
  drawAreas(); drawSpools(); fitToScreen(); status('Загружен'); await renderNow(); }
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
  document.querySelector(`.spool-row[data-index="${i}"]`)?.classList.add('selected'); }
function requestData() {
  return {regions:Object.fromEntries(S.regions.map(r=>[String(r.id),r])),
    width_mm:Number($('widthMm').value),height_mm:Number($('heightMm').value),
    material:$('material').value,texture:$('texture').value,
    density:Number($('density').value),pull_comp:Number($('pullComp').value),
    thread_width_mm:Number($('threadWidth').value),spool_order:S.spools,
    quality:$('qualityMode')?.value||'fast',layer:currentLayer()}; }
// W30: переключатели слоёв → слой рендера (fabric+stitch = full; tech — отдельный)
function currentLayer() {
  const on = id => !!$(id)?.checked;
  if (on('layerTech')) return 'tech';
  if (on('layerFabric') && on('layerStitch')) return 'full';
  if (on('layerFabric')) return 'fabric';
  if (on('layerStitch')) return 'stitch';
  return 'full';
} function demoPreview() {
  const color=$('material').value==='metallic'?'#edc66f':'#7de0b2';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${S.width}" height="${S.height}">
  <rect width="100%" height="100%" fill="#202630"/><path d="M12 14h85" stroke="${color}"/>
  <text x="18" y="45" fill="${color}">${$('material').value} · ${$('texture').value}</text></svg>`;
} async function setViewMode(mode) {
  cancelRender(); cancelDst(); S.viewMode=mode; $('realismMode').classList.toggle('active',mode==='realism');
  $('dstMode').classList.toggle('active',mode==='dst');
  ['beforeImage','afterImage'].forEach(id=>$(id).style.visibility=mode==='dst'?'hidden':'visible');
  $('curtainLine').style.display=mode==='dst'?'none':'block';
  $('vectorLayer').style.display=mode==='dst'?'none':'';
  $('vectorLayer').style.zIndex='1';
  document.body.classList.toggle('dst-view',mode==='dst');
  if(mode==='dst' && S.server){ const ctrl=new AbortController(); S.dstAbort=ctrl;
    let data; try { data=await post('/api/dst_preview',requestData(),ctrl.signal); }
    catch(e) { if(e.name==='AbortError') return; throw e; }
    if(S.dstAbort!==ctrl) return; S.dstAbort=null;
    S.dstPaths=data.stitches||[]; S.dstEvents=data.events||[];
    status(`DST · ${S.dstPaths.length} · J${data.jumps} · T${data.trims}`); }
  if(mode==='realism') renderNow().catch(e=>status(e.message));
  drawOverlay(); } async function renderNow(finalQuality=false) {
  if (!S.regions.length) return; cancelRender(); const ctrl=new AbortController(); S.renderAbort=ctrl;
  $('afterImage').style.opacity='.55'; status('Идёт расчёт стежков...'); if (S.server) {
    let result;
    try { result=await runJob('render',{...requestData(),final_quality:finalQuality},ctrl.signal); }
    catch(e) { if(e.name==='AbortError') return; throw e; }
    finally { if(S.renderAbort===ctrl){S.renderAbort=null;$('afterImage').style.opacity='';} }
    S.after = result.preview;
    renderDiagnostics(result.stats && result.stats.skipped); // W23
    $('techSummary').textContent = `${result.tech.width_mm} × ${result.tech.height_mm} мм · ` +
      `${result.tech.stitches} стежков · ${result.tech.thread_m} м`; } else {
    S.after = $url(demoPreview());
    $('techSummary').textContent = `${S.regions.filter(r => r.enabled).length}` +
      ' области · демо'; }
  $('afterImage').src=S.after;
  const message=finalQuality?'Финал готов':'Превью готов';
  status(message);
  drawOverlay();
  if(S.viewMode==='dst') await setViewMode('dst'); } function drawOverlay() {
  const c=$('overlay'),ctx=c.getContext('2d');
  ctx.clearRect(0,0,S.width,S.height); ctx.lineWidth=1.5/(S.dpr*S.zoom);
  if(S.viewMode==='dst'){ drawDstPaths(ctx); return; } if (S.box) {
    ctx.strokeStyle='#7de0b2';ctx.setLineDash([5/(S.dpr*S.zoom),3/(S.dpr*S.zoom)]);
    ctx.strokeRect(S.box[0], S.box[1], S.box[2]-S.box[0], S.box[3]-S.box[1]); }
  const hover=S.regions.find(x=>x.id===S.hovered);
  ctx.globalAlpha=(hover&&hover.id!==S.selected)?0.4:1;
  if(hover&&hover.id!==S.selected)drawSelectedContour(ctx,hover);ctx.globalAlpha=1;
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  const [x0, y0, x1, y1] = r.bbox;
  drawSelectedContour(ctx,r);
  const x = (x0+x1)/2, y = (y0+y1)/2, a = r.angle*Math.PI/180;
  ctx.strokeStyle='#47e4ff'; ctx.lineWidth=1.5/(S.dpr*S.zoom); ctx.beginPath();
  ctx.moveTo(x-Math.cos(a)*34, y-Math.sin(a)*34);
  ctx.lineTo(x+Math.cos(a)*34, y+Math.sin(a)*34); ctx.stroke();
  ctx.beginPath(); ctx.arc(x+Math.cos(a)*34,y+Math.sin(a)*34,4/(S.dpr*S.zoom),0,Math.PI*2);
  ctx.fillStyle = '#47e4ff'; ctx.fill(); } function areaAt(x, y) {
  const inside=p=>p.reduce((v,a,i)=>{const b=p[(i+1)%p.length];
    return v+Number((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]);},0)%2;
  const hit=r=>!r.is_background&&(r.thumbnail?.length ?
    r.thumbnail.reduce((n,p)=>n+inside(p),0)%2===1 :
    x>=r.bbox[0]&&x<=r.bbox[2]&&y>=r.bbox[1]&&y<=r.bbox[3]);
  return S.regions.filter(hit).sort((a,b)=>(b.shape_id??b.id)-(a.shape_id??a.id)||
    a.area-b.area||a.id-b.id)[0]; }
function setAngle(degrees) {
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  r.angle = Math.round(degrees); $('angleValue').textContent = `${r.angle}°`;
  drawOverlay(); drawDial(); } function handleHit(p, r) {
  const x=(r.bbox[0]+r.bbox[2])/2+Math.cos(r.angle*Math.PI/180)*34;
  const y=(r.bbox[1]+r.bbox[3])/2+Math.sin(r.angle*Math.PI/180)*34;
  return Math.hypot(p.x-x,p.y-y) <= 12*S.width/$('overlay').getBoundingClientRect().width; }
function dialHit(e) {
  const rect=e.currentTarget.getBoundingClientRect();
  const x=(e.clientX-rect.left)*150/rect.width, y=(e.clientY-rect.top)*150/rect.height;
  const radius=Math.hypot(x-75,y-75); return radius>=34 && radius<=68; }
function angleFromPoint(x, y) {
  const r=S.regions.find(v=>v.id===S.selected); if(!r)return;
  const cx=(r.bbox[0]+r.bbox[2])/2, cy=(r.bbox[1]+r.bbox[3])/2;
  setAngle(Math.atan2(y-cy,x-cx)*180/Math.PI); } function angleFromEvent(e, canvas) {
  const rect=canvas.getBoundingClientRect();
  angleFromPoint((e.clientX-rect.left)*150/rect.width,
    (e.clientY-rect.top)*150/rect.height); }
function drawDial() {
  const c=$('angleDial'); resizeCanvas(c,150,150);
  const ctx=c.getContext('2d'); ctx.clearRect(0,0,150,150);
  ctx.strokeStyle='#435064'; ctx.lineWidth=1.5/S.dpr; ctx.beginPath();
  ctx.arc(75,75,52,0,Math.PI*2);ctx.stroke();
  const r=S.regions.find(x=>x.id===S.selected),a=(r?.angle||0)*Math.PI/180;
  ctx.strokeStyle='#7de0b2';ctx.beginPath();
  ctx.moveTo(75-Math.cos(a)*38,75-Math.sin(a)*38);
  ctx.lineTo(75+Math.cos(a)*38,75+Math.sin(a)*38);ctx.stroke(); }
function refreshCanvases() {
  resizeCanvas($('overlay'),S.width,S.height); drawOverlay(); drawDial();
}
function demoPng(){const i=new Image();i.onload=()=>{const c=document.createElement('canvas');
  c.width=S.width;c.height=S.height;c.getContext('2d').drawImage(i,0,0);
  c.toBlob(b=>downloadBlob(b,'demo.png'),'image/png')};i.src=S.after}
function downloadBlob(blob, name) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = name; a.click(); } async function exportFile(format) {
  if (!S.server && !['PNG','TXT'].includes(format)) {
    alert('Нужен сервер для экспорта.'); return; } if (S.server) {
    const data = await post('/api/export', {...requestData(), format});
    const bytes = Uint8Array.from(atob(data.data), c => c.charCodeAt(0));
    downloadBlob(new Blob([bytes]), data.filename); return; }
  if (format === 'PNG') return demoPng();
  downloadBlob(new Blob([`ДЕМО · ${$('techSummary').textContent}\n`]), 'tech-sheet.txt'); }
function fitToScreen() {
  const f=$('canvasFrame'), ratio=Math.max(.1,Math.min(1,(f.clientWidth-36)/S.width,
    (f.clientHeight-36)/S.height)); S.zoom=ratio; S.panX=S.panY=0; applyView();
  $('zoom').value=ratio.toFixed(1); } function bind() {
  document.querySelector('.panel-note span:last-child').textContent =
    'Клик по области на холсте выделяет объект.';
  $('realismMode').onclick=()=>setViewMode('realism');
  $('dstMode').onclick=()=>setViewMode('dst').catch(e=>status(e.message));
  $('threadWidth').oninput=e=>$('threadWidthValue').textContent=`${e.target.value} мм`;
  $('threadWidth').onchange=()=>renderNow().catch(e=>status(e.message));
  document.querySelectorAll('.tab').forEach(b => b.onclick = () => {
    document.querySelectorAll('.tab,.tab-panel').forEach(x => x.classList.remove('active'));
    b.classList.add('active'); $(`tab-${b.dataset.tab}`).classList.add('active'); });
  ['fileInput','emptyFile'].forEach(id => $(id).onchange = e =>
    loadFile(e.target.files[0]).catch(err => alert(err.message))); const frame=$('canvasFrame');
  frame.ondragover=e=>{e.preventDefault();frame.classList.add('drop-target');};
  frame.ondragleave=()=>frame.classList.remove('drop-target');
  frame.ondrop=e=>{e.preventDefault();frame.classList.remove('drop-target');
    const file=e.dataTransfer.files[0]; if(file)loadFile(file).catch(err=>alert(err.message));};
  $('curtain').oninput = e => setCurtain(Number(e.target.value));
  $('zoom').onchange = e => { S.zoom=Number(e.target.value); applyView(); };
  $('zoom').replaceChildren(...Array.from({length:80},(_,i)=>
    new Option(`${(i+1)*10}%`,((i+1)/10).toFixed(1))));
  $('fitView').title='Вписать в окно'; $('fitView').onclick = fitToScreen;
  initObjectPicker();
  $('canvasFrame').onwheel=e=>{e.preventDefault();const f=$('canvasFrame').getBoundingClientRect();
    const cx=e.clientX-f.left-f.width/2,cy=e.clientY-f.top-f.height/2,old=S.zoom;
    S.zoom=Math.max(.1,Math.min(8,old*(e.deltaY<0?1.1:.9)));
    S.panX=cx-(cx-S.panX)*S.zoom/old; S.panY=cy-(cy-S.panY)*S.zoom/old;
    $('zoom').value=(Math.round(S.zoom*10)/10).toFixed(1); applyView(); };
  $('allAreas').onclick=()=>{S.editContour=!S.editContour;drawOverlay();
    $('allAreas').classList.toggle('active',S.editContour);};
  $('spoolUp').onclick = () => moveSpool(-1); $('spoolDown').onclick = () => moveSpool(1);
  $('renderNow').onclick=()=>{$('qualityMode').value='high';
    renderNow(true).catch(e=>alert(e.message));};
  $('widthMm').oninput=$('heightMm').oninput=()=>{S.box=null;drawOverlay();};
  ['widthMm','heightMm','material','texture','density','pullComp'].forEach(id =>
    $(id).onchange = () => renderNow().catch(e => status(e.message)));
  $('stitchType').onchange = () => { const r = S.regions.find(x => x.id === S.selected);
    if (r) { r.type = $('stitchType').value; renderNow(); } };
  $('density').oninput = e => $('densityValue').textContent = `${e.target.value} px`;
  $('pullComp').oninput = e => $('pullValue').textContent = `${e.target.value} мм`;
  window.addEventListener('pagehide', cancelRender);
  window.onresize=refreshCanvases; bindCanvasPointer(); initQualityControl();
  document.querySelectorAll('[data-export]').forEach(b => b.onclick = () =>
    exportFile(b.dataset.export).catch(e => alert(e.message))); } bind(); detectServer();

// W22: строгое разделение зон. Слева от курсора — Before (растр + исходный контур),
// справа — After (только растр стежков: ткань + стежки, без исходного контура).
function setCurtain(p) {
  p = Math.max(0, Math.min(100, p));
  $('beforeImage').style.clipPath = `inset(0 ${100 - p}% 0 0)`;
  $('afterImage').style.clipPath = `inset(0 0 0 ${p}%)`;
  $('vectorLayer').style.clipPath = `inset(0 ${100 - p}% 0 0)`;
  $('curtainLine').style.left = `${p}%`;
}

// W30: смена слоя перерисовывает стежки
['layerFabric', 'layerStitch', 'layerTech'].forEach(id => $(id)?.addEventListener('change',
  () => renderNow().catch(e => status(e.message))));

// W32: HUD-бейдж — файл, задача, viewBox→мм, слои, последняя ошибка (клик — свернуть)
const HUD = {file: '—', job: '—', jobStatus: '—', err: '', compact: false};
function hudSet(patch) { Object.assign(HUD, patch); renderHud(); }
function renderHud() {
  const el = $('hud'); if (!el) return;
  const px = S.width || 0, mm = Number($('widthMm')?.value) || 0;
  const scale = px ? (mm / px).toFixed(4) : '—';
  const head = `файл: ${HUD.file} · задача: ${HUD.job} ${HUD.jobStatus}`;
  el.textContent = HUD.compact ? head : [head,
    `viewBox→mm: ${px}px → ${mm.toFixed(1)}мм (×${scale})`,
    `слои: ${currentLayer()}`, `ошибка: ${HUD.err || '—'}`].join('\n');
}
$('hud')?.addEventListener('click', () => { HUD.compact = !HUD.compact; renderHud(); });
$('widthMm')?.addEventListener('change', renderHud);
renderHud();
