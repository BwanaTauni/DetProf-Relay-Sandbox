/* inline_edit.js — режим «На лету»: редактирование ВСЕГО на странице кликом.
   Текст любого модуля, кастомный HTML и CSS модуля, перетаскивание (десктоп
   и touch), добавление модулей. Подключается из index.html рядом с app.js;
   чекбокс виден только админу. */
import { el, btn, field, toast, openModal } from "./ui.js";
import { updateRow, insertRow, loadRows } from "./db.js";
import { renderBlock } from "./blocks.js";

const MODULE_OPTIONS = [
  ["hero", "Баннер"], ["stats", "Цифры"], ["gyms_grid", "Сетка залов"],
  ["trainers_grid", "Сетка тренеров"], ["schedule_table", "Таблица расписания"],
  ["schedule_cards", "Карточки расписания"], ["articles_reader", "Список статей"],
  ["rich_text", "Текстовый блок"], ["awards", "Достижения"],
  ["contacts", "Контакты"], ["custom", "Кастомный код"],
];
const TEXT_SELECTOR = "h1, h2, h3, h4, p, li, td, th, strong, em,"
  + " .muted, .stat__value, .stat__label, .chip, .tag, .hero__sub, .hero__badge";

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
    "  border: 1px solid var(--line); } }",
    ".live-on .card, .live-on .hero { position: relative; }",
    ".live-on [contenteditable=\"true\"] { outline: 1px dashed var(--muted); outline-offset: 3px;",
    "  cursor: text; min-width: 24px; }",
    ".live-on [contenteditable=\"true\"]:focus { outline-style: solid; outline-color: var(--ink);",
    "  background: var(--accent-soft); }",
    ".live-edit-btn { position: absolute; top: 6px; right: 6px; width: 26px; height: 26px;",
    "  display: none; align-items: center; justify-content: center; padding: 0;",
    "  border: 1px solid var(--line); background: var(--card); color: var(--ink);",
    "  font: inherit; font-size: 13px; cursor: pointer; z-index: 6; }",
    ".live-on .live-edit-btn { display: inline-flex; }",
    ".live-edit-btn[draggable=\"true\"] { cursor: grab; }",
    ".live-drop { outline: 2px dashed var(--ink); outline-offset: 4px; }",
    ".live-ghost { position: fixed; z-index: 50; pointer-events: none; opacity: .85; }",
    ".live-pop { position: absolute; top: 38px; right: 6px; z-index: 7; width: 260px;",
    "  padding: var(--space-3); display: grid; gap: 10px; background: var(--card);",
    "  border: 1px solid var(--line); }",
    ".live-pop__textarea { min-height: 96px; font-family: ui-monospace, Consolas, monospace;",
    "  font-size: 12px; }",
  ].join("\n");
  const style = document.createElement("style");
  style.id = "live-edit-style";
  style.textContent = css;
  document.head.append(style);
}

function isShell(node) { return !!node && (node.classList.contains("card") || node.classList.contains("hero")); }

function titleOf(shell) {
  return shell.classList.contains("hero") ? shell.querySelector(".hero__title")
    : shell.querySelector(":scope > .card__head > .card__title");
}

function hasDirectText(node) {
  for (const c of node.childNodes) if (c.nodeType === 3 && c.textContent.trim()) return true;
  return false;
}

async function currentPage() {
  const raw = (window.location.hash || "").replace(/^#\//, "");
  const pages = await loadRows("pages", { select: "id, slug, title", visible: true });
  return pages.find((p) => p.slug === (raw || "home")) || null;
}

async function pageBlocks() {
  const page = await currentPage();
  if (!page) return [];
  const rows = await loadRows("page_blocks", { visible: true });
  return rows.filter((b) => Number(b.page_id) === Number(page.id));
}

async function saveBlock(block, patch) {
  if (!block || block.__demo) return toast("Демо-данные: изменение видно в превью", "ok");
  const res = await updateRow("page_blocks", block.id, patch);
  if (res.error) return toast(res.error, "warn");
  toast("Сохранено", "ok");
}

// Общая функция сохранения текста: заголовок -> title, любой другой текст ->
// кастомный HTML модуля (custom_html). Пустой текст откатывается.
function saveText(shell, block, node, prev, patch, emptyMsg) {
  const text = node.textContent.replace(/\s+/g, " ").trim();
  if (!text) { node.textContent = prev; return toast(emptyMsg, "warn"); }
  if (text === prev) return;
  saveBlock(block, patch(text));
}

// HTML всего модуля: без железок правки и без card__head (заголовок separate).
function moduleHtml(shell) {
  const clone = shell.cloneNode(true);
  clone.querySelectorAll(".live-edit-btn, .live-pop, style").forEach((n) => n.remove());
  const head = clone.querySelector(":scope > .card__head");
  if (head) head.remove();
  const heroInner = clone.querySelector(":scope > .hero__inner");
  return heroInner ? heroInner.innerHTML : clone.innerHTML;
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
    if (node.dataset.liveCancel === "1") { delete node.dataset.liveCancel; return; }
    onDone(node, prev);
  });
}

