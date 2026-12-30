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
  label.after(mode);select.onchange=()=>renderNow().catch(e=>status(e.message));
  mode.onchange=()=>{syncAutoTypes({regions:[]});drawAreas();select.onchange();};
  const pin=Object.assign(document.createElement('input'),{id:'typePin',type:'checkbox',disabled:true});
  const field=document.createElement('label');field.className='field';
  field.append(pin,' Закрепить выбранный застил в авто');$('stitchType').parentElement.after(field);
  pin.onchange=()=>{const r=S.regions.find(x=>x.id===S.selected);
    if(r){if(pin.checked&&!setStitchType(r,displayedType(r)))return drawAreas();
      if(!pin.checked)r.type_override=false;renderNow().catch(e=>status(e.message));}};}
let autoTypes=new WeakMap();
function syncAutoTypes(plan) {
  autoTypes=new WeakMap();if($('digitizerMode').value!=='auto')return;
  for(const r of S.regions){const same=x=>x.shape_id===r.shape_id, matches=plan.regions.filter(same);
    if(r.shape_id!=null&&matches.length===1&&S.regions.filter(same).length===1&&matches[0].color===r.color)
      autoTypes.set(r,matches[0].type);}
}
function displayedType(r){return $('digitizerMode').value==='auto'?autoTypes.get(r)||'':r.type;}
function canChooseType(r){return !!r&&($('digitizerMode').value!=='auto'||autoTypes.has(r));}
function setStitchType(r,type){if(!canChooseType(r)||!type)return false;r.type=type;r.type_override=true;return true;}
function regionLabel(r) {
  if(r.is_background)return 'Фон (выкл.)';
  const [red,green,blue]=String(r.color||'').match(/[a-f0-9]{2}/gi)||[];
  const rgb=[red,green,blue].map(x=>parseInt(x||'00',16));
  const color=rgb[0]>150&&rgb[1]>85&&rgb[2]<150?'Золотой':
    rgb[0]>90&&rgb[1]<85&&rgb[2]<130?'Бордовый':'Нить';
  const type={tatami:'Татами',satin_straight:'Гладь',
    satin_curved:'Криволинейная гладь'}[displayedType(r)]||displayedType(r)||'Авто · неизвестно';
  return `${color} · ${type}`;
}
function drawAreas() {
  const pin=$('typePin'), selected=S.regions.find(r=>r.id===S.selected);
  if(pin){pin.disabled=!selected||(!selected.type_override&&!canChooseType(selected));
    pin.checked=selected?.type_override===true;pin.title=pin.checked&&displayedType(selected)!==selected.type
      ?'Запрошенное закрепление не применено; снимите флажок':'';}
  $('stitchType').disabled=!canChooseType(selected);$('stitchType').value=selected?displayedType(selected):'';
  const list=$('areaList'); list.replaceChildren(); S.regions.forEach(r=>{
    const card=document.createElement('article'); card.className='object-card';
    card.classList.toggle('selected',r.id===S.selected || S.group?.includes(r));
    if(r.id===S.selected)card.style.outline='2px solid #7de0b2';
    const thumb=document.createElement('canvas'); thumb.width=120; thumb.height=64;
    drawObjectThumb(thumb,r.id);
    const sw=document.createElement('i'); sw.className='swatch'; sw.style.background=r.color;
    const name=document.createElement('span'); name.textContent=regionLabel(r);
    const label=document.createElement('label');
    label.textContent=r.enabled?'Вышивать':'Пропустить';
    const check=document.createElement('input'); check.type='checkbox'; check.checked=r.enabled;
    check.onchange=()=>toggleArea(r.id); label.prepend(check);
    card.onclick=e=>{
      if(!label.contains(e.target)) chooseRegions([r],e,false);
    };
    const iso=document.createElement('button'); iso.type='button'; iso.className='text-button';
    iso.textContent=S.isolated===r.id?'Показать все':'Изолировать'; iso.onclick=e=>{e.stopPropagation();isolateRegion(r.id);};
    card.classList.toggle('isolated',S.isolated===r.id);
    card.append(thumb,sw,name,label,iso); list.append(card); }); drawOverlay(); }
