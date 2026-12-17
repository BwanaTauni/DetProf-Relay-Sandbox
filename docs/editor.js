// Object cards, contour editing, and canvas overlays.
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
  $('angleValue').textContent = `${r.angle}°`; drawAreas(); renderNow(); } 
function contourVertex(p,r) {
  let best=null, dist=12*S.width/$('overlay').getBoundingClientRect().width;
  (r.thumbnail||[]).forEach((ring,ri)=>ring.forEach((v,vi)=>{
    const d=Math.hypot(v[0]-p.x,v[1]-p.y);
    if(d<dist){best={ring:ri,index:vi};dist=d;}})); return best;
}

function bindCanvasPointer() {
  const c=$('overlay'), d=$('angleDial');
  c.onpointerdown=e=>{const p=canvasPoint(e,c),r=S.regions.find(x=>x.id===S.selected);
    if(S.editContour&&r&&(S.vertex=contourVertex(p,r))){c.setPointerCapture(e.pointerId);return;}
    if(r&&handleHit(p,r)){ S.rotating=true;c.setPointerCapture(e.pointerId);return;}
    if(e.altKey||e.button===1||!$('selectBox').classList.contains('active')){
      S.panning=true;S.panStart=[e.clientX-S.panX,e.clientY-S.panY];
      c.setPointerCapture(e.pointerId);return;}
    const hit=areaAt(p.x,p.y);if(hit){toggleArea(hit.id);return;}
    S.dragging=true;S.box=[p.x,p.y,p.x,p.y];c.setPointerCapture(e.pointerId);};
  c.onpointermove=e=>{if(S.panning){S.panX=e.clientX-S.panStart[0];
    S.panY=e.clientY-S.panStart[1];applyView();return;}
    const p=canvasPoint(e,c);if(S.vertex){const r=S.regions.find(x=>x.id===S.selected);
      r.thumbnail[S.vertex.ring][S.vertex.index]=[p.x,p.y];drawAreas();return;}
    if(S.dragging){S.box[2]=p.x;S.box[3]=p.y;drawOverlay();}
    else if(S.rotating){angleFromPoint(p.x,p.y);drawDial();}};
  c.onpointerup=()=>{const changed=S.dragging||S.rotating||S.vertex;
    S.dragging=false;S.rotating=false;S.panning=false;S.vertex=null;
    if(changed)renderNow().catch(e=>status(e.message));};
  d.onpointerdown=e=>{if(!dialHit(e))return;
    S.rotating=true;d.setPointerCapture(e.pointerId);angleFromEvent(e,d);};
  d.onpointermove=e=>{if(S.rotating)angleFromEvent(e,d);};
  d.onpointerup=()=>{if(S.rotating){S.rotating=false;renderNow();}}; } 
function applyView() {
  $('imageStage').style.transform = `translate(${S.panX}px,${S.panY}px) scale(${S.zoom})`; }
function drawNodes(ctx,r) {
  ctx.fillStyle='#ffd166';
  r.thumbnail?.forEach(g=>g.forEach(p=>ctx.fillRect(p[0]-2,p[1]-2,4,4)));
}
function drawObjectThumb(canvas, selected) {
  const ctx=canvas.getContext('2d'), sx=canvas.width/S.width, sy=canvas.height/S.height;
  ctx.clearRect(0,0,canvas.width,canvas.height); ctx.lineJoin='round';
  S.regions.forEach(r=>(r.thumbnail||[]).forEach(ring=>{
    if(ring.length<3)return; ctx.beginPath();
    ring.forEach((p,i)=>i?ctx.lineTo(p[0]*sx,p[1]*sy):ctx.moveTo(p[0]*sx,p[1]*sy));
    ctx.closePath(); ctx.fillStyle=r.id===selected?'#ffd166':'#526174';
    ctx.globalAlpha=r.id===selected?1:.48; ctx.fill(); })); ctx.globalAlpha=1;
  if(!S.regions.some(r=>r.thumbnail?.length)) { const r=S.regions.find(x=>x.id===selected);
    if(r){ctx.strokeStyle='#ffd166';ctx.lineWidth=3;ctx.strokeRect(r.bbox[0]*sx,r.bbox[1]*sy,
      (r.bbox[2]-r.bbox[0])*sx,(r.bbox[3]-r.bbox[1])*sy);} }
}
function drawDstPaths(ctx) {
  ctx.lineWidth=1.2; ctx.lineCap='round';
  const wm=Number($('widthMm').value)||92, hm=Number($('heightMm').value)||61;
  S.dstPaths.forEach(p=>{
    const x0=(p.x0/10/wm+.5)*S.width, y0=(.5-p.y0/10/hm)*S.height;
    const x1=(p.x1/10/wm+.5)*S.width, y1=(.5-p.y1/10/hm)*S.height;
    if(p.kind==='trim')return ctx.fillRect(x1,y1,4,4);
    ctx.strokeStyle=String(p.kind).includes('jump')?'#ffbf69':'#61e7c0';
    ctx.setLineDash(ctx.strokeStyle==='#ffbf69'?[3,3]:[]);
    ctx.beginPath(); ctx.moveTo(x0,y0); ctx.lineTo(x1,y1); ctx.stroke(); }); ctx.setLineDash([]);
}
