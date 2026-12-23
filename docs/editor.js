// Object cards, contour editing, and canvas overlays.
function entryPoint(r,key){return r[key]||[r.bbox[key==='entry'?0:2],(r.bbox[1]+r.bbox[3])/2];}
function drawEntryExit(){const c=$('overlay'),ctx=c.getContext('2d');
  const r=S.regions.find(x=>x.id===S.selected);
  if(!r)return;[['entry','#25d366'],['exit','#ff4655']].forEach(([k,color])=>{
    const p=entryPoint(r,k);ctx.beginPath();ctx.arc(p[0],p[1],6/(S.dpr*S.zoom),0,Math.PI*2);
    ctx.fillStyle=color;ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=1/S.zoom;ctx.stroke();});}
function nearestContour(r,p){let best=null,dist=Infinity;
  (r.thumbnail||[]).forEach(ring=>ring.forEach((a,i)=>{
  const b=ring[(i+1)%ring.length],dx=b[0]-a[0],dy=b[1]-a[1];
  const t=Math.max(0,Math.min(1,((p.x-a[0])*dx+(p.y-a[1])*dy)/(dx*dx+dy*dy||1)));
  const q=[a[0]+t*dx,a[1]+t*dy],d=Math.hypot(q[0]-p.x,q[1]-p.y);
  if(d<dist){dist=d;best=q;}}));return best||[p.x,p.y];}
function initFabricPreset(){const label=document.createElement('label');label.className='field';
  label.textContent='Ткань';const select=document.createElement('select');
  [['felt_chevron','Шеврон / фетр'],['cotton_twill','Хлопок / саржа'],
   ['knit_fleece','Трикотаж / футер']].forEach(([v,t])=>select.add(new Option(t,v)));
  select.id='fabricPreset';label.append(select);$('material').parentElement.after(label);
  const mode=Object.assign(document.createElement('select'),{id:'digitizerMode'});
  mode.innerHTML='<option value="manual">Ручной режим</option>'+
    '<option value="auto">Умный авто-дигитайзер</option>';
  label.after(mode);mode.onchange=select.onchange=()=>renderNow().catch(e=>status(e.message));}
function regionLabel(r) {
  if(r.is_background)return 'Фон (выкл.)';
  const [red,green,blue]=String(r.color||'').match(/[a-f0-9]{2}/gi)||[];
  const rgb=[red,green,blue].map(x=>parseInt(x||'00',16));
  const color=rgb[0]>150&&rgb[1]>85&&rgb[2]<150?'Золотой':
    rgb[0]>90&&rgb[1]<85&&rgb[2]<130?'Бордовый':'Нить';
  const type={tatami:'Татами',satin_straight:'Гладь',
    satin_curved:'Криволинейная гладь'}[r.type]||r.type;
  return `${color} · ${type}`;
}
function drawAreas() {
  const list=$('areaList'); list.replaceChildren(); S.regions.forEach(r=>{
    const card=document.createElement('article'); card.className='object-card';
    card.classList.toggle('selected',r.id===S.selected);
    if(r.id===S.selected)card.style.outline='2px solid #7de0b2';
    const thumb=document.createElement('canvas'); thumb.width=120; thumb.height=64;
    drawObjectThumb(thumb,r.id);
    const sw=document.createElement('i'); sw.className='swatch'; sw.style.background=r.color;
    const name=document.createElement('span'); name.textContent=regionLabel(r);
    const label=document.createElement('label');
    label.textContent=r.enabled?'Вышивать':'Пропустить';
    const check=document.createElement('input'); check.type='checkbox'; check.checked=r.enabled;
    check.onchange=()=>toggleArea(r.id); label.prepend(check);
    card.onclick=e=>{if(e.target!==check)selectArea(r.id);};
    const iso=document.createElement('button'); iso.type='button'; iso.className='text-button';
    iso.textContent=S.isolated===r.id?'Показать все':'Изолировать'; iso.onclick=e=>{e.stopPropagation();isolateRegion(r.id);};
    card.classList.toggle('isolated',S.isolated===r.id);
    card.append(thumb,sw,name,label,iso); list.append(card); }); drawOverlay(); }
function selectArea(id) {
  const r=S.regions.find(x=>x.id===id); if(!r)return;
  S.selected=id; $('stitchType').value=r.type;
  $('angleValue').textContent=`${r.angle}°`;
  document.querySelector('[data-tab="stitches"]')?.click();
  drawAreas(); drawDial();
}
function toggleArea(id) {
  const r = S.regions.find(x => x.id === id); if (!r) return;
  r.enabled = !r.enabled; S.selected = id; $('stitchType').value = r.type;
  $('angleValue').textContent = `${r.angle}°`; drawAreas(); renderNow(); } 
