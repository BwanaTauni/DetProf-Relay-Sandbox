/* inline_edit.js — режим «На лету»: правка заголовков и текстов кликом,
   цвета блока микро-кнопкой 26x26 в углу карточки; сохранение в Supabase.
   Подключается из index.html рядом с app.js; чекбокс виден только админу. */
import { el, toast } from "./ui.js";
import { updateRow, loadRows } from "./db.js";

const TITLE_COLORS = [
  ["auto", "Авто", ""],
  ["magma", "Магма", "#c2410c"],
  ["dark", "Тёмный", "#9a3412"],
  ["ink", "Чернила", "#1c1917"],
  ["stone", "Камень", "#57534e"],
  ["forest", "Лес", "#047857"],
  ["honey", "Мёд", "#b45309"],
];
const TONES = [
  ["white", "Белый", "#ffffff"],
  ["slate-50", "Светло-серый", "#f8fafc"],
  ["brand-soft", "Мягкий акцент", "#e0f2fe"],
];

let on = false;
let repaintTimer = null;
let pop = null;
let dragged = null;
let dragging = false;
let pDrag = null;
let justDraggedUntil = 0;

function injectStyles() {
  if (document.getElementById("live-edit-style")) return;
  const css = [
    "#live-edit-wrap { font-weight: 600; font-size: 14px; color: var(--ink); white-space: nowrap; }",
    "@media (max-width: 1023.98px) { #live-edit-wrap { position: fixed; top: 72px; right: 12px;",
    "  z-index: 46; min-height: 36px; padding: 6px 12px; background: var(--card);",
    "  border: 1px solid var(--line); border-radius: 999px; box-shadow: var(--shadow); } }",
    ".live-on .card, .live-on .hero { position: relative; }",
    ".live-on [contenteditable=\"true\"] { outline: 1px dashed var(--accent); outline-offset: 3px;",
    "  border-radius: 4px; cursor: text; min-width: 24px; }",
    ".live-on [contenteditable=\"true\"]:focus { outline-style: solid; background: var(--card); }",
    ".live-edit-btn { position: absolute; top: 8px; right: 8px; width: 26px; height: 26px;",
    "  display: none; align-items: center; justify-content: center; padding: 0;",
    "  border: 1px solid var(--line); border-radius: 8px; background: var(--card);",
    "  color: var(--accent); font: inherit; font-size: 13px; cursor: pointer; z-index: 6; }",
    ".live-on .live-edit-btn { display: inline-flex; }",
    ".live-edit-btn:hover { border-color: var(--accent-strong); }",
    ".live-edit-btn[draggable=\"true\"] { cursor: grab; }",
    ".live-drop { outline: 2px dashed var(--accent); outline-offset: 4px; }",
    ".trainer-head { display: grid; grid-template-columns: 56px minmax(0, 1fr);",
    "  gap: var(--space-3); align-items: center; }",
    ".trainer-head .card__title, .trainer-head .trainer-role { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }",
    ".live-pop { position: absolute; top: 38px; right: 8px; z-index: 7; width: 190px;",
    "  padding: var(--space-3); display: grid; gap: 10px; background: var(--card);",
    "  border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--shadow); }",
    ".live-pop__row { display: grid; gap: 6px; }",
    ".live-pop__label { font-size: 11px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }",
    ".live-pop__swatches { display: flex; gap: 6px; flex-wrap: wrap; }",
    ".live-pop__swatch { width: 22px; height: 22px; padding: 0; cursor: pointer; border: 2px solid var(--line); border-radius: 6px; }",
    ".live-pop__swatch.is-active { border-color: var(--ink); }",
    ".live-ghost { position: fixed; z-index: 50; pointer-events: none; opacity: .85; box-shadow: var(--shadow); }",
  ].join("\n");
  const style = document.createElement("style");
  style.id = "live-edit-style";
  style.textContent = css;
  document.head.append(style);
}

function isShell(node) {
  return node && (node.classList.contains("card") || node.classList.contains("hero"));
}

function titleOf(shell) {
  if (shell.classList.contains("hero")) {
    return shell.querySelector(":scope > .hero__title");
  }
  return shell.querySelector(":scope > .card__head > .card__title");
}

