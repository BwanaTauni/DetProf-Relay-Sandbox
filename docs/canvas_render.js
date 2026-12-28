/* DetProf canvas_render.js — W36: нативный Canvas 2D рендерер превью (web_canvas_render).
 * Одно координатное пространство: мировые координаты = пиксели плана (width x height из /api/plan_data).
 * Zoom и pan меняют только матрицу вида; слои, режимы и Before/After не пересчитывают данные.
 * API: DetProfCanvas.createRenderer(canvas, options) -> { setData, setLayers, setMode, setSplit,
 *      fit, zoomBy, resize, getView, redraw, destroy }.
 */
(function (root) {
  'use strict';

  const FABRIC = '#f3efe6';
  const BACKDROP = '#d9d4c7';
  const JUMP_COLOR = '#d9342b';
  const TRIM_COLOR = '#1e6fd9';
  const CHANGE_COLOR = '#0b8d77';
  const TRIM_ARM = 1.6;   // полудлина крестика обрезки, мировые px
  const NEEDLE = 0.35;    // полуразмер точки иглы, мировые px
  const MIN_ZOOM = 0.5;   // относительно вписанного вида
  const MAX_ZOOM = 50;
  const DEFAULT_LAYERS = { fabric: true, source: true, stitches: true, underlay: true,
                           jumps: false, trims: false, needles: false };

  function rgbOf(hex) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || '');
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [136, 136, 136];
  }

  // t < 0 — затемнение к черному, t > 0 — осветление к белому
  function mixColor(hex, t, alpha) {
    const c = rgbOf(hex).map(v => Math.round(t < 0 ? v * (1 + t) : v + (255 - v) * t));
    return 'rgba(' + c.join(',') + ',' + (alpha === undefined ? 1 : alpha) + ')';
  }

  function addTrim(path, x, y) {
    path.moveTo(x - TRIM_ARM, y - TRIM_ARM); path.lineTo(x + TRIM_ARM, y + TRIM_ARM);
    path.moveTo(x + TRIM_ARM, y - TRIM_ARM); path.lineTo(x - TRIM_ARM, y + TRIM_ARM);
  }

  function sourcePath(shape) {
    const path = new Path2D();
    for (const ring of shape.polygons || []) {
      ring.forEach(([x, y], i) => (i ? path.lineTo(x, y) : path.moveTo(x, y)));
      path.closePath();
    }
    return { path, color: shape.color, rule: shape.fill_rule === 'evenodd' ? 'evenodd' : 'nonzero' };
  }

  function addItem(cache, item) {
    const [kind, x0, y0, x1, y1, cid] = item;
    if (kind === 'jump') { cache.jumps.moveTo(x0, y0); cache.jumps.lineTo(x1, y1); return; }
    if (kind === 'trim') { addTrim(cache.trims, x1, y1); return; }
    const bucket = kind === 'underlay' ? cache.underlay : cache.stitch;
    if (!bucket.has(cid)) bucket.set(cid, new Path2D());
    const path = bucket.get(cid);
    path.moveTo(x0, y0); path.lineTo(x1, y1);
    cache.needles.rect(x0 - NEEDLE, y0 - NEEDLE, 2 * NEEDLE, 2 * NEEDLE);
    cache.needles.rect(x1 - NEEDLE, y1 - NEEDLE, 2 * NEEDLE, 2 * NEEDLE);
  }

  // Однократная сборка путей по цветам и типам: кадр тогда стоит O(число цветов), а не O(стежков)
  function buildCache(data) {
    const palette = data.palette || [];
    const cache = { colorOf: cid => palette[cid] || '#888888', stitch: new Map(), underlay: new Map(),
                    source: [], jumps: new Path2D(), trims: new Path2D(), needles: new Path2D() };
    for (const shape of data.source || []) cache.source.push(sourcePath(shape));
    for (const item of data.stitches || []) addItem(cache, item);
    return cache;
  }

  function buildMachineCache(data, art) {
    const scale = 10 * Number(data.machine_mm_per_px);
    if (!Array.isArray(data.machine_events) || !Number.isFinite(scale) || scale <= 0) return null;
    const ox = data.width / 2, oy = data.height / 2;
    const cache = {source: art.source, colorOf: art.colorOf, runs: [], jumps: new Path2D(),
                   trims: new Path2D(), changes: new Path2D(), needles: new Path2D()};
    for (const [kind, mx0, my0, mx1, my1, cid] of data.machine_events) {
      const x0 = ox + mx0 / scale, y0 = oy - my0 / scale;
      const x1 = ox + mx1 / scale, y1 = oy - my1 / scale;
      if (kind === 'jump') { cache.jumps.moveTo(x0, y0); cache.jumps.lineTo(x1, y1); continue; }
      if (kind === 'trim') { addTrim(cache.trims, x1, y1); continue; }
      if (kind === 'color') {
        const p = cache.changes, a = TRIM_ARM * 1.4;
        p.moveTo(x1, y1-a); p.lineTo(x1+a, y1); p.lineTo(x1, y1+a); p.lineTo(x1-a, y1); p.closePath();
        continue;
      }
      if (kind !== 'stitch' && kind !== 'underlay') continue;
      // Contiguous runs, not a map by color: keep the actual needle order and overpainting.
      let run = cache.runs[cache.runs.length - 1];
      if (!run || run.cid !== cid || run.kind !== kind) {
        run = {cid, kind, path: new Path2D()}; cache.runs.push(run);
      }
      run.path.moveTo(x0, y0); run.path.lineTo(x1, y1);
      cache.needles.rect(x1 - NEEDLE, y1 - NEEDLE, 2 * NEEDLE, 2 * NEEDLE);
    }
    return cache;
  }

  function selectCache(R) {
    if (R.mode !== 'dst') { R.cache = R.artCache; return; }
    if (!R.machineCache && R.data && R.artCache) R.machineCache = buildMachineCache(R.data, R.artCache);
    R.cache = R.machineCache; // Never represent A as actual machine output.
  }

  function setWorld(R) {
    R.ctx.setTransform(R.dpr * R.s, 0, 0, R.dpr * R.s, R.dpr * R.tx, R.dpr * R.ty);
  }

  function paintFabric(R) {
    if (R.mode === 'line') {
      R.ctx.fillStyle = FABRIC; R.ctx.fillRect(0, 0, R.w, R.h);
      return;
    }
    if (!R.weave) {
      const tile = document.createElement('canvas');
      tile.width = 6; tile.height = 6;
      const g = tile.getContext('2d');
      g.fillStyle = FABRIC; g.fillRect(0, 0, 6, 6);
      g.fillStyle = 'rgba(120,100,70,0.12)'; g.fillRect(0, 0, 6, 2); g.fillRect(3, 3, 3, 3);
      R.weave = R.ctx.createPattern(tile, 'repeat');
    }
    R.ctx.fillStyle = R.weave;
    R.ctx.fillRect(0, 0, R.w, R.h);
  }

  function paintSource(R, fill) {
    const ctx = R.ctx;
    for (const src of R.cache.source) {
      if (fill) { ctx.fillStyle = mixColor(src.color, 0, 0.22); ctx.fill(src.path, src.rule); }
      ctx.strokeStyle = mixColor(src.color, -0.4, 0.85);
      ctx.lineWidth = 1 / R.s;
      ctx.stroke(src.path);
    }
  }

  // Объёмная нить: тень, основной тон и блик со сдвигом — три прохода по одному пути
  function threadPass(ctx, path, color, width) {
    ctx.strokeStyle = mixColor(color, -0.5); ctx.lineWidth = width * 1.3; ctx.stroke(path);
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke(path);
    ctx.save();
    ctx.translate(-width * 0.18, -width * 0.18);
    ctx.strokeStyle = mixColor(color, 0.5); ctx.lineWidth = width * 0.35; ctx.stroke(path);
    ctx.restore();
  }

  function paintGroups(R, groups, alpha, width, volumetric) {
    const ctx = R.ctx;
    ctx.save();
    ctx.globalAlpha = alpha; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (const [cid, path] of groups) {
      const color = R.cache.colorOf(cid);
      if (volumetric) threadPass(ctx, path, color, width);
      else { ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke(path); }
    }
    ctx.restore();
  }

  function paintStitches(R) {
    if (R.cache.runs) {
      const ctx = R.ctx;
      ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      for (const run of R.cache.runs) {
        const under = run.kind === 'underlay';
        if (!(under ? R.layers.underlay : R.layers.stitches)) continue;
        ctx.globalAlpha = under ? 0.45 : 1;
        ctx.strokeStyle = R.cache.colorOf(run.cid);
        ctx.lineWidth = R.threadWidth * (under ? 0.8 : 1); ctx.stroke(run.path);
      }
      ctx.restore(); return;
    }
    const volumetric = R.mode === 'photo';
    const width = volumetric ? R.threadWidth : 1 / R.s;
    if (R.layers.underlay) paintGroups(R, R.cache.underlay, 0.45, width * 0.8, false);
    if (R.layers.stitches) paintGroups(R, R.cache.stitch, 1, width, volumetric);
  }

  function paintOverlays(R) {
    const ctx = R.ctx, { cache, layers, s } = R;
    ctx.save();
    if (layers.jumps) {
      ctx.strokeStyle = JUMP_COLOR; ctx.lineWidth = 0.8 / s; ctx.setLineDash([3 / s, 3 / s]);
      ctx.stroke(cache.jumps);
      ctx.setLineDash([]);
    }
    if (layers.trims) {
      if (cache.changes) { ctx.strokeStyle = CHANGE_COLOR; ctx.lineWidth = 1 / s; ctx.stroke(cache.changes); }
      ctx.strokeStyle = TRIM_COLOR; ctx.lineWidth = 1 / s; ctx.stroke(cache.trims);
    }
    if (layers.needles) { ctx.fillStyle = '#111111'; ctx.fill(cache.needles); }
    ctx.restore();
  }

  function paintAfter(R) {
    if (R.layers.fabric) paintFabric(R);
    if (R.layers.source) paintSource(R, false);
    paintStitches(R);
    paintOverlays(R);
  }

  // Before/After: левая часть экрана — исходник, правая — вышивка; обе в одной мировой системе
  function paintBeforeClipped(R) {
    const ctx = R.ctx, x = Math.round(R.split * R.canvas.width);
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.beginPath(); ctx.rect(0, 0, x, R.canvas.height); ctx.clip();
    setWorld(R);
    if (R.layers.fabric) paintFabric(R);
    if (R.layers.source) paintSource(R, true);
    ctx.restore();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(x - 1, 0, 2, R.canvas.height);
  }

  function paintFrame(R) {
    const ctx = R.ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = BACKDROP;
    ctx.fillRect(0, 0, R.canvas.width, R.canvas.height);
    if (!R.cache) return;
    setWorld(R);
    if (R.split !== null && R.split >= 1) { // W45: при 100% Before закрывает холст; вышивка рисуется один раз поверх
      paintBeforeClipped(R); setWorld(R); paintStitches(R); paintOverlays(R);
    } else {
      paintAfter(R);
      if (R.split !== null) paintBeforeClipped(R);
    }
  }

  function measure(R) {
    const r = R.canvas.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    const changed = r.width !== R.cssW || r.height !== R.cssH;
    R.dpr = root.devicePixelRatio || 1;
    R.cssW = r.width; R.cssH = r.height;
    R.canvas.width = Math.round(r.width * R.dpr);
    R.canvas.height = Math.round(r.height * R.dpr);
    return changed;
  }

  function fitView(R) {
    if (!R.cache || !R.cssW) return;
    const pad = 16;
    R.fit = Math.max(Math.min((R.cssW - 2 * pad) / R.w, (R.cssH - 2 * pad) / R.h), 1e-6);
    R.s = R.fit;
    R.tx = (R.cssW - R.w * R.s) / 2;
    R.ty = (R.cssH - R.h * R.s) / 2;
    R.touched = false;
  }

  function zoomAt(R, factor, cx, cy) {
    const next = Math.min(R.fit * MAX_ZOOM, Math.max(R.fit * MIN_ZOOM, R.s * factor));
    const ratio = next / R.s;
    R.tx = cx - (cx - R.tx) * ratio;
    R.ty = cy - (cy - R.ty) * ratio;
    R.s = next; R.touched = true;
  }

  function markDirty(R) {
    if (R.raf) return;
    R.raf = root.requestAnimationFrame(() => { R.raf = 0; if (!R.dead) paintFrame(R); });
  }

  function localPoint(R, e) {
    const r = R.canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  function attachInput(R) {
    const c = R.canvas;
    c.style.touchAction = 'none';
    c.addEventListener('wheel', e => {
      e.preventDefault();
      if (R.drag || R.dead) return;
      const p = localPoint(R, e);
      zoomAt(R, Math.exp(-e.deltaY * 0.0015), p.x, p.y);
      markDirty(R);
    }, { passive: false });
    function finish(e, cancel) {
      if (R.tool && e) e.stopPropagation();
      const g = R.drag;
      if (!g || (e && g.id !== e.pointerId)) return;
      R.drag = null;
      if (c.hasPointerCapture?.(g.id)) c.releasePointerCapture(g.id);
      if (g.edit) g.edit.end(cancel, e);
      c.style.cursor = '';
    }
    R.cancel = () => finish(null, true);
    c.addEventListener('pointerdown', e => {
      // The editor owns the entire stream, including the click on release.
      if (R.tool) e.stopPropagation();
      if (R.dead || R.drag || (e.button !== 0 && e.button !== 1)) return;
      const edit = R.tool?.(e);
      R.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, edit };
      c.setPointerCapture(e.pointerId);
      c.style.cursor = edit ? 'crosshair' : 'grabbing';
    });
    c.addEventListener('pointermove', e => {
      const g = R.drag;
      if (!g || g.id !== e.pointerId) return;
      if (g.edit) return g.edit.move(e);
      R.tx += e.clientX - g.x; R.ty += e.clientY - g.y;
      g.x = e.clientX; g.y = e.clientY;
      R.touched = true; markDirty(R);
    });
    c.addEventListener('pointerup', e => finish(e, false));
    c.addEventListener('pointercancel', e => finish(e, true));
    c.addEventListener('lostpointercapture', e => finish(e, true));
    root.addEventListener?.('blur', R.cancel);
  }

  function createRenderer(canvas, options) {
    const opts = Object.assign({ mode: 'photo', threadWidth: 2.2, split: null }, options || {});
    const R = {
      canvas, ctx: canvas.getContext('2d'), cache: null, artCache: null, machineCache: null, data: null, w: 1, h: 1,
      layers: Object.assign({}, DEFAULT_LAYERS), mode: opts.mode, threadWidth: opts.threadWidth,
      split: null, weave: null, raf: 0, dead: false, drag: null, touched: false,
      s: 1, tx: 0, ty: 0, fit: 1, dpr: 1, cssW: 0, cssH: 0, ro: null,
    };
    attachInput(R);
    const api = {
      setPointerTool(tool) { R.cancel(); R.tool = tool; },
      cancelPointer() { R.cancel(); },
      setData(data, preserveView = false) {
        R.cancel();
        const d = data || {};
        const previous = preserveView && R.cache && R.cssW && R.fit ? {
          x: (R.cssW/2-R.tx)/(R.s*R.w), y: (R.cssH/2-R.ty)/(R.s*R.h),
          zoom: R.s/R.fit, touched: R.touched} : null;
        R.data = d; R.artCache = buildCache(d); R.machineCache = null;
        R.w = d.width || 1; R.h = d.height || 1; selectCache(R);
        R.weave = null; measure(R); fitView(R);
        if (previous && R.cache) {
          R.s = R.fit * previous.zoom;
          R.tx = R.cssW/2 - previous.x*R.w*R.s; R.ty = R.cssH/2 - previous.y*R.h*R.s;
          R.touched = previous.touched;
        }
        paintFrame(R);
      },
      setLayers(patch) { Object.assign(R.layers, patch || {}); paintFrame(R); },
      setMode(mode) {
        R.cancel(); R.mode = ['line', 'dst'].includes(mode) ? mode : 'photo';
        selectCache(R); paintFrame(R);
      },
      setSplit(frac) {
        R.split = frac === null || frac === undefined ? null : Math.min(1, Math.max(0, frac));
        paintFrame(R);
      },
      fit() { fitView(R); paintFrame(R); },
      zoomBy(factor) { zoomAt(R, factor, R.cssW / 2, R.cssH / 2); markDirty(R); },
      resize() { if (measure(R) && !R.touched) fitView(R); paintFrame(R); },
      getView() { return { scale: R.s, tx: R.tx, ty: R.ty, fit: R.fit }; },
      redraw() { paintFrame(R); },
      destroy() {
        R.cancel(); root.removeEventListener?.('blur', R.cancel);
        R.dead = true;
        if (R.raf) root.cancelAnimationFrame(R.raf);
        if (R.ro) R.ro.disconnect();
      },
    };
    if (typeof root.ResizeObserver === 'function') {
      R.ro = new root.ResizeObserver(() => api.resize());
      R.ro.observe(canvas);
    }
    return api;
  }

  const DetProfCanvas = { createRenderer, buildCache, DEFAULT_LAYERS };
  root.DetProfCanvas = DetProfCanvas;
  if (typeof module !== 'undefined' && module.exports) module.exports = DetProfCanvas;
})(typeof window !== 'undefined' ? window : globalThis);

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
