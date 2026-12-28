// A drawing is a request-local overlay. Keep the captured high-quality input for export.
(() => {
  let session = null, generation = 0;
  const originalRequest = requestData, reset = resetCanvas;
  const slot = document.querySelector('.selection-tools span');
  slot.replaceChildren();
  function button(id, label, click) {
    const b = document.createElement('button');
    b.id = id; b.type = 'button'; b.className = 'tool'; b.textContent = label;
    b.onclick = click; slot.append(b); return b;
  }
  const begin = button('drawRect','▭ Прямоугольник',open);
  const apply = button('drawApply','Добавить',commit);
  const cancel = button('drawCancel','Отмена',close);
  const undo = button('drawUndo','Отменить добавление',close);
  const controls = '.sidebar input,.sidebar select,.sidebar button:not(.tab):not([data-export]),#allAreas,#selectBox';
  function sync() {
    begin.hidden = !!session;
    apply.hidden = cancel.hidden = !session || !!session.done;
    undo.hidden = !session?.done;
    apply.disabled = !session?.rect || !!session.busy;
    for (const b of [begin,apply,cancel,undo]) b.style.display = b.hidden ? 'none' : '';
    for (const el of document.querySelectorAll(controls+',#areaList,#angleDial,#spoolOrder')) {
      if (session && !el.inert) { el.inert = true; el.dataset.drawLock = '1'; }
      if (!session && el.dataset.drawLock) { el.inert = false; delete el.dataset.drawLock; }
    }
    for (const el of document.querySelectorAll('[data-export],.view-modes button'))
      el.inert = !!session && !session.done;
    drawOverlay();
  }
  function close() {
    const old = session;
    if (!old) return;
    session = null; generation++;
    renderer.cancelPointer();
    if (old.done) {
      setPlan(old.plan,true); S.machineKey = old.key;
      $('techSummary').textContent = old.summary;
    }
    sync(); status('Добавление отменено');
  }
  resetCanvas = () => { close(); reset(); };
  requestData = () => session?.done ? session.request : originalRequest();
  async function open() {
    if (!S.server || !S.regions.length || S.renderAbort || S.editContour || S.viewMode==='dst')
      return status('Нужен загруженный SVG в режиме просмотра линий или нити');
    renderer.cancelPointer();
    const input = structuredClone(originalRequest());
    const tag = ++generation;
    try {
      await withProgress('Проверка плана…',()=>renderNow(true));
      if (tag!==generation) return;
      const base = S.plan?.drawing_base_v1;
      if (!base || !S.machineKey) return status('Для этого макета рисование недоступно');
      session = {base,input,plan:S.plan,key:S.machineKey,summary:$('techSummary').textContent};
      sync(); hint();
    } catch (err) { if (tag===generation) status(err.message); }
  }
  function hint() {
    status('Протяните рамку в свободном месте · татами · '+session.base.last_rgb);
  }
  function paint(ctx) {
    if (!session?.rect || session.done) return;
    const [x,y,u,v] = session.rect, k = 1/renderer.getView().scale;
    ctx.save(); ctx.strokeStyle = session.base.last_rgb; ctx.lineWidth = 2*k;
    ctx.fillStyle = session.base.last_rgb+'44';
    ctx.fillRect(x*S.width,y*S.height,(u-x)*S.width,(v-y)*S.height);
    ctx.strokeRect(x*S.width,y*S.height,(u-x)*S.width,(v-y)*S.height);
    ctx.restore();
  }
  function start(e) {
    const s = session;
    if (s.done || s.busy) return null;
    const a = worldPoint(e);
    generation++; s.checked = s.rect = null; sync();
    function move(ev) {
      if (s!==session) return;
      const b = worldPoint(ev);
      s.rect = [Math.min(a.x,b.x)/S.width,Math.min(a.y,b.y)/S.height,
        Math.max(a.x,b.x)/S.width,Math.max(a.y,b.y)/S.height];
      drawOverlay();
    }
    function end(abort,ev) {
      if (s!==session) return;
      if (abort) { s.rect = null; sync(); return; }
      move(ev);
      s.request = {...s.input,drawing_v1:{snapshot:s.base.snapshot,id:'draw-1',rect:s.rect,rgb:s.base.last_rgb}};
      sync(); check(s,false);
    }
    return {move,end};
  }
  async function check(s,accept) {
    const revision = ++generation;
    s.busy = accept; sync();
    status('Проверка маршрута…');
    try {
      const result = s.checked || await post('/api/render',s.request);
      if (revision!==generation || session!==s || S.plan!==s.plan) return;
      const d = result.drawing_result_v1;
      if (!d || d.snapshot!==s.base.snapshot || d.id!=='draw-1') throw Error('drawing_stale');
      s.checked = result;
      if (!accept) return status('Можно добавить · нить '+s.base.last_rgb);
      s.done = true;
      setPlan(d.plan_data,true);
      S.machineKey = machineDataKey();
      $('techSummary').textContent = result.tech.stitches+' стежков · добавлен прямоугольник';
      status('Добавлено · для других правок сначала отмените добавление');
    } catch (err) {
      if (revision!==generation || session!==s) return;
      s.rect = s.checked = null;
      status('Без изменений · '+err.message+' · попробуйте другое место');
    } finally {
      if (revision===generation && session===s) { s.busy = false; sync(); }
    }
  }
  function commit() {
    if (session?.rect && !session.done && !session.busy) check(session,true);
  }
  window.addEventListener('keydown',e=>{if (e.code==='Escape' && !session?.done) close();});
  window.rectangleTool = {active:()=>!!session,start,paint};
  sync();
})();
