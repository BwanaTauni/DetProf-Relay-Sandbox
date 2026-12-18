// ==UserScript==
// @name         Google AI Chat Tidier — чистка старых сообщений чата ИИ
// @namespace    detprof.relay.Moclinamaud-Nightmare
// @version      1.2.0
// @description  Режет старые блоки чата Google ИИ прямо при загрузке (AI Mode, Gemini)
// @author       DetProf Relay
// @match        https://www.google.com/search*
// @match        https://gemini.google.com/*
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_registerMenuCommand
// @run-at       document-start
// @noframes
// ==/UserScript==
/* global GM_getValue, GM_setValue, GM_registerMenuCommand */
(function () {
  "use strict";
  const DEFAULTS = {
    enabled: true, keep: 5, keepHidden: 3, perPass: 60, maxNodes: 9000,
    debounceMs: 200, sweepMs: 15000, stripMedia: true, stripAttrs: true,
    cutLoad: true, stub: true, stubChars: 80, autoFind: true
  };
  const KEY = "gactidier.cfg.v2";
  const hasGM = typeof GM_getValue === "function";
  const store = {
    get: function (d) {
      if (hasGM) { const v = GM_getValue(KEY, null); return v === null ? d : v; }
      try { return JSON.parse(localStorage.getItem(KEY)) || d; } catch (e) { return d; }
    },
    set: function (v) {
      if (hasGM) { GM_setValue(KEY, v); return; }
      try { localStorage.setItem(KEY, JSON.stringify(v)); } catch (e) {}
    }
  };
  let cfg = Object.assign({}, DEFAULTS, store.get({}) || {});
  const saveCfg = function () { store.set(cfg); };
  // Профили разметки: Google переизбирает классы на каждой сборке, поэтому
  // берём кандидата, который дал больше совпадений на конкретной странице.
  const PROFILES = [
    { id: "ai-mode", turns: ["div.YWk70c.EjQTId", "div[jsname='H7tcnf']",
        "div[jsname='coFSxe']", "[data-nve-id]"],
      test: function () { return /google\.[a-z.]+$/.test(location.hostname)
        && location.pathname.indexOf("/search") === 0; } },
    { id: "gemini", turns: ["model-response", "user-query", "message-content",
        "[class*='conversation-turn']", "[class*='turn-container']"],
      test: function () { return location.hostname === "gemini.google.com"; } }
  ];
  const COMPOSER = ["textarea", "[contenteditable='true']", "[role='textbox']"];
  const BUSY = ["[aria-busy='true']", "button[aria-label*='Останов']",
    "button[aria-label*='Stop']", "button[aria-label*='Отмен']"];
  const stats = { blocks: 0, nodes: 0, attrs: 0, passes: 0, found: 0, mode: "-" };
  let timer = 0, muting = false, badge = null, stopped = false;
  const qAll = function (root, sel) {
    try { return Array.from(root.querySelectorAll(sel)); } catch (e) { return []; }
  };
  const seen = function (el) {
    const r = el.getBoundingClientRect();
    return r.width > 0 || r.height > 0;
  };
  const hits = function (root, sels) {
    return sels.some(function (s) { return qAll(root, s).some(seen); });
  };
  const activeProfile = function () {
    for (const p of PROFILES) { try { if (p.test()) return p; } catch (e) {} }
    return null;
  };
  const fmt = function (n) { return n >= 1000 ? (n / 1000).toFixed(1) + "k" : "" + n; };
  const textOf = function (n) { return (n.textContent || "").replace(/\s+/g, " ").trim(); };
  // Автопоиск: если классы Google поменялись и профиль молчит, берём
  // повторяющихся крупных соседей у контейнера поля ввода (текст > 200
  // символов — это ход диалога, а не кнопка тулбара).
  function autoDiscover() {
    const box = qAll(document, COMPOSER)[0];
    let el = box && box.parentElement;
    for (let up = 0; up < 6 && el; el = el.parentElement, up++) {
      const kids = Array.from(el.children).filter(function (k) {
        return textOf(k).length > 200 && !hits(k, COMPOSER);
      });
      if (kids.length < 3) continue;
      const key = function (k) { return k.tagName + "|" + (k.className || "").split(" ")[0]; };
      const tally = {};
      kids.forEach(function (k) { tally[key(k)] = (tally[key(k)] || 0) + 1; });
      const top = Object.keys(tally).reduce(function (a, b) {
        return !a || tally[b] > tally[a] ? b : a; }, "");
      if (top && tally[top] >= 3) return kids.filter(function (k) { return key(k) === top; });
    }
    return [];
  }
  function collectTurns(p) {
    let best = [];
    for (const sel of p.turns) {
      const found = qAll(document, sel);
      if (found.length > best.length) best = found;
    }
    stats.mode = "профиль";
    if (best.length < 2 && cfg.autoFind) { best = autoDiscover(); stats.mode = "автопоиск"; }
    return best.filter(function (n) {
      return !best.some(function (o) { return o !== n && o.contains(n); })
        && !hits(n, COMPOSER);
    });
  }
  function releaseMedia(node) {
    if (!cfg.stripMedia) return;
    qAll(node, "img").forEach(function (im) {
      im.removeAttribute("src"); im.removeAttribute("srcset");
    });
    qAll(node, "iframe, video, audio").forEach(function (m) {
      m.removeAttribute("src"); m.removeAttribute("srcdoc");
    });
  }
  // jsdata/jsmodel и длинные data-* держат сериализованные куски страницы.
  function shred(node) {
    if (!cfg.stripAttrs) return;
    Array.from(node.attributes || []).forEach(function (a) {
      const big = /^data-|^jsdata$|^jsmodel$/.test(a.name) || a.value.length > 160;
      if (big && a.name !== "class" && a.name !== "id") {
        node.removeAttribute(a.name); stats.attrs += 1;
      }
    });
  }
  function dropBlock(nodes) {
    const first = nodes[0], parent = first.parentElement || document.documentElement;
    if (cfg.stub) {
      const s = document.createElement("div"); s.className = "gact-stub";
      s.textContent = "Убрано блоков " + nodes.length + " · «"
        + textOf(first).slice(0, cfg.stubChars) + "»";
      parent.insertBefore(s, first);
    }
    muting = true;
    try {
      nodes.forEach(function (n) {
        stats.nodes += n.getElementsByTagName("*").length + 1;
        releaseMedia(n); shred(n); n.innerHTML = ""; n.remove();
      });
      stats.blocks += nodes.length;
    } finally { setTimeout(function () { muting = false; }, 0); }
  }
  function trimPass(force) {
    const p = activeProfile();
    if (!p || !cfg.enabled) return 0;
    const heavy = qAll(document, "*").length > cfg.maxNodes;
    if (!force && !heavy && hits(document, BUSY)) return 0;
    const turns = collectTurns(p);
    stats.found = turns.length;
    const keep = Math.max(1, document.hidden ? cfg.keepHidden : cfg.keep);
    if (turns.length <= keep) return 0;
    const doomed = turns.slice(0, Math.min(turns.length - keep, cfg.perPass));
    if (!doomed.length) return 0;
    dropBlock(doomed);
    turns.slice(turns.length - keep)
      .forEach(function (n) { n.classList.add("gact-live"); });
    stats.passes += 1; render();
    if (cfg.cutLoad && !stopped && document.readyState === "loading") {
      stopped = true;
      try { window.stop(); } catch (e) {}   // остаток истории не докачается
    }
    return doomed.length;
  }
  const schedule = function (ms) {
    clearTimeout(timer);
    timer = setTimeout(function () { trimPass(false); }, ms || cfg.debounceMs);
  };
  const CSS = "#gact-badge{position:fixed;right:14px;bottom:14px;z-index:2147483646;"
    + "background:#202124;color:#e8eaed;border:1px solid #5f6368;border-radius:10px;"
    + "padding:6px 10px;font:12px/1.4 system-ui,sans-serif;cursor:pointer;opacity:.92}"
    + "#gact-badge.off{opacity:.4}.gact-stub{margin:8px 0;padding:6px 10px;"
    + "border-left:3px solid #8ab4f8;background:rgba(138,180,248,.08);color:#5f6368;"
    + "border-radius:6px;font:12px/1.5 system-ui,sans-serif;white-space:pre-wrap}"
    + ".gact-live{content-visibility:auto;contain-intrinsic-size:auto 340px}";
  function injectCss() {
    if (document.getElementById("gact-css")) return;
    const st = document.createElement("style");
    st.id = "gact-css"; st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }
  function render() {
    if (!document.body) return;
    if (!badge || !document.body.contains(badge)) {
      badge = document.createElement("div"); badge.id = "gact-badge";
      badge.title = "Google AI Chat Tidier — клик: почистить сейчас";
      badge.onclick = trimNow; document.body.appendChild(badge);
    }
    badge.textContent = !cfg.enabled ? "🧹 чистка на паузе"
      : stats.found === 0 ? "🧹 блоков не видно"
      : "🧹 убрано " + stats.blocks + " (" + fmt(stats.nodes) + ", " + stats.mode + ")";
    badge.classList.toggle("off", !cfg.enabled);
  }
  function trimNow() {
    const n = trimPass(true);
    if (badge) badge.textContent = n > 0 ? "🧹 убрано " + n : "🧹 чистить нечего";
    setTimeout(render, 1500);
    return n;
  }
  function toggleEnabled() { cfg.enabled = !cfg.enabled; saveCfg(); render(); }
  function resetCfg() { cfg = Object.assign({}, DEFAULTS); saveCfg(); render(); }
  function askKeep() {
    const n = parseInt(prompt("Сколько последних блоков держать?", "" + cfg.keep), 10);
    if (n >= 1 && n <= 200) { cfg.keep = n; saveCfg(); trimPass(true); }
  }
  function bindUi() {
    window.addEventListener("keydown", function (e) {
      if (!e.altKey || !e.shiftKey) return;
      if (e.code === "KeyT") { e.preventDefault(); trimNow(); }
      if (e.code === "KeyP") { e.preventDefault(); toggleEnabled(); }
    });
    if (!hasGM) return;
    GM_registerMenuCommand("🧹 Почистить сейчас", trimNow);
    GM_registerMenuCommand("⏸ Вкл/выкл чистку", toggleEnabled);
    GM_registerMenuCommand("🔢 Сколько блоков держать", askKeep);
    GM_registerMenuCommand("♻ Сбросить настройки", resetCfg);
  }
  function observe() {
    const obs = new MutationObserver(function () { if (!muting) schedule(); });
    obs.observe(document.documentElement || document, { childList: true, subtree: true });
  }
  function boot() {
    if (!activeProfile()) return;
    injectCss(); observe();
    if (document.body) render(); else document.addEventListener("DOMContentLoaded", render);
    setInterval(function () { trimPass(false); }, Math.max(4000, cfg.sweepMs));
    document.addEventListener("visibilitychange", function () { schedule(250); });
    bindUi();
    // Отладка в консоли: __gact.turns(), __gact.trim(), __gact.stats
    window.__gact = { cfg: cfg, stats: stats, trim: trimNow, autoFind: autoDiscover,
      turns: function () { const p = activeProfile(); return p ? collectTurns(p).length : 0; } };
    schedule(80);
  }
  boot();
})();