function modifiesSelection(e) { return e.shiftKey || e.ctrlKey || e.metaKey; }
// Membership follows the live editor objects across redraws. Only the primary
// object owns handles and the stitch inspector. A new file clears both.
function chooseRegions(hits,event,frame) {
  let group=hits.slice(), active=hits[0];
  if (modifiesSelection(event)) {
    group=S.group.filter(r=>S.regions.includes(r));
    active=group.find(r=>r.id===S.selected);
    if (frame) {
      group=[...new Set([...group,...hits])];
    } else if (hits.length) {
      const r=hits[0];
      if (group.includes(r)) {
        group=group.filter(item=>item!==r);
        if (active===r) active=group.at(-1);
      } else { group.push(r); active=r; }
    }
  }
  active=active||group[0];
  S.group=group;
  S.selected=active?.id??null;
  if (active) {
    $('angleValue').textContent=active.angle+'°';
  } else $('angleValue').textContent='—';
  drawAreas(); drawDial();
}
function toggleArea(id) {
  const r = S.regions.find(x => x.id === id); if (!r) return;
  S.group=[r]; r.enabled = !r.enabled; S.selected = id;
  $('angleValue').textContent = `${r.angle}°`; drawAreas(); renderNow(); } 
function contourVertex(p,r) {
  let best=null, dist=10/renderer.getView().scale;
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
  const drawing = document.createElement('script');
  drawing.src = 'drawing.js?v=1';
  document.head.append(drawing);
  const baseDraw=drawOverlay;drawOverlay=()=>{
    baseDraw();
    if(S.viewMode==='dst')return;
    const ctx=$('overlay').getContext('2d');
    for(const r of S.group||[])if(S.regions.includes(r)&&r.id!==S.selected) drawSelectedContour(ctx,r);
    if (S.editContour) drawEditNodes(ctx);
    else {drawEntryExit();drawResize(ctx);}
    window.rectangleTool?.paint(ctx);
    if(S.box){
      const [x,y,u,v]=S.box;
      ctx.save();ctx.fillStyle='#47e4ff22';ctx.strokeStyle='#47e4ff';
      ctx.lineWidth=1/renderer.getView().scale;
      ctx.fillRect(x,y,u-x,v-y);ctx.strokeRect(x,y,u-x,v-y);ctx.restore();
    }
  };
  initFabricPreset();
  const old=requestData;requestData=()=>({...old(),
    fabric:$('fabricPreset').value,digitizer_mode:$('digitizerMode').value,
    // Box midpoints are drag targets only. Only a user-set handle may override the planned endpoint.
    regions:Object.fromEntries(S.regions.map(r=>[String(r.id),{...r}]))});
  const button=$('selectBox');
  button.textContent='◉ Выбор объекта';
  button.onclick=()=>{
    renderer.cancelPointer();
    button.textContent=button.classList.toggle('active')?'◉ Выбор объекта':'✥ Панорамирование';
  };
  document.querySelector('.panel-note span:last-child').textContent=
    'Клик/рамка · Shift/Ctrl группа · пробел панорама · колесо зум · □ размер от левого верха';
}
function marquee(start) {
  const p=worldPoint(start);
  function move(e) {
    if (!S.box && Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY)<=4) return;
    const q=worldPoint(e);
    S.box=[p.x,p.y,q.x,q.y]; drawOverlay();
  }
  function end(cancel,e) {
    if (!cancel) move(e);
    const box=S.box; S.box=null;
    if (cancel) return drawOverlay();
    const hits=box ? S.regions.filter(r=>{
      const [x,y,u,v]=r.bbox;
      return !r.is_background && x>=Math.min(p.x,box[2]) && u<=Math.max(p.x,box[2]) &&
        y>=Math.min(p.y,box[3]) && v<=Math.max(p.y,box[3]);
    }) : [areaAt(p.x,p.y)].filter(Boolean);
    chooseRegions(hits,start,!!box);
  }
  return {move,end};
}
function handleGesture(r,key,point) {
  const had=Object.hasOwn(r,key), original=r[key];
  let changed=false;
  function move(e) {
    if (S.selected!==r.id || !S.regions.includes(r)) return renderer.cancelPointer();
    const p=point(e);
    if (key==='angle') angleFromPoint(p.x,p.y);
    else { r[key]=nearestContour(r,p); drawOverlay(); }
    changed=true;
  }
  function end(cancel) {
    if (!changed) return;
    if (!S.regions.includes(r) || r.id!==S.selected) cancel=true;
    if (cancel) {
      if (had) r[key]=original; else delete r[key];
      if (key==='angle' && r.id===S.selected) $('angleValue').textContent=original+'°';
      drawOverlay(); drawDial();
    } else renderNow().catch(e=>status(e.message));
  }
  return {move,end};
}
// Bind editing only to a complete SVG polygon. A visible fragment cannot
// safely stand in for its hidden source. Keep eligibility out of the payload.
const editableFills=new WeakSet();
function samePolygon(a,b) {
  if (!a?.length || !b?.length || a.length!==b.length) return false;
  const near=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1])<.01;
  const k=b.findIndex(q=>near(a[0],q));
  return k>=0 && [1,-1].some(d=>a.every((p,i)=>near(p,b[(k+i*d+b.length)%b.length])));
}
// Neighbours only. Prove every boundary against the original before trusting a void.
const perforated=new WeakMap();
function registerHoles(r,polygons,plan) {
  const {ring,holes}=r.vector;
  if (polygons.length!==1+holes.length || r.thumbnail.length!==1) return;
  const extent=(g,i)=>g.reduce((v,p)=>Math.max(v,p[i]),0);
  const scale=[0,1].map(i=>extent(r.thumbnail[0],i)/extent(ring,i));
  if (!scale.every(k=>Number.isFinite(k) && k>0)) return;
  const project=g=>g.map(([x,y])=>[x*scale[0],y*scale[1]]);
  const outer=project(ring), voids=holes.map(project);
  if (!samePolygon(outer,r.thumbnail[0])) return;
  const unmatched=polygons.map(g=>g.length && g[0].every((x,i)=>x===g.at(-1)[i])?g.slice(0,-1):g);
  for (const boundary of [outer,...voids]) {
    const i=unmatched.findIndex(g=>samePolygon(g,boundary));
    if (i<0 || boundary.length<3) return;
    unmatched.splice(i,1);
  }
  const {width,height}=plan;
  const resize=g=>g.map(([x,y])=>[x*S.width/width,y*S.height/height]);
  perforated.set(r,()=>samePolygon(resize(outer),r.thumbnail[0])?voids.map(resize):null);
}
function registerEditableFills(plan) {
  if (!S.server || !plan.source?.length) return;
  for (const r of S.regions) {
    const polygons=plan.source[r.shape_id]?.polygons;
    if (r.is_background || !r.vector?.ring?.length || !polygons ||
        S.regions.filter(q=>q.shape_id===r.shape_id).length!==1) continue;
    if (r.vector.holes?.length) {
      registerHoles(r,polygons,plan);
      continue;
    }
    if (r.thumbnail.length!==1 || polygons.length!==1) continue;
    const source=polygons[0].slice();
    if (source[0][0]===source.at(-1)[0] && source[0][1]===source.at(-1)[1]) source.pop();
    if (samePolygon(r.thumbnail[0],source)) editableFills.add(r);
  }
}
function drawEditNodes(ctx) {
  const r=S.regions.find(x=>x.id===S.selected);
  if (!r || !editableFills.has(r)) return;
  const scale=renderer.getView().scale;
  const ring=S.vertex?.region===r ? S.vertex.preview : r.thumbnail[0];
  ctx.save();ctx.strokeStyle='#47e4ff';ctx.fillStyle='#132735';ctx.lineWidth=1.5/scale;
  ctx.beginPath();ring.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();ctx.stroke();
  for (const [x,y] of ring) {
    ctx.beginPath();ctx.arc(x,y,5/scale,0,Math.PI*2);ctx.fill();ctx.stroke();
  }
  ctx.restore();
}