function closePop() {
  if (pop) {
    pop.remove();
    pop = null;
  }
}

function textareaRow(label, value, onChange) {
  const ta = el("textarea", { class: "textarea live-pop__textarea",
    attrs: { spellcheck: "false", placeholder: label } });
  ta.value = value || "";
  ta.addEventListener("change", () => onChange(ta.value));
  return ta;
}

function buildPop(shell, block) {
  const box = el("div", { class: "live-pop" });
  box.append(textareaRow("HTML блока", block && block.custom_html, (v) => {
    block.custom_html = v;
    saveBlock(block, { custom_html: v });
    repaintModule(shell, block);
  }));
  box.append(textareaRow("CSS блока", block && block.custom_css, (v) => {
    block.custom_css = v;
    saveBlock(block, { custom_css: v });
    repaintModule(shell, block);
  }));
  return box;
}

function togglePop(shell, block) {
  if (pop && pop.__shell === shell) { closePop(); return; }
  closePop();
  pop = buildPop(shell, block);
  pop.__shell = shell;
  shell.append(pop);
}

function repaintModule(shell, block) {
  const parent = shell.parentNode;
  if (!parent) return;
  const fresh = renderBlock(block, {});
  parent.replaceChild(fresh, shell);
  attach(fresh, block);
  togglePop(fresh, block);
}

function bindTexts(shell, block) {
  for (const node of shell.querySelectorAll(TEXT_SELECTOR)) {
    if (node.closest("[contenteditable]") || !hasDirectText(node)) continue;
    bindEditable(node, node.textContent, (n, prev) => saveText(shell, block, n, prev,
      () => ({ custom_html: moduleHtml(shell) }), "Текст не может быть пустым"));
  }
}

function cornerButton(shell) {
  const corner = el("button", {
    class: "live-edit-btn", text: "◐",
    attrs: { type: "button", "aria-label": "Настройки и перетаскивание блока",
      title: "Настройки и перетаскивание блока" },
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
    if (dragging || Date.now() < justDraggedUntil) { dragging = false; return; }
    togglePop(shell, shell.__liveBlock);
  });
  return corner;
}

function attach(shell, block) {
  if (shell.dataset.liveBound) return;
  shell.dataset.liveBound = "1";
  shell.__liveBlock = block || null;
  const title = titleOf(shell);
  if (title) bindEditable(title, title.textContent, (node, prev) => saveText(shell, shell.__liveBlock,
    node, prev, (t) => ({ title: t }), "Заголовок не может быть пустым"));
  bindTexts(shell, block);
  shell.append(cornerButton(shell));
}

async function decorate() {
  closePop();
  const view = document.getElementById("view");
  const side = document.getElementById("sidebar");
  let rows = [];
  try { rows = await pageBlocks(); } catch (err) { rows = []; }
  for (const [box, slot] of [[view, "main"], [side, "sidebar"]]) {
    if (!box) continue;
    const slotRows = rows.filter((b) => b.slot === slot);
    [...box.children].filter(isShell).forEach((shell, i) => attach(shell, slotRows[i] || null));
  }
}

function clearDecorations() {
  closePop();
  document.querySelectorAll(".live-edit-btn, .live-pop").forEach((n) => n.remove());
  document.querySelectorAll(".card [contenteditable], .hero [contenteditable]")
    .forEach((n) => { n.removeAttribute("contenteditable"); n.removeAttribute("spellcheck"); });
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

function slotOf(box) { return box && box.id === "sidebar" ? "sidebar" : "main"; }

function shellsIn(box) { return [...box.children].filter(isShell); }

function renumber(box, updates) {
  shellsIn(box).forEach((shell, i) => {
    const block = shell.__liveBlock;
    if (!block) return;
    const order = (i + 1) * 10;
    if (block.sort_order !== order) { block.sort_order = order; updates.push(block); }
  });
}

async function persistMoves(updates) {
  if (!updates.length) return;
  if (updates.some((b) => b.__demo)) {
    toast("Демо-данные: порядок виден в превью", "ok");
    return;
  }
  for (const block of updates) {
    const res = await updateRow("page_blocks", block.id, { slot: block.slot, sort_order: block.sort_order });
    if (res.error) return toast(res.error, "warn");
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
  } else toast("Демо-данные: порядок виден в превью", "ok");
}

// Указаное перетаскивание (touch/pen): на десктопе работает нативный DnD.
function isPointerLike(event) { return event.pointerType === "touch" || event.pointerType === "pen"; }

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
  ghost.style.cssText = "width:" + (r.width || 240) + "px;left:" + event.clientX
    + "px;top:" + event.clientY + "px";
  document.body.append(ghost);
  pDrag = { shell, ghost };
  dragged = shell;
  dragging = true;
  for (const [t, fn] of [["pointermove", pointerMove], ["pointerup", pointerUp],
    ["pointercancel", pointerCancel]]) window.addEventListener(t, fn);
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
  for (const [t, fn] of [["pointermove", pointerMove], ["pointerup", pointerUp],
    ["pointercancel", pointerCancel]]) window.removeEventListener(t, fn);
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
    repaintTimer = setTimeout(() => { clearDecorations(); decorate(); }, 120);
  };
  const observer = new MutationObserver(rerender);
  for (const id of ["view", "sidebar"]) {
    const box = document.getElementById(id);
    if (box) observer.observe(box, { childList: true });
  }
}

