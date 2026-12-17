const $ = id => document.getElementById(id);
const S = {regions: [], spools: [], width: 640, height: 420, selected: null,
  server: false, before: '', after: '', box: null, dragging: false,
  rotating: false, panning: false, zoom: 1, panX: 0, panY: 0, panStart: null,
  viewMode: 'realism', dstPaths: []}; const demoSvg = [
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
async function post(path, body) {
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)}); const data = await res.json();
  if (!res.ok) throw Error(data.error || `HTTP ${res.status}`); return data; }
function imageSize(url) { return new Promise((resolve, reject) => {
  const img = new Image(); img.onload = () => resolve([img.naturalWidth, img.naturalHeight]);
  img.onerror = reject; img.src = url; }); } function canvasPoint(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  return {x: (event.clientX-rect.left)*canvas.width/rect.width,
    y: (event.clientY-rect.top)*canvas.height/rect.height}; }
function setImages(before, after, width, height) {
  Object.assign(S, {before, after, width, height}); const stage = $('imageStage');
  stage.style.display = 'block';
  stage.style.width = `${width}px`; stage.style.height = `${height}px`;
  [['beforeImage', before], ['afterImage', after]].forEach(([id, src]) => {
    const img = $(id); img.src = src;
    img.style.width = `${width}px`; img.style.height = `${height}px`; });
  $('overlay').width = width; $('overlay').height = height; $('emptyState').style.display = 'none';
  $('beforeImage').style.clipPath='inset(0 50% 0 0)';
  $('afterImage').style.clipPath='inset(0 0 0 50%)';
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
  Object.assign(S, {regions: [], spools: [], selected: null, box: null,
    before: '', after: '', zoom: 1, panX: 0, panY: 0, dragging: false,
    rotating: false, panning: false, panStart: null, viewMode: 'realism', dstPaths: []});
  $('beforeImage').style.visibility=$('afterImage').style.visibility='visible';
  $('curtainLine').style.display='block'; $('realismMode')?.classList.add('active');
  $('dstMode')?.classList.remove('active');
  ['beforeImage','afterImage'].forEach(id => { $(id).removeAttribute('src'); });
  $('zoom').value = '1'; $('imageStage').style.transform = 'translate(0px,0px) scale(1)';
  $('beforeImage').style.clipPath='inset(0 50% 0 0)';
  $('afterImage').style.clipPath='inset(0 0 0 50%)'; $('curtain').value = '50';
  $('curtainLine').style.left = '50%'; $('areaList').replaceChildren();
  $('spoolOrder').replaceChildren(); $('emptyState').style.display = 'flex';
  $('imageStage').style.display = 'none';
  $('techSummary').textContent = 'Загрузите макет'; drawOverlay(); drawDial(); }
async function loadFile(file) {
  if (!file) return; resetCanvas(); status('Читаю макет…');
  $('projectName').textContent = file.name; if (S.server) {
    const form = new FormData(); form.append('file', file);
    const res = await fetch('/api/load', {method: 'POST', body: form});
    const data = await res.json(); if (!res.ok) throw Error(data.error);
    S.regions = data.regions; S.spools = data.palette.map((_, i) => i);
    setImages(data.preview, data.preview, data.width, data.height); } else {
    const url = file.type === 'image/png' ? URL.createObjectURL(file) : $url(await file.text());
    const [w, h] = await imageSize(url); setImages(url, url, w, h);
    S.regions = demoRegions.map((r, i) => ({...r, id: i+1, bbox: [0, 0, w, h]}));
    S.spools = [0, 1, 2]; } $('widthMm').value = (S.width * .145).toFixed(1);
  $('heightMm').value = (S.height * .145).toFixed(1);
  drawAreas(); drawSpools(); fitToScreen(); status('Загружен'); await renderNow(); }
function drawAreas() {
  const list=$('areaList'); list.replaceChildren(); S.regions.forEach(r=>{
    const card=document.createElement('article'); card.className='object-card';
    const thumb=document.createElement('canvas'); thumb.width=120; thumb.height=64;
    drawObjectThumb(thumb,r.id);
    const sw=document.createElement('i'); sw.className='swatch'; sw.style.background=r.color;
    const name=document.createElement('span'); name.textContent=`Объект ${r.id} · ${r.type}`;
    const label=document.createElement('label');
    label.textContent=r.enabled?'Вышивать':'Пропустить';
    const check=document.createElement('input'); check.type='checkbox'; check.checked=r.enabled;
    check.onchange=()=>toggleArea(r.id); label.prepend(check);
    card.onclick=e=>{if(e.target!==check){S.selected=r.id;drawAreas();}};
    card.append(thumb,sw,name,label); list.append(card); }); drawOverlay(); }