function contourVertex(p,r) {
  let best=null, dist=12*S.width/$('overlay').getBoundingClientRect().width;
  (r.thumbnail||[]).forEach((ring,ri)=>ring.forEach((v,vi)=>{
    const d=Math.hypot(v[0]-p.x,v[1]-p.y);
    if(d<dist){best={ring:ri,index:vi};dist=d;}})); return best;
}
function initQualityControl() {
  const menu=document.createElement('select');menu.id='qualityMode';menu.className='wide';
  menu.add(new Option('Быстрое превью','fast'));
  menu.add(new Option('Высокое качество','high'));
  $('renderNow').before(menu);
  menu.onchange=()=>{cancelRender(); renderNow(menu.value==='high').catch(e=>status(e.message));};
}
function initObjectPicker() {
  const baseDraw=drawOverlay;drawOverlay=()=>{baseDraw();drawEntryExit();};
  initFabricPreset();
  const old=requestData;requestData=()=>({...old(),material:$('fabricPreset').value,
    fabric:$('fabricPreset').value,digitizer_mode:$('digitizerMode').value,
    regions:Object.fromEntries(S.regions.map(r=>[String(r.id),
      {...r,entry:entryPoint(r,'entry'),exit:entryPoint(r,'exit')}]))});
  const button=$('selectBox'),canvas=$('overlay');
  button.textContent='◉ Выбор объекта';
  button.onclick=()=>{const on=button.classList.toggle('active');
    button.textContent=on?'◉ Выбор объекта':'✥ Панорамирование';
    S.hovered=null;drawOverlay();};
  const hover=e=>{
    if(!button.classList.contains('active')||S.panning||S.rotating||S.vertex)return;
    const p=canvasPoint(e,canvas),candidate=areaAt(p.x,p.y),id=candidate?.id??null;
    S.dragging=false;S.box=null;
    if(S.hovered!==id){S.hovered=id;canvas.style.cursor=id?'pointer':'crosshair';drawOverlay();}
  };
  canvas.addEventListener('pointermove',hover);
  canvas.addEventListener('pointerleave',()=>{S.hovered=null;drawOverlay();});
}
function bindCanvasPointer() {
  const c=$('overlay'), d=$('angleDial');
  c.onpointerdown=e=>{const p=canvasPoint(e,c),r=S.regions.find(x=>x.id===S.selected);
    if(r)for(const key of ['entry','exit']){
      const q=entryPoint(r,key);
      if(Math.hypot(p.x-q[0],p.y-q[1])<10){S.handle=key;c.setPointerCapture(e.pointerId);return;}}
    if(S.editContour&&r&&(S.vertex=contourVertex(p,r))){c.setPointerCapture(e.pointerId);return;}
    if(r&&handleHit(p,r)){ S.rotating=true;c.setPointerCapture(e.pointerId);return;}
    if(e.altKey||e.button===1||!$('selectBox').classList.contains('active')){
      S.panning=true;S.panStart=[e.clientX-S.panX,e.clientY-S.panY];
      c.setPointerCapture(e.pointerId);return;}
    const hit=areaAt(p.x,p.y);if(hit){selectArea(hit.id);return;}
    S.dragging=true;S.box=[p.x,p.y,p.x,p.y];c.setPointerCapture(e.pointerId);};
  c.onpointermove=e=>{if(S.panning){S.panX=e.clientX-S.panStart[0];
    S.panY=e.clientY-S.panStart[1];applyView();return;}
    const p=canvasPoint(e,c);if(S.handle){const r=S.regions.find(x=>x.id===S.selected);
      if(r)r[S.handle]=nearestContour(r,p);drawOverlay();return;}
    if(S.vertex){const r=S.regions.find(x=>x.id===S.selected);
      r.thumbnail[S.vertex.ring][S.vertex.index]=[p.x,p.y];drawAreas();return;}
    if(S.dragging){S.box[2]=p.x;S.box[3]=p.y;drawOverlay();}
    else if(S.rotating){angleFromPoint(p.x,p.y);drawDial();}};
  c.onpointerup=()=>{const changed=S.dragging||S.rotating||S.vertex||S.handle;
    S.dragging=false;S.rotating=false;S.panning=false;S.vertex=null;S.handle=null;
    if(changed)renderNow().catch(e=>status(e.message));};
  d.onpointerdown=e=>{if(!dialHit(e))return;
    S.rotating=true;d.setPointerCapture(e.pointerId);angleFromEvent(e,d);};
  d.onpointermove=e=>{if(S.rotating)angleFromEvent(e,d);};
  d.onpointerup=()=>{if(S.rotating){S.rotating=false;renderNow();}}; } 