// Размещает newly-добавленный модуль в DOM по slot/sort_order.
function placeModule(draft) {
  const box = document.getElementById(draft.slot === "sidebar" ? "sidebar" : "view");
  if (!box) return;
  const fresh = renderBlock(draft, {});
  let next = [...box.children].filter(isShell).find((s) => {
    const sb = s.__liveBlock;
    return sb && (sb.sort_order || 0) > (draft.sort_order || 0);
  });
  if (next) box.insertBefore(fresh, next);
  else box.append(fresh);
  attach(fresh, draft);
}

async function addModuleFlow() {
  const page = await currentPage();
  if (!page) return toast("Не определёна страница", "warn");
  const moduleSel = el("select", { class: "select" },
    ...MODULE_OPTIONS.map(([k, l]) => el("option", { text: l, attrs: { value: k } })));
  const titleInput = el("input", { class: "input", attrs: { type: "text", placeholder: "Заголовок (можно опустить)" } });
  const htmlBox = el("textarea", { class: "textarea", attrs: { spellcheck: "false", placeholder: "<p>Кастомный HTML</p>" } });
  const cssBox = el("textarea", { class: "textarea", attrs: { spellcheck: "false", placeholder: "Селектор { color: #1a1a1a; }" } });
  const slotSel = el("select", { class: "select" },
    el("option", { text: "Основная колонка", attrs: { value: "main" } }),
    el("option", { text: "Боковая колонка", attrs: { value: "sidebar" } }));
  const form = el("div", { class: "stack" },
    field("Модуль", moduleSel), field("Заголовок", titleInput), field("HTML", htmlBox),
    field("CSS", cssBox), field("Колонка", slotSel));
  const modal = openModal({ title: "Добавить модуль", content: form });
  const submit = btn("Добавить", "primary", async () => {
    const slot = slotSel.value;
    const rows = (await loadRows("page_blocks", { visible: true }))
      .filter((b) => Number(b.page_id) === Number(page.id) && b.slot === slot);
    const draft = {
      page_id: page.id, slot, module: moduleSel.value, title: titleInput.value.trim(),
      show_title: true, custom_html: htmlBox.value, custom_css: cssBox.value, settings: {},
      sort_order: rows.length ? (rows[rows.length - 1].sort_order || 0) + 10 : 10,
      is_visible: true, __demo: Boolean(page.__demo),
    };
    if (page.__demo) {
      (await loadRows("page_blocks", { visible: true })).push(draft);
      toast("Демо-модуль добавлен", "ok");
    } else {
      const res = await insertRow("page_blocks", draft);
      if (res.error) return toast(res.error, "warn");
      if (res.data) draft = res.data;
      toast("Модуль добавлен", "ok");
    }
    modal.close();
    placeModule(draft);
    setMode(true);
  });
  form.append(el("div", { class: "row" }, submit));
}

function init() {
  injectStyles();
  const wrap = document.getElementById("live-edit-wrap");
  const box = document.getElementById("live-edit-toggle");
  const adminBtn = document.getElementById("btn-admin");
  if (!wrap || !box || !adminBtn) return;
  const addBtn = btn("＋ Модуль", "ghost", () => addModuleFlow());
  wrap.after(addBtn);
  const syncAdmin = () => {
    const admin = !adminBtn.hasAttribute("hidden");
    wrap.hidden = !admin;
    addBtn.hidden = !admin;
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
  document.addEventListener("keydown", (event) => { if (event.key === "Escape" && pop) closePop(); });
  document.addEventListener("click", (event) => {
    if (!pop || pop.contains(event.target)) return;
    if (event.target && event.target.closest && event.target.closest(".live-edit-btn")) return;
    closePop();
  });
  watchView();
  wireDnD();
}

init();