function bodyOf(shell, block) {
  if (block && block.module === "rich_text") {
    return shell.querySelector(":scope > .article-body");
  }
  return null;
}

async function pageBlocks() {
  const raw = (window.location.hash || "").replace(/^#\//, "");
  const slug = raw || "home";
  const pages = await loadRows("pages", { select: "id, slug, title", visible: true });
  const page = pages.find((p) => p.slug === slug);
  const rows = await loadRows("page_blocks", { visible: true });
  if (!page) return [];
  return rows.filter((b) => Number(b.page_id) === Number(page.id));
}

async function saveBlock(block, patch) {
  if (!block || block.__demo) {
    toast("Демо-данные: изменение видно в превью", "ok");
    return;
  }
  const res = await updateRow("page_blocks", block.id, patch);
  if (res.error) {
    toast(res.error, "warn");
    return;
  }
  toast("Сохранено", "ok");
}

function saveTitle(shell, node, prev) {
  const text = node.textContent.replace(/\s+/g, " ").trim();
  if (!text) {
    node.textContent = prev;
    toast("Заголовок не может быть пустым", "warn");
    return;
  }
  if (text === prev) return;
  saveBlock(shell.__liveBlock, { title: text });
}

function saveBody(shell, node, prev) {
  if (node.innerHTML === prev) return;
  saveBlock(shell.__liveBlock, { content_html: node.innerHTML });
}

function bindEditable(node, prev, onDone, restore) {
  node.setAttribute("contenteditable", "true");
  node.setAttribute("spellcheck", "false");
  const cancel = restore || ((n) => { n.textContent = prev; });
  node.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      cancel(node);
      node.dataset.liveCancel = "1";
      node.blur();
      return;
    }
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      node.blur();
      return;
    }
    if (event.key === "Enter" && node.tagName !== "DIV") {
      event.preventDefault();
      node.blur();
    }
  });
  node.addEventListener("blur", () => {
    if (node.dataset.liveCancel === "1") {
      delete node.dataset.liveCancel;
      return;
    }
    onDone(node, prev);
  });
}

function markActive(box, active) {
  for (const b of box.children) b.classList.toggle("is-active", b === active);
}

function popRow(label, items, current, onPick) {
  const swatches = el("div", { class: "live-pop__swatches" });
  for (const [key, name, color] of items) {
    const pick = el("button", {
      class: "live-pop__swatch" + (key === current ? " is-active" : ""),
      attrs: { type: "button", "aria-label": name, title: name },
    });
    pick.style.background = color || "#ffffff";
    pick.addEventListener("click", () => {
      markActive(swatches, pick);
      onPick(key, color || "");
    });
    swatches.append(pick);
  }
  return el("div", { class: "live-pop__row" },
    el("span", { class: "live-pop__label", text: label }), swatches);
}

function closePop() {
  if (pop) {
    pop.remove();
    pop = null;
  }
}

function buildPop(shell, block) {
  const title = titleOf(shell);
  const box = el("div", { class: "live-pop" });
  if (title) {
    const current = title.style.color || "auto";
    box.append(popRow("Заголовок", TITLE_COLORS, current === "auto" ? "auto" : current,
      (key, color) => {
        title.style.color = color;
        saveBlock(block, { title_color: color });
      }));
  }
  const bg = (block && block.bg_tone) || "white";
  box.append(popRow("Фон", TONES, bg, (key) => {
    const color = (TONES.find((t) => t[0] === key) || [])[2] || "";
    shell.style.background = key === "white" ? "" : color;
    saveBlock(block, { bg_tone: key });
  }));
  return box;
}

function togglePop(shell, block) {
  if (pop && pop.__shell === shell) {
    closePop();
    return;
  }
  closePop();
  pop = buildPop(shell, block);
  pop.__shell = shell;
  shell.append(pop);
}