// Only complete SVG fills can prove separation when their boxes overlap.
function ringsOverlap(a,b,cross,holes=[]) {
  function contains(poly,[x,y]) {
    let inside=false;
    poly.forEach(([u,v],i)=>{
      const [w,z]=poly[(i+1)%poly.length];
      if ((v>y)!==(z>y) && x<u+(w-u)*(y-v)/(z-v)) inside=!inside;
    });
    return inside;
  }
  function touches(b) {
    // Source JSON and world rings are rounded separately. Reject uncertain contact.
    const eps=.01;
    const apart=(x,y,u,v)=>Math.max(x,y)<Math.min(u,v)-eps || Math.max(u,v)<Math.min(x,y)-eps;
    const side=(p,q,r)=>{
      const v=cross(p,q,r);
      return Math.abs(v)<=eps*Math.hypot(q[0]-p[0],q[1]-p[1])?0:Math.sign(v);
    };
    return a.some((p,i)=>b.some((r,j)=>{
      const q=a[(i+1)%a.length],s=b[(j+1)%b.length];
      if (apart(p[0],q[0],r[0],s[0]) || apart(p[1],q[1],r[1],s[1])) return false;
      return side(p,q,r)*side(p,q,s)<=0 && side(r,s,p)*side(r,s,q)<=0;
    }));
  }
  if (touches(b) || contains(a,b[0])) return true;
  if (!contains(b,a[0])) return false;
  return !holes.some(h=>contains(h,a[0]) && !touches(h));
}

