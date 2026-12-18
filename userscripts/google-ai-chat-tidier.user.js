// ==UserScript==
// @name         Google AI Chat Tidier — чистка старых сообщений чата ИИ
// @namespace    detprof.relay.Moclinamaud-Nightmare
// @version      1.0.0
// @description  Экономит память: убирает старые блоки чата Google ИИ (AI Mode, Gemini)
// @author       DetProf Relay
// @match        https://www.google.com/search*
// @match        https://gemini.google.com/*
// @match        https://aistudio.google.com/*
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_registerMenuCommand
// @run-at       document-idle
// @noframes
// ==/UserScript==
/* global GM_getValue, GM_setValue, GM_registerMenuCommand */
(function () {
  "use strict";
  const DEFAULTS = {
    enabled: true, keep: 8, keepHidden: 16, stub: true, stubChars: 90,
    perPass: 40, debounceMs: 800, sweepMs: 20000, stripMedia: true
  };
  const KEY = "gactidier.cfg.v1";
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

  // Профили разметки: Google меняет классы на каждой сборке, поэтому даём
  // несколько кандидатов и берём того, у кого больше совпадений на странице.
  const PROFILES = [
    { id: "ai-mode", turns: ["div.YWk70c.EjQTId", "div[jsname='H7tcnf']",
        "div[jsname='coFSxe']", "[data-nve-id]"],
      test: function () { return /google\.[a-z.]+$/.test(location.hostname)
        && location.pathname.indexOf("/search") === 0; } },
    { id: "gemini", turns: ["model-response", "user-query", "message-content",
        "[class*='conversation-turn']", "[class*='turn-container']"],
      test: function () { return location.hostname === "gemini.google.com"; } },
    { id: "aistudio", turns: ["chat-message", "[class*='chat-message']"],
      test: function () { return location.hostname === "aistudio.google.com"; } }
  ];

  const COMPOSER = ["textarea", "[contenteditable='true']", "[role='textbox']"];
  const BUSY = ["[aria-busy='true']", "button[aria-label*='Останов']",
    "button[aria-label*='Stop']", "button[aria-label*='Отмен']"];
  const FIELDS = [["enabled", "Чистить старые блоки", 0],
    ["keep", "Держать в DOM", 1], ["keepHidden", "Держать, вкладка скрыта", 1],
    ["stub", "Заглушки вместо текста", 0], ["stripMedia", "Снимать src картинок", 0]];
  const stats = { blocks: 0, nodes: 0, chars: 0, passes: 0, at: 0 };
  let timer = 0, muting = false, badge = null, panel = null;

  const qAll = function (root, sel) {
    try { return Array.from(root.querySelectorAll(sel)); } catch (e) { return []; }
  };
  const seen = function (el) {
    try { const r = el.getBoundingClientRect(); return r.width > 0 || r.height > 0; }
    catch (e) { return true; }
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

  function collectTurns(p) {
    let best = [];
    for (const sel of p.turns) {
      const found = qAll(document, sel);
      if (found.length > best.length) best = found;
    }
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
      try { m.srcObject = null; } catch (e) {}
    });
  }

  function dropBlock(nodes) {
    const first = nodes[0], parent = first.parentElement || document.body;
    const stub = cfg.stub ? document.createElement("div") : null;
    if (stub) {
      stub.className = "gact-stub";
      stub.textContent = "Чистильщик: убрано блоков " + nodes.length
        + " · начало: «" + textOf(first).slice(0, cfg.stubChars) + "»";
      parent.insertBefore(stub, first);
    }
    muting = true;
    try {
      nodes.forEach(function (n) {
        stats.nodes += n.getElementsByTagName("*").length + 1;
        stats.chars += textOf(n).length;
        releaseMedia(n); n.remove();
      });
      stats.blocks += nodes.length; stats.at = Date.now();
    } finally { setTimeout(function () { muting = false; }, 0); }
  }

  function trimPass(force) {
    const p = activeProfile();
    if (!p || !cfg.enabled) return 0;
    if (!force && hits(document, BUSY)) return 0;
    const turns = collectTurns(p);
    const keep = Math.max(2, document.hidden ? cfg.keepHidden : cfg.keep);
    if (turns.length <= keep) return 0;
    const doomed = turns.slice(0, Math.min(turns.length - keep, cfg.perPass));
    if (!doomed.length) return 0;
    dropBlock(doomed);
    stats.passes += 1; render();
    return doomed.length;
  }

  const schedule = function (ms) {
    clearTimeout(timer);
    timer = setTimeout(function () { trimPass(false); }, ms || cfg.debounceMs);
  };

  const CSS = "#gact-badge{position:fixed;right:14px;bottom:14px;z-index:2147483646;"
    + "background:#202124;color:#e8eaed;border:1px solid #5f6368;border-radius:10px;"
    + "padding:6px 10px;font:12px/1.4 system-ui,sans-serif;cursor:pointer;opacity:.92}"
    + "#gact-badge.off{opacity:.4}"
    + ".gact-stub{margin:8px 0;padding:6px 10px;border-left:3px solid #8ab4f8;"
    + "background:rgba(138,180,248,.08);color:#5f6368;border-radius:6px;"
    + "font:12px/1.5 system-ui,sans-serif;white-space:pre-wrap}"
    + "#gact-panel{position:fixed;right:14px;bottom:52px;z-index:2147483646;width:268px;"
    + "background:#202124;color:#e8eaed;border:1px solid #5f6368;border-radius:12px;"
    + "padding:12px;font:13px/1.5 system-ui,sans-serif;box-shadow:0 8px 24px #0006}"
    + "#gact-panel label{display:flex;justify-content:space-between;margin:6px 0}"
    + "#gact-panel input[type=number]{width:64px;background:#303134;color:#e8eaed}"
    + "#gact-panel button{margin:4px 6px 0 0;cursor:pointer}";

  function injectCss() {
    if (document.getElementById("gact-css")) return;
    const st = document.createElement("style");
    st.id = "gact-css"; st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  function buildPanel() {
    const p = document.createElement("div");
    p.id = "gact-panel";
    p.innerHTML = "<b>Google AI Chat Tidier</b>" + FIELDS.map(function (f, i) {
      const inp = f[2] ? "<input id=g-" + i + " type=number min=2 max=400>"
        : "<input id=g-" + i + " type=checkbox>";
      return "<label><span>" + f[1] + "</span>" + inp + "</label>";
    }).join("") + "<div><button id=g-now>Чистить сейчас</button>"
      + "<button id=g-reset>Сброс</button></div><div id=g-stats></div>";
    FIELDS.forEach(function (f, i) {
      p.querySelector("#g-" + i).onchange = function (e) {
        cfg[f[0]] = f[2] ? Math.max(2, parseInt(e.target.value, 10) || DEFAULTS[f[0]])
          : e.target.checked;
        saveCfg(); render();
      };
    });
    p.querySelector("#g-now").onclick = function () { flash(trimPass(true)); };
    p.querySelector("#g-reset").onclick = function () {
      cfg = Object.assign({}, DEFAULTS); saveCfg(); render();
    };
    return p;
  }
  function paintPanel() {
    if (!panel) return;
    FIELDS.forEach(function (f, i) {
      const el = panel.querySelector("#g-" + i);
      if (f[2]) el.value = "" + cfg[f[0]]; else el.checked = !!cfg[f[0]];
    });
    panel.querySelector("#g-stats").textContent = "убрано блоков " + stats.blocks
      + " · узлов " + fmt(stats.nodes) + " · текста " + fmt(stats.chars) + " симв.";
  }
  function render() {
    if (!document.body) return;
    if (!badge || !document.body.contains(badge)) {
      badge = document.createElement("div");
      badge.id = "gact-badge";
      badge.title = "Google AI Chat Tidier — клик: настройки";
      badge.onclick = togglePanel;
      document.body.appendChild(badge);
    }
    badge.textContent = cfg.enabled
      ? "🧹 " + stats.blocks + " блоков убрано (" + fmt(stats.nodes) + " узлов)"
      : "🧹 чистка на паузе";
    badge.classList.toggle("off", !cfg.enabled);
    paintPanel();
  }
  function togglePanel() {
    injectCss();
    if (panel && document.body.contains(panel)) { panel.remove(); panel = null; return; }
    panel = buildPanel(); document.body.appendChild(panel); paintPanel();
  }
  function flash(n) {
    if (!badge) return;
    badge.textContent = n > 0 ? "🧹 убрано " + n : "🧹 чистить нечего";
    setTimeout(render, 1500);
  }
  function bindUi() {
    window.addEventListener("keydown", function (e) {
      if (!e.altKey || !e.shiftKey) return;
      if (e.code === "KeyT") { e.preventDefault(); flash(trimPass(true)); }
      if (e.code === "KeyP") { e.preventDefault(); toggleEnabled(); }
    });
    if (!hasGM) return;
    GM_registerMenuCommand("🧹 Почистить сейчас", function () { flash(trimPass(true)); });
    GM_registerMenuCommand("⏸ Вкл/выкл чистку", toggleEnabled);
    GM_registerMenuCommand("⚙ Настройки", togglePanel);
  }
  function toggleEnabled() {
    cfg.enabled = !cfg.enabled; saveCfg(); render();
  }
  function boot() {
    if (!activeProfile()) return;
    injectCss(); render();
    try {
      const obs = new MutationObserver(function () { if (!muting) schedule(); });
      obs.observe(document.body, { childList: true, subtree: true });
    } catch (e) { console.warn("[tidier] нет MutationObserver", e); }
    setInterval(function () { trimPass(false); }, Math.max(5000, cfg.sweepMs));
    document.addEventListener("visibilitychange", function () { schedule(400); });
    bindUi();
    // Отладка в консоли: __gact.trim(), __gact.turns(), __gact.stats
    window.__gact = { cfg: cfg, stats: stats, profile: activeProfile(),
      trim: function () { return trimPass(true); },
      turns: function () { const p = activeProfile(); return p ? collectTurns(p).length : 0; } };
    schedule(1200);
  }
  if (document.readyState === "complete") boot();
  else window.addEventListener("load", boot);
})();