function applyView() {
  $('imageStage').style.transform = `translate(${S.panX}px,${S.panY}px) scale(${S.zoom})`; }
function drawSelectedContour(ctx,r) {
  if(!r.thumbnail?.length)return;
  const scale=S.dpr*S.zoom; ctx.strokeStyle=r.enabled?'#ffe37d':'#ff6f78';
  ctx.fillStyle=ctx.strokeStyle;ctx.lineWidth=1.5/scale;ctx.setLineDash([]);
  r.thumbnail.forEach(ring=>{if(ring.length<2)return;ctx.beginPath();
    ring.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));
    ctx.closePath();ctx.stroke();ring.forEach(p=>{ctx.beginPath();
      ctx.arc(p[0],p[1],2/scale,0,Math.PI*2);ctx.fill();});});
}
function drawNodes(ctx,r) {
  const size=3/(S.dpr*S.zoom); ctx.fillStyle='#ffd166';
  r.thumbnail?.forEach(g=>g.forEach(p=>
    ctx.fillRect(p[0]-size/2,p[1]-size/2,size,size)));
}
function drawObjectThumb(canvas, selected) {
  const ctx=canvas.getContext('2d'), sx=canvas.width/S.width, sy=canvas.height/S.height;
  ctx.clearRect(0,0,canvas.width,canvas.height); ctx.lineJoin='round';
  S.regions.forEach(r=>(r.thumbnail||[]).forEach(ring=>{
    if(ring.length<3)return; ctx.beginPath();
    ring.forEach((p,i)=>i?ctx.lineTo(p[0]*sx,p[1]*sy):ctx.moveTo(p[0]*sx,p[1]*sy));
    ctx.closePath(); ctx.fillStyle=r.id===selected?'#ffd166':'#526174';
    ctx.globalAlpha=r.id===selected?1:.48; ctx.fill(); })); ctx.globalAlpha=1;
}
function dstPoint(x,y,wm,hm) {
  return [(x/10/wm+.5)*S.width,(.5-y/10/hm)*S.height];
}
function drawDstPaths(ctx) {
  const wm=Number($('widthMm').value)||92,hm=Number($('heightMm').value)||61;
  const px=1/(S.dpr*S.zoom);ctx.lineWidth=px;ctx.lineCap='round';
  ctx.strokeStyle='rgba(255,191,105,.45)';ctx.globalAlpha=.55;
  ctx.setLineDash([3*px,3*px]);
  S.dstEvents.filter(p=>['jump','trim'].includes(p.kind)).forEach(p=>{
    const [x0,y0]=dstPoint(p.x0,p.y0,wm,hm),[x1,y1]=dstPoint(p.x1,p.y1,wm,hm);
    ctx.beginPath();ctx.moveTo(x0,y0);ctx.lineTo(x1,y1);ctx.stroke();
  });
  ctx.globalAlpha=1;ctx.setLineDash([]);
  S.dstPaths.forEach(p=>{
    const [x0,y0]=dstPoint(p.x0,p.y0,wm,hm),[x1,y1]=dstPoint(p.x1,p.y1,wm,hm);
    ctx.strokeStyle=S.palette[p.color]||'#61e7c0';
    ctx.beginPath();ctx.moveTo(x0,y0);ctx.lineTo(x1,y1);ctx.stroke();
    ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();
    ctx.arc(x1,y1,1.2*px,0,Math.PI*2);ctx.fill();
  });
}

// W23: изоляция области (подсветка карточки) и панель пропусков из W20 (stats.skipped)
const SKIP_REASONS={empty_area:'пустая область',no_stitches:'нет стежков'};
function isolateRegion(id){ S.isolated = S.isolated===id ? null : id; drawAreas(); }
function renderDiagnostics(skipped){
  const panel=$('diagnosticsPanel'); if(!panel) return;
  const items=Array.isArray(skipped)?skipped:[]; panel.replaceChildren();
  const head=document.createElement('strong');
  head.textContent=items.length?`Пропущено: ${items.length}`:'Пропусков нет'; panel.append(head);
  items.forEach(s=>{ const row=document.createElement('div');
    row.textContent=`область ${s.rid} · ${SKIP_REASONS[s.reason]||s.reason}`; panel.append(row); });
}