function validMove(r,ring) {
  if (!editableFills.has(r) || ring.length<3 || !ring.every(p=>p.every(Number.isFinite))) return false;
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  const n=ring.length;
  for (let i=0;i<n;i++) {
    const a=ring[i],b=ring[(i+1)%n];
    if (Math.hypot(a[0]-b[0],a[1]-b[1])<.1 || Math.abs(cross(a,b,ring[(i+2)%n]))<1e-6) return false;
    for (let j=i+2;j<n;j++) {
      if (!i && j===n-1) continue;
      const c=ring[j],d=ring[(j+1)%n];
      if (cross(a,b,c)*cross(a,b,d)<=0 && cross(c,d,a)*cross(c,d,b)<=0) return false;
    }
  }
  const xs=ring.map(p=>p[0]),ys=ring.map(p=>p[1]);
  const l=Math.min(...xs),t=Math.min(...ys),u=Math.max(...xs),v=Math.max(...ys);
  return l>=0 && t>=0 && u<=S.width && v<=S.height && !S.regions.some(q=>{
    const [x,y,X,Y]=q.bbox;
    if (q===r || q.is_background) return false;
    const holes=editableFills.has(q)?[]:perforated.get(q)?.();
    if (!holes || q.thumbnail?.length!==1) {
      if (!(x>u || X<l || y>v || Y<t)) return true;
      return !q.thumbnail?.length || q.thumbnail.some(g=>g.length<3 || ringsOverlap(ring,g,cross));
    }
    return ringsOverlap(ring,q.thumbnail[0],cross,holes);
  });
}

async function submitVertex(r,ring,transform) {
  const before=structuredClone(r), frame=S.thumbFrame;
  // The server maps handles relative to the submitted bbox. Move both together.
  if (transform) {
    for (const k of ['entry','exit']) if (r[k]) r[k]=transform(r[k]);
    r.bbox=[...transform(r.bbox.slice(0,2)),...transform(r.bbox.slice(2))];
  }
  r.thumbnail=[ring];
  try {
    await renderNow();
    if (!S.regions.includes(r)) return;
    const matches=S.plan.regions.filter(q=>q.shape_id===r.shape_id);
    const accepted=matches[0];
    if (matches.length!==1 || !samePolygon(r.thumbnail[0],accepted.thumbnail[0]))
      throw Error('Сервер не подтвердил контур');
    if (!transform) r.bbox=accepted.bbox.slice();
    r.area=accepted.area;r.vector=structuredClone(accepted.vector);
    if (S.machineKey) S.machineKey=machineDataKey();
    drawAreas();
  } catch (err) {
    if (!S.regions.includes(r)) return;
    const fx=S.width/frame.width,fy=S.height/frame.height;
    Object.assign(r,before);
    r.thumbnail=r.thumbnail.map(g=>g.map(([x,y])=>[x*fx,y*fy]));
    r.bbox=r.bbox.map((x,i)=>x*(i%2?fy:fx));
    r.area*=fx*fy;
    for(const k of ['entry','exit']) if(r[k]) r[k]=[r[k][0]*fx,r[k][1]*fy];
    drawAreas();await renderNow();status(err.message);
  }
}

function vertexTool(e,p,r) {
  const hit=contourVertex(p,r);
  if (!hit) return marquee(e);
  if (!editableFills.has(r) || !r.enabled || S.renderAbort) {
    status('Нужен целый видимый контур SVG и завершённый расчёт');
    return {move(){},end(){}};
  }
  const preview=r.thumbnail[0].slice();
  S.vertex={region:r,preview};
  function move(ev) {
    const q=worldPoint(ev);
    preview[hit.index]=[q.x,q.y];drawOverlay();
  }
  function end(cancel) {
    S.vertex=null;drawOverlay();
    if (cancel || S.selected!==r.id || !S.regions.includes(r) || S.renderAbort ||
        samePolygon(preview,r.thumbnail[0])) return;
    if (!validMove(r,preview)) return status('Недопустимый контур или пересечение границ объектов');
    withProgress('Пересчёт контура…',()=>submitVertex(r,preview)).catch(err=>status(err.message));
  }
  return {move,end};
}

