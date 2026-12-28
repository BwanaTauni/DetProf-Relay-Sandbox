// Read-only overview of the current final B. No route reconstruction from the preview.
(() => {
  const box=document.createElement('section');
  box.id='preflight';
  box.setAttribute('aria-label','Проверка перед экспортом');
  box.innerHTML=`
    <style>
      #preflight {margin-top:16px;padding:12px;background:#111822;border:1px solid #384556;
        border-radius:10px;color:#dce5ee;font-size:12px;line-height:1.45}
      #preflight h3 {font-size:13px;margin:0 0 7px}
      #preflight [data-counts] {display:grid;grid-template-columns:repeat(2,1fr);gap:5px}
      #preflight [data-counts] div {background:#202b39;border-radius:5px;padding:6px 8px}
      #preflight b {display:block;font-size:16px;font-variant-numeric:tabular-nums;color:#89e6c1}
      #preflight summary {cursor:pointer;color:#89e6c1}
      #preflight details {margin:8px 0}
      #preflight [data-advice] {color:#ffcf8b;margin-top:7px}
      #preflight footer {font-size:11px;color:#bac6d5}
    </style>
    <h3>Перед экспортом</h3>
    <div role="status"></div><div data-counts></div>
    <div data-advice></div>
    <details><summary>Подробности маршрута</summary><div data-extra></div></details>
    <footer>Цифровая проверка. Для выпуска нужна калибровка Melco и контрольный отшив.</footer>`;
  document.querySelector('.export-heading').before(box);
  const get=sel=>box.querySelector(sel);
  const counts=get('[data-counts]'), advice=get('[data-advice]'), extra=get('[data-extra]');
  const log=new WeakMap();
  const unknown='неизвестно';
  function line(parent,text) {
    const row=document.createElement('div');
    row.textContent=text;
    parent.append(row);
    return row;
  }
  function measure(plan) {
    const events=plan?.machine_events, fmt=plan?.machine_format;
    if (!Array.isArray(events) || !Array.isArray(fmt) || fmt[0]!=='kind') return null;
    const c={stitch:0,underlay:0,jump:0,trim:0,color:0};
    let ties=0, joins=0, travel=0, longest=0;
    const xy=fmt.slice(1,5).join()==='x0,y0,x1,y1';
    for (const e of events) {
      if (!Array.isArray(e) || !Object.hasOwn(c,e[0])) return null;
      c[e[0]]++;
      if (e[0]==='jump') {
        if (!xy || e.length<5 || !e.slice(1,5).every(Number.isFinite)) travel=longest=NaN;
        else {
          const mm=Math.hypot(e[3]-e[1],e[4]-e[2])/10;
          travel+=mm; longest=Math.max(longest,mm);
        }
      }
      if (e[0]==='stitch' || e[0]==='underlay') {
        if (fmt[9]!=='tie' || typeof e[9]!=='boolean') ties=NaN;
        else ties+=Number(e[9]);
        if (fmt[8]!=='via' || typeof e[8]!=='string') joins=NaN;
        else joins+=Number(e[8]==='connect');
      }
    }
    return {...c,ties,joins,travel,longest,total:c.stitch+c.underlay};
  }
  function describe(plan,c) {
    for (const [name,value] of [['Проколы',c.total],['Обрезки',c.trim],
        ['Прыжки',c.jump],['Смены нити',c.color]]) {
      const b=document.createElement('b');
      b.textContent=value.toLocaleString('ru-RU');
      line(counts,name).prepend(b);
    }
    if (!c.total) line(advice,'Нет проколов. Проверьте включённые области и размер.');
    const fmt=(v,mm=false)=>Number.isFinite(v)?(mm?v.toFixed(1)+' мм':v):unknown;
    line(extra,'В том числе проколов закрепок — '+fmt(c.ties)+', соединительных — '+fmt(c.joins)+'.');
    line(extra,'Переходы без прокола — '+fmt(c.travel,true)+', самый длинный шаг — '+fmt(c.longest,true)+'.');
    line(extra,'Счётчики отражают команды плана. Нож машины может работать иначе.');
    const holes=Array.isArray(plan.regions)?plan.regions.filter(r=>r?.vector?.holes?.length):[];
    if (holes.length) line(advice,'Проверьте закрепки у вырезов в DST View. Области по цвету — '+
      holes.map(r=>r.color).join(', ')+'.');
  }
  function omissions(plan) {
    const skipped=log.get(plan);
    const list=Array.isArray(skipped) && skipped.every(s=>s && Number.isInteger(s.rid))?skipped:null;
    const off=S.regions.filter(r=>!r.is_background && (r.enabled===false || r.type==='disabled'));
    line(advice,'Пропуски по журналу — '+(list?.length??unknown)+'. Отключено — '+off.length+'.');
    if (list?.length || off.length) line(advice,'Сверьте список во вкладке «Области».');
    for (const r of off) line(extra,'Отключено · '+r.color+' · ID '+r.id);
    for (const s of list||[]) line(extra,'ID '+s.rid+' · '+(SKIP_REASONS[s.reason]||'причина неизвестна'));
    if (Array.isArray(plan.stitches) && plan.stitch_format?.[6]==='region' && Array.isArray(plan.regions)) {
      const ids=new Set(plan.stitches.filter(e=>Array.isArray(e) && e[0]!=='jump').map(e=>e[6]));
      const missing=plan.regions.filter(r=>r.enabled && !r.is_background && !ids.has(r.id));
      if (missing.length) line(advice,'Нет стежков в плане. Проверьте размер областей с ID '+
        missing.map(r=>r.id).join(', ')+'.');
    }
    line(extra,'Журнал отражает только пропуски, сообщённые сервером.');
  }
  function update() {
    const plan=S.plan, busy=!!S.renderAbort;
    const current=plan && !busy && S.machineKey && S.machineKey===machineDataKey();
    const c=current && measure(plan);
    counts.replaceChildren(); advice.replaceChildren(); extra.replaceChildren();
    get('details').hidden=!c;
    get('[role=status]').textContent=c?'':!plan?'Откройте макет.':busy?'Идёт расчёт…':
      current?'Машинный план неизвестен. Повторите расчёт.':'Нет актуального плана. Нажмите «Пересчитать».';
    $('diagnosticsPanel').textContent=c?'Проверка · Размеры и нити':plan?'Нужен расчёт':'';
    if (!c) return;
    describe(plan,c);
    omissions(plan);
  }
  let queued=false;
  window.reviewB=(plan,skipped)=>{
    if (plan) log.set(plan,skipped);
    if (queued) return;
    queued=true;
    queueMicrotask(()=>{ queued=false; update(); });
  };
  for (const type of ['input','change']) document.querySelector('.sidebar').addEventListener(type,()=>window.reviewB());
  document.querySelector('[data-tab="threads"]').addEventListener('click',()=>window.reviewB());
  update();
})();