function toggleArea(id) {
  const r = S.regions.find(x => x.id === id); if (!r) return;
  r.enabled = !r.enabled; S.selected = id; $('stitchType').value = r.type;
  $('angleValue').textContent = `${r.angle}°`; drawAreas(); renderNow(); } function drawSpools() {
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
    thread_width_mm:Number($('threadWidth').value),spool_order:S.spools}; } function demoPreview() {
  const color=$('material').value==='metallic'?'#edc66f':'#7de0b2';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${S.width}" height="${S.height}">
  <rect width="100%" height="100%" fill="#202630"/><path d="M12 14h85" stroke="${color}"/>
  <text x="18" y="45" fill="${color}">${$('material').value} · ${$('texture').value}</text></svg>`;
} async function setViewMode(mode) {
  S.viewMode=mode; $('realismMode').classList.toggle('active',mode==='realism');
  $('dstMode').classList.toggle('active',mode==='dst');
  ['beforeImage','afterImage'].forEach(id=>$(id).style.visibility=mode==='dst'?'hidden':'visible');
  $('curtainLine').style.display=mode==='dst'?'none':'block';
  if(mode==='dst' && S.server){ const data=await post('/api/dst_preview',requestData());
    S.dstPaths=data.events||data.stitches||[];
    status(`DST · ${S.dstPaths.length} · J${data.jumps} · T${data.trims}`); }
  drawOverlay(); } async function renderNow() {
  if (!S.regions.length) return; status('Идёт расчёт стежков...'); if (S.server) {
    const result = await post('/api/render', requestData()); S.after = result.preview;
    $('techSummary').textContent = `${result.tech.width_mm} × ${result.tech.height_mm} мм · ` +
      `${result.tech.stitches} стежков · ${result.tech.thread_m} м`; } else {
    S.after = $url(demoPreview());
    $('techSummary').textContent = `${S.regions.filter(r => r.enabled).length}` +
      ' области · демо'; }
  $('afterImage').src = S.after; status('Предпросмотр готов'); drawOverlay();
  if(S.viewMode==='dst') await setViewMode('dst'); } function drawOverlay() {
  const c = $('overlay'), ctx = c.getContext('2d'); ctx.clearRect(0, 0, c.width, c.height);
  if(S.viewMode==='dst') drawDstPaths(ctx); if (S.box) {
    ctx.strokeStyle = '#7de0b2'; ctx.setLineDash([6, 4]);
    ctx.strokeRect(S.box[0], S.box[1], S.box[2]-S.box[0], S.box[3]-S.box[1]); }
  const r = S.regions.find(x => x.id === S.selected); if (!r) return;
  const [x0, y0, x1, y1] = r.bbox; ctx.strokeStyle = r.enabled ? '#ffe37d' : '#ff6f78';
  ctx.setLineDash([7, 4]); ctx.strokeRect(x0, y0, x1-x0, y1-y0); ctx.setLineDash([]);
  const x = (x0+x1)/2, y = (y0+y1)/2, a = r.angle*Math.PI/180;
  ctx.strokeStyle = '#47e4ff'; ctx.lineWidth = 3; ctx.beginPath();
  ctx.moveTo(x-Math.cos(a)*34, y-Math.sin(a)*34);
  ctx.lineTo(x+Math.cos(a)*34, y+Math.sin(a)*34); ctx.stroke();
  ctx.beginPath(); ctx.arc(x+Math.cos(a)*34, y+Math.sin(a)*34, 7, 0, Math.PI*2);
  ctx.fillStyle = '#47e4ff'; ctx.fill(); } function areaAt(x, y) {
  const inside=p=>p.reduce((v,a,i)=>{const b=p[(i+1)%p.length];
    return v+Number((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]);},0)%2;
  const hit=r=>r.thumbnail?.length ? r.thumbnail.reduce((n,p)=>n+inside(p),0)%2===1 :
    x>=r.bbox[0]&&x<=r.bbox[2]&&y>=r.bbox[1]&&y<=r.bbox[3];
  return S.regions.filter(hit).sort((a,b)=>a.area-b.area||b.id-a.id)[0]; }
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
  const rect=canvas.getBoundingClientRect(); const x=(e.clientX-rect.left)*canvas.width/rect.width;
  const y=(e.clientY-rect.top)*canvas.height/rect.height; angleFromPoint(x,y); }
function drawDial() {
  const c = $('angleDial'), ctx = c.getContext('2d'); ctx.clearRect(0,0,c.width,c.height);
  ctx.strokeStyle = '#435064'; ctx.lineWidth = 2; ctx.beginPath();
  ctx.arc(75,75,52,0,Math.PI*2); ctx.stroke();
  const r = S.regions.find(x => x.id === S.selected); const a = (r?.angle || 0)*Math.PI/180;
  ctx.strokeStyle = '#7de0b2'; ctx.lineWidth = 4; ctx.beginPath();
  ctx.moveTo(75-Math.cos(a)*38,75-Math.sin(a)*38);
  ctx.lineTo(75+Math.cos(a)*38,75+Math.sin(a)*38); ctx.stroke(); }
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
  $('zoom').value=ratio.toFixed(1); } function bindCanvasPointer() {
  const c=$('overlay'), d=$('angleDial');
  c.onpointerdown=e=>{const p=canvasPoint(e,c),r=S.regions.find(x=>x.id===S.selected);
    if(r&&handleHit(p,r)){S.rotating=true;c.setPointerCapture(e.pointerId);return;}
    if(e.altKey||e.button===1||!$('selectBox').classList.contains('active')){
      S.panning=true;S.panStart=[e.clientX-S.panX,e.clientY-S.panY];
      c.setPointerCapture(e.pointerId);return;}
    const hit=areaAt(p.x,p.y);if(hit){toggleArea(hit.id);return;}
    S.dragging=true;S.box=[p.x,p.y,p.x,p.y];c.setPointerCapture(e.pointerId);};
  c.onpointermove=e=>{if(S.panning){S.panX=e.clientX-S.panStart[0];
    S.panY=e.clientY-S.panStart[1];applyView();return;}
    const p=canvasPoint(e,c);if(S.dragging){S.box[2]=p.x;S.box[3]=p.y;drawOverlay();}
    else if(S.rotating){angleFromPoint(p.x,p.y);drawDial();}};
  c.onpointerup=()=>{const changed=S.dragging||S.rotating;S.dragging=false;S.rotating=false;
    S.panning=false;if(changed)renderNow();}; d.onpointerdown=e=>{if(!dialHit(e))return;
    S.rotating=true;d.setPointerCapture(e.pointerId);angleFromEvent(e,d);};
  d.onpointermove=e=>{if(S.rotating)angleFromEvent(e,d);};
  d.onpointerup=()=>{if(S.rotating){S.rotating=false;renderNow();}}; } function bind() {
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
  $('curtain').oninput = e => { const p=Number(e.target.value);
    $('beforeImage').style.clipPath=`inset(0 ${100-p}% 0 0)`;
    $('afterImage').style.clipPath=`inset(0 0 0 ${p}%)`; $('curtainLine').style.left = `${p}%`; };
  $('zoom').onchange = e => { S.zoom=Number(e.target.value); applyView(); };
  $('zoom').replaceChildren(...Array.from({length:80},(_,i)=>
    new Option(`${(i+1)*10}%`,((i+1)/10).toFixed(1))));
  $('fitView').textContent='Вписать в окно'; $('fitView').onclick = fitToScreen;
  $('selectBox').onclick=()=>{const b=$('selectBox'),active=b.classList.toggle('active');
    b.textContent=active?'▧ Рамка области':'✥ Панорамирование';};
  $('canvasFrame').onwheel=e=>{e.preventDefault();const f=$('canvasFrame').getBoundingClientRect();
    const cx=e.clientX-f.left-f.width/2,cy=e.clientY-f.top-f.height/2,old=S.zoom;
    S.zoom=Math.max(.1,Math.min(8,old*(e.deltaY<0?1.1:.9)));
    S.panX=cx-(cx-S.panX)*S.zoom/old; S.panY=cy-(cy-S.panY)*S.zoom/old;
    $('zoom').value=(Math.round(S.zoom*10)/10).toFixed(1); applyView(); };
  $('allAreas').onclick = () => {
    S.regions.forEach(r => r.enabled = true); drawAreas(); renderNow(); };
  $('spoolUp').onclick = () => moveSpool(-1); $('spoolDown').onclick = () => moveSpool(1);
  $('renderNow').onclick = () => renderNow().catch(e => alert(e.message));
  $('widthMm').oninput=$('heightMm').oninput=()=>{S.box=null;drawOverlay();};
  ['widthMm','heightMm','material','texture','density','pullComp'].forEach(id =>
    $(id).onchange = () => renderNow().catch(e => status(e.message)));
  $('stitchType').onchange = () => { const r = S.regions.find(x => x.id === S.selected);
    if (r) { r.type = $('stitchType').value; renderNow(); } };
  $('density').oninput = e => $('densityValue').textContent = `${e.target.value} px`;
  $('pullComp').oninput = e => $('pullValue').textContent = `${e.target.value} мм`;
  bindCanvasPointer(); document.querySelectorAll('[data-export]').forEach(b => b.onclick = () =>
    exportFile(b.dataset.export).catch(e => alert(e.message))); } bind(); detectServer();