function resizeTool(r,p,{x,y,w,h,ring}) {
  const original=r.thumbnail,frame=S.thumbFrame;
  let factor=1;
  const transform=([u,v])=>[x+(u-x)*factor,y+(v-y)*factor];
  function move(ev) {
    const q=worldPoint(ev);
    factor=1+((q.x-p.x)*w+(q.y-p.y)*h)/(w*w+h*h);
    const ok=factor>=.25 && factor<=4 && Math.min(w,h)*factor>=4;
    S.resize={region:r,ring:ok?ring.map(transform):ring,ok};
    status(ok?'Размер от левого верхнего угла · '+(factor*100).toFixed(1)+'%':'Вне диапазона 25–400% или слишком мало');
    drawOverlay();
  }
  function end(cancel) {
    const draft=S.resize;
    S.resize=null;drawOverlay();
    if (cancel || !draft || draft.region!==r || S.thumbFrame!==frame || original!==r.thumbnail ||
        !resizeBox(r) || S.selected!==r.id || S.renderAbort) return status('Размер не изменён');
    if (!draft.ok || samePolygon(draft.ring,ring)) return;
    if (!validMove(r,draft.ring)) return status('Вне поля или пересечение границ объектов');
    withProgress('Пересчёт размера…',()=>submitVertex(r,draft.ring,transform)).catch(err=>status(err.message));
  }
  return {move,end};
}

function canvasTool(e) {
  if (window.rectangleTool?.active()) {
    if (spacePan || e.altKey || e.button===1) return null;
    return window.rectangleTool.start(e);
  }
  if (spacePan || e.altKey || e.button===1 || S.viewMode==='dst' ||
      !$('selectBox').classList.contains('active')) return null;
  const p=worldPoint(e), r=S.regions.find(x=>x.id===S.selected);
  if (!r || modifiesSelection(e)) return marquee(e);
  if (S.editContour) return vertexTool(e,p,r);
  const box=resizeBox(r);
  if (box && !S.renderAbort && Math.hypot(p.x-box.x-box.w,p.y-box.y-box.h)*renderer.getView().scale<=9)
    return resizeTool(r,p,box);
  const [x,y,u,v]=r.bbox,a=r.angle*Math.PI/180;
  const points={angle:[(x+u)/2+34*Math.cos(a),(y+v)/2+34*Math.sin(a)],
    entry:entryPoint(r,'entry'),exit:entryPoint(r,'exit')};
  const dist=k=>Math.hypot(points[k][0]-p.x,points[k][1]-p.y);
  const key=Object.keys(points).sort((a,b)=>dist(a)-dist(b))[0];
  if (dist(key)*renderer.getView().scale<=10) return handleGesture(r,key,worldPoint);
  return marquee(e);
}

let spacePan=false;
function bindCanvasPointer() {
  const d=$('angleDial');
  renderer.setPointerTool(e=>{finish(true);return canvasTool(e);});
  let dial=null;
  function finish(cancel,e) {
    if (!dial || (e && dial.id!==e.pointerId)) return;
    const active=dial;dial=null;
    if(d.hasPointerCapture(active.id))d.releasePointerCapture(active.id);
    active.tool.end(cancel);
  }
  window.addEventListener('keydown',e=>{
    if (e.code==='Escape') {renderer.cancelPointer();finish(true);return;}
    if (e.code!=='Space'||e.target.isContentEditable||e.target.closest?.('input,textarea,select'))return;
    e.preventDefault();spacePan=true;
  });
  window.addEventListener('keyup',e=>{if(e.code==='Space')spacePan=false;});
  window.addEventListener('blur',()=>{spacePan=false;finish(true);});
  d.style.touchAction='none';
  d.onpointerdown=e=>{
    const r=S.regions.find(x=>x.id===S.selected);
    if (!r||dial||!dialHit(e)||e.button!==0) return;
    renderer.cancelPointer();
    const rect=d.getBoundingClientRect();
    const point=ev=>({x:(r.bbox[0]+r.bbox[2])/2+ev.clientX-rect.left-rect.width/2,
      y:(r.bbox[1]+r.bbox[3])/2+ev.clientY-rect.top-rect.height/2});
    dial={id:e.pointerId,tool:handleGesture(r,'angle',point)};
    d.setPointerCapture(e.pointerId);dial.tool.move(e);
  };
  d.onpointermove=e=>{if(dial?.id===e.pointerId)dial.tool.move(e);};
  d.onpointerup=e=>finish(false,e);
  d.onpointercancel=d.onlostpointercapture=e=>finish(true,e);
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