function attach(shell, block) {
  if (shell.dataset.liveBound) return;
  shell.dataset.liveBound = "1";
  shell.__liveBlock = block || null;
  const title = titleOf(shell);
  if (title) bindEditable(title, title.textContent, (node, prev) => saveTitle(shell, node, prev));
  const body = bodyOf(shell, block);
  if (body) {
    const prevHtml = body.innerHTML;
    bindEditable(body, prevHtml, (node, prev) => saveBody(shell, node, prev),
      (node) => { node.innerHTML = prevHtml; });
  }
  const corner = el("button", {
    class: "live-edit-btn", text: "◐",
    attrs: { type: "button", "aria-label": "Цвета и перетаскивание блока", title: "Цвета и перетаскивание блока" },
  });
  corner.draggable = true;
  corner.addEventListener("dragstart", (event) => {
    dragged = shell;
    dragging = true;
    event.dataTransfer.setData("text/plain", "live-block");
    event.dataTransfer.effectAllowed = "move";
  });
  corner.addEventListener("dragend", () => {
    dragged = null;
    clearDropMarks();
    setTimeout(() => { dragging = false; }, 0);
  });
  corner.addEventListener("pointerdown", pointerDown);
  corner.addEventListener("click", (event) => {
    event.stopPropagation();
    if (dragging || Date.now() < justDraggedUntil) {
      dragging = false;
      return;
    }
    togglePop(shell, shell.__liveBlock);
  });
  shell.append(corner);
}

async function decorate() {
  closePop();
  const view = document.getElementById("view");
  const side = document.getElementById("sidebar");
  let rows = [];
  try {
    rows = await pageBlocks();
  } catch (err) {
    rows = [];
  }
  for (const [box, slot] of [[view, "main"], [side, "sidebar"]]) {
    if (!box) continue;
    const shells = [...box.children].filter(isShell);
    const slotRows = rows.filter((b) => b.slot === slot);
    shells.forEach((shell, i) => attach(shell, slotRows[i] || null));
  }
}

function clearDecorations() {
  closePop();
  document.querySelectorAll(".live-edit-btn, .live-pop").forEach((n) => n.remove());
  document.querySelectorAll(".card [contenteditable], .hero [contenteditable]")
    .forEach((n) => {
      n.removeAttribute("contenteditable");
      n.removeAttribute("spellcheck");
    });
  document.querySelectorAll(".card[data-live-bound], .hero[data-live-bound]")
    .forEach((n) => delete n.dataset.liveBound);
}

function setMode(value) {
  on = value;
  document.body.classList.toggle("live-on", on);
  clearDecorations();
  if (on) decorate();
  toast(on ? "Режим «На лету» включён" : "Режим «На лету» выключен", "ok");
}

function slotOf(box) {
  return box && box.id === "sidebar" ? "sidebar" : "main";
}

function shellsIn(box) {
  return [...box.children].filter(isShell);
}

function renumber(box, updates) {
  shellsIn(box).forEach((shell, i) => {
    const block = shell.__liveBlock;
    if (!block) return;
    const order = (i + 1) * 10;
    if (block.sort_order !== order) {
      block.sort_order = order;
      updates.push(block);
    }
  });
}

async function persistMoves(updates) {
  if (!updates.length) return;
  if (updates.some((b) => b.__demo)) {
    toast("Демо-данные: порядок виден в превью", "ok");
    return;
  }
  for (const block of updates) {
    const res = await updateRow("page_blocks", block.id,
      { slot: block.slot, sort_order: block.sort_order });
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
  }
  toast("Порядок сохранён", "ok");
}

function insertBeforeAt(box, y) {
  for (const shell of shellsIn(box)) {
    if (shell === dragged) continue;
    const r = shell.getBoundingClientRect();
    if (y < r.top + r.height / 2) return shell;
  }
  return null;
}

function dropShell(box, y) {
  if (!dragged) return;
  const shell = dragged;
  const block = shell.__liveBlock;
  const before = insertBeforeAt(box, y);
  if (before) box.insertBefore(shell, before);
  else box.append(shell);
  if (block) {
    const updates = [];
    block.slot = slotOf(box);
    renumber(box, updates);
    persistMoves(updates);
  } else {
    toast("Демо-данные: порядок виден в превью", "ok");
  }
}

// Указаное перетаскивание (touch/pen): на десктопе работает нативный DnD,
// на мобильных точках — указные события с «левой» копией блока.
function isPointerLike(event) {
  return event.pointerType === "touch" || event.pointerType === "pen";
}

function dropBoxAt(x, y) {
  const under = document.elementFromPoint(x, y);
  const box = under && under.closest ? under.closest("#view, #sidebar") : null;
  return box || null;
}

function clearDropMarks() {
  for (const id of ["view", "sidebar"]) {
    const box = document.getElementById(id);
    if (box) box.classList.remove("live-drop");
  }
}

function pointerDown(event) {
  if (!on || !isPointerLike(event) || event.button !== 0) return;
  const target = event.target;
  if (!target || !target.closest || !target.closest(".live-edit-btn")) return;
  const shell = target.closest(".card, .hero");
  if (!shell) return;
  event.preventDefault();
  const ghost = shell.cloneNode(true);
  ghost.classList.add("live-ghost");
  const r = shell.getBoundingClientRect();
  ghost.style.width = (r.width || 240) + "px";
  ghost.style.left = event.clientX + "px";
  ghost.style.top = event.clientY + "px";
  document.body.append(ghost);
  pDrag = { shell, ghost };
  dragged = shell;
  dragging = true;
  window.addEventListener("pointermove", pointerMove);
  window.addEventListener("pointerup", pointerUp);
  window.addEventListener("pointercancel", pointerCancel);
}

function pointerMove(event) {
  if (!pDrag) return;
  pDrag.ghost.style.left = event.clientX + "px";
  pDrag.ghost.style.top = event.clientY + "px";
  const box = dropBoxAt(event.clientX, event.clientY);
  clearDropMarks();
  if (box) box.classList.add("live-drop");
}

function finishPointerDrag() {
  dragged = null;
  dragging = false;
  justDraggedUntil = Date.now() + 350;
  window.removeEventListener("pointermove", pointerMove);
  window.removeEventListener("pointerup", pointerUp);
  window.removeEventListener("pointercancel", pointerCancel);
  pDrag = null;
}

function pointerUp(event) {
  if (!pDrag) return;
  const box = dropBoxAt(event.clientX, event.clientY);
  pDrag.ghost.remove();
  clearDropMarks();
  if (box) dropShell(box, event.clientY);
  else toast("Перетаскивание отменено", "ok");
  finishPointerDrag();
}

function pointerCancel() { if (!pDrag) return; pDrag.ghost.remove(); clearDropMarks(); finishPointerDrag(); }

function wireDnD() {
  for (const id of ["view", "sidebar"]) {
    const box = document.getElementById(id);
    if (!box) continue;
    box.addEventListener("dragover", (event) => {
      if (!on || !dragged) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
      box.classList.add("live-drop");
    });
    box.addEventListener("dragleave", () => box.classList.remove("live-drop"));
    box.addEventListener("drop", (event) => {
      box.classList.remove("live-drop");
      if (!on || !dragged) return;
      event.preventDefault();
      dropShell(box, event.clientY);
    });
  }
}

function watchView() {
  const rerender = () => {
    if (!on) return;
    clearTimeout(repaintTimer);
    repaintTimer = setTimeout(() => {
      clearDecorations();
      decorate();
    }, 120);
  };
  const observer = new MutationObserver(rerender);
  const view = document.getElementById("view");
  const side = document.getElementById("sidebar");
  if (view) observer.observe(view, { childList: true });
  if (side) observer.observe(side, { childList: true });
}

function init() {
  injectStyles();
  const wrap = document.getElementById("live-edit-wrap");
  const box = document.getElementById("live-edit-toggle");
  const adminBtn = document.getElementById("btn-admin");
  if (!wrap || !box || !adminBtn) return;
  const syncAdmin = () => {
    const admin = !adminBtn.hasAttribute("hidden");
    wrap.hidden = !admin;
    if (!admin && on) {
      box.checked = false;
      setMode(false);
    }
  };
  new MutationObserver(syncAdmin).observe(adminBtn, {
    attributes: true, attributeFilter: ["hidden"],
  });
  syncAdmin();
  box.addEventListener("change", () => setMode(box.checked));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && pop) closePop();
  });
  document.addEventListener("click", (event) => {
    if (!pop) return;
    if (pop.contains(event.target)) return;
    if (event.target && event.target.closest && event.target.closest(".live-edit-btn")) return;
    closePop();
  });
  watchView();
  wireDnD();
}

init();
