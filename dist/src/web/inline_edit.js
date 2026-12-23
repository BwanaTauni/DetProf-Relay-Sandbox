// Правка On-Air: тумблер в публичной шапке и правка текста на странице.
// Все текстовые элементы редактируемы в режиме ВКЛ, подсветка — строго
// outline (без сдвигов вёрстки); сохранение — точечное, на blur.
import {
  getPageBlocks,
  updateBlockProps,
  loadRows,
  updateRow,
  isAdmin
} from "./db.js";
import { el, toast } from "./ui.js";
import { installContentEditors } from "./admin_content.js";

const PAGE_IDS = ["home", "team", "clubs", "articles"];
const editable = new Map();
let mode = false;

// ————— поиск владельца текста (страница блока или строка контента) —————

export function findBlockPage(blockId) {
  for (const pageId of PAGE_IDS) {
    const blocks = getPageBlocks(pageId);
    for (const b of blocks) {
      if (b.id === blockId) return pageId;
    }
  }
  return null;
}

export function locateRow(id) {
  for (const table of ["articles", "clubs", "team"]) {
    const rows = loadRows(table);
    for (const row of rows) {
      if (String(row.id) === String(id)) return { table: table, row: row };
    }
  }
  return null;
}

function saveProp(blockId, prop, value) {
  const pageId = findBlockPage(blockId);
  if (!pageId) return null;
  return updateBlockProps(pageId, blockId, { [prop]: value });
}

// ————— стили: тумблер шапки и outline-подсветка правки —————

function ensureStyles() {
  if (document.getElementById("onair-styles")) return;
  const st = el("style", { id: "onair-styles" });
  st.textContent = ".onair-switch{cursor:pointer;border:1px solid " +
    "var(--accent);background:transparent;color:var(--accent);" +
    "border-radius:999px;padding:6px 14px;font-size:13px}\n" +
    ".onair-switch.on{background:var(--accent);color:#fff}\n" +
    ".on-air-edit{outline:1px dashed var(--accent);outline-offset:2px}";
  (document.head || document.body).appendChild(st);
}

// ————— панель On-Air (правый нижний угол) и статус —————

function status(msg, ok) {
  const node = document.getElementById("onair-status");
  if (!node) return;
  node.textContent = msg;
  node.className = ok === undefined ? "" : (ok ? "ok" : "err");
}

function toolbar() {
  let bar = document.getElementById("onair-bar");
  if (bar) return bar;
  bar = el("div", { id: "onair-bar", class: "onair-bar" }, [
    el("span", { class: "onair-title", text: "● On-Air" }),
    el("button", {
      id: "onair-toggle", type: "button", text: "Режим правки: ВКЛ"
    }),
    el("span", { id: "onair-status", text: "правьте текст на странице" })
  ]);
  return bar;
}

function removeToolbar() {
  const bar = document.getElementById("onair-bar");
  if (bar && bar.parentNode) bar.parentNode.removeChild(bar);
}

const PUBLIC_ROUTES = ["home", "team", "clubs", "articles", "article"];

function currentRoute() {
  const marked = document.body && document.body.dataset
    ? document.body.dataset.route : "";
  if (marked) return marked;
  const clean = String(window.location.hash || "")
    .replace(/^#\/?/, "").split("?")[0];
  return clean || "home";
}

function syncToolbar() {
  const visible = isAdmin() && PUBLIC_ROUTES.indexOf(currentRoute()) >= 0;
  if (!visible) {
    removeToolbar();
    return false;
  }
  toolbar();
  return true;
}

// ————— публичная шапка: без образцов акцента, с тумблером On-Air —————

function removeSwatches() {
  for (const node of document.querySelectorAll(
    ".topbar-side .swatches, #site-swatches")) {
    if (node.parentNode) node.parentNode.removeChild(node);
  }
}

function headerSwitch() {
  const bar = document.querySelector(".topbar");
  if (!bar) return;
  let sw = document.getElementById("onair-switch");
  const visible = isAdmin() && PUBLIC_ROUTES.indexOf(currentRoute()) >= 0;
  if (!visible) {
    if (sw && sw.parentNode) sw.parentNode.removeChild(sw);
    return;
  }
  if (sw) return;
  sw = el("button", {
    id: "onair-switch", type: "button", class: "onair-switch",
    text: mode ? "On-Air: ВКЛ" : "On-Air: ВЫКЛ"
  });
  bar.appendChild(sw);
}

function syncSwitches() {
  const sw = document.getElementById("onair-switch");
  if (sw) {
    sw.textContent = mode ? "On-Air: ВКЛ" : "On-Air: ВЫКЛ";
    sw.classList.toggle("on", mode);
  }
  const btn = document.getElementById("onair-toggle");
  if (btn) {
    btn.textContent = mode ? "Режим правки: ВКЛ" : "Режим правки: ВЫКЛ";
    btn.classList.toggle("off", !mode);
  }
}

// ————— поля строк: статьи, клубы, команда -> updateRow —————

function tagRowTable(node, table, id, key) {
  node.setAttribute("data-edit-table", table);
  node.setAttribute("data-edit-id", id);
  node.setAttribute("data-edit-key", key);
}

function markRows(rowSel, table, picks) {
  const rows = loadRows(table);
  for (const sec of document.querySelectorAll("section.block")) {
    const items = sec.querySelectorAll(rowSel);
    for (let i = 0; i < items.length; i++) {
      const rec = rows[i];
      if (!rec) continue;
      for (const pick of picks) {
        const node = items[i].querySelector(pick[0]);
        if (node) tagRowTable(node, table, rec.id, pick[1]);
      }
    }
  }
}

function markRichBodies() {
  for (const sec of document.querySelectorAll("section.block")) {
    const holder = sec.querySelector("[data-block]");
    const blockId = holder ? holder.getAttribute("data-block") : null;
    if (!blockId) continue;
    const loose = [];
    for (const node of sec.children) {
      const tag = node.tagName;
      if (tag !== "P" && tag !== "UL" && tag !== "OL") continue;
      if (node.getAttribute("data-block")) continue;
      loose.push(node);
    }
    if (!loose.length) continue;
    const wrap = document.createElement("div");
    wrap.className = "blk-rt";
    wrap.setAttribute("data-block", blockId);
    wrap.setAttribute("data-prop", "body");
    wrap.setAttribute("data-edit-html", "1");
    sec.insertBefore(wrap, loose[0]);
    for (const node of loose) wrap.appendChild(node);
  }
}

function markEditableRows() {
  markRows(".art-row", "articles",
    [["h3", "title"], ["p", "lead"], [".body", "body"]]);
  markRows(".club-row", "clubs", [["b", "name"], ["small", "schedule"]]);
  markRows(".person", "team", [["b", "name"], ["small", "role"]]);
}

// ————— категории правого сайдбара: ссылки с активом —————

function markCategories() {
  for (const h4 of document.querySelectorAll(".rail .card h4")) {
    if (String(h4.textContent).trim() !== "Рубрики") continue;
    const ul = h4.parentNode && h4.parentNode.querySelector("ul.list");
    if (!ul) continue;
    for (const li of ul.querySelectorAll("li")) {
      const spans = li.querySelectorAll("span");
      const label = spans[spans.length - 1];
      if (!label || label.classList.contains("num")) continue;
      const a = document.createElement("a");
      a.className = "cat";
      a.href = "#articles";
      a.textContent = label.textContent;
      if (li.replaceChild) li.replaceChild(a, label);
      a.addEventListener("click", () => {
        for (const x of ul.querySelectorAll("a.cat")) {
          x.classList.remove("active");
        }
        a.classList.add("active");
      });
    }
  }
}

// ————— сохранение при уходе с поля —————

const RICH_KEYS = { body: 1, text: 1, html: 1 };

async function onBlur(node) {
  const table = node.dataset.editTable;
  const rowId = node.dataset.editId;
  const key = node.dataset.editKey;
  const prop = node.dataset.prop || "title";
  const rich = node.dataset.editHtml === "1" ||
    Boolean(RICH_KEYS[key]) || Boolean(RICH_KEYS[prop]);
  const value = rich
    ? node.innerHTML
    : node.textContent.replace(/\s+/g, " ").trim();
  status("сохранение…");
  let saved = null;
  if (table && rowId && key) {
    saved = await updateRow(table, rowId, { [key]: value });
  } else {
    const blockId = node.dataset.block || node.dataset.row;
    saved = saveProp(blockId, prop, value);
  }
  if (saved) {
    status("Сохранено ✓", true);
    toast("Сохранено: изменения останутся после перезагрузки");
  } else {
    status("Ошибка сохранения ✗", false);
    toast("Ошибка сохранения");
  }
}

function makeEditable(node) {
  if (editable.has(node)) return;
  editable.set(node, true);
  node.setAttribute("contenteditable", "true");
  node.classList.add("on-air-edit");
  node.addEventListener("blur", () => onBlur(node));
  node.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      node.blur();
    }
  });
}

function targets(root) {
  const scope = root || document;
  return scope.querySelectorAll(
    "[data-block][data-prop], .blk-title[data-row], " +
    "[data-edit-table][data-edit-id][data-edit-key]"
  );
}

export function enableOnAir(root) {
  mode = true;
  const scope = root || document;
  if (!root) {
    syncToolbar();
    headerSwitch();
    markRichBodies();
    markEditableRows();
    markCategories();
  }
  const nodes = targets(scope);
  for (const node of nodes) makeEditable(node);
  status("правьте текст на странице");
  syncSwitches();
  return nodes.length;
}

export function disableOnAir(root) {
  mode = false;
  for (const node of editable.keys()) {
    node.removeAttribute("contenteditable");
    node.classList.remove("on-air-edit");
  }
  editable.clear();
  void root;
  status("правка выключена");
  syncSwitches();
}

// ————— самоподключение: шапка, тумблеры и смена маршрута —————

function toggleMode() {
  if (mode) disableOnAir();
  else {
    enableOnAir();
    toast("On-Air включён");
  }
}

function clickGuard(e) {
  if (!mode) return;
  const t = e.target;
  if (!t || !t.closest) return;
  const edit = t.closest("[contenteditable='true'], [data-block][data-prop]," +
    " .blk-title[data-row], [data-edit-table][data-edit-id][data-edit-key]");
  if (!edit) return;
  e.preventDefault();
  e.stopPropagation();
}

function bindToggle() {
  document.addEventListener("click", clickGuard, true);
  document.addEventListener("click", (e) => {
    const btn = e.target && e.target.closest
      ? e.target.closest("#onair-toggle, #onair-switch") : null;
    if (!btn) return;
    toggleMode();
  });
}

function boot() {
  installContentEditors();
  ensureStyles();
  removeSwatches();
  markCategories();
  bindToggle();
  if (syncToolbar()) {
    headerSwitch();
    enableOnAir();
    toast("On-Air включён");
  }
  window.addEventListener("hashchange", () => {
    window.setTimeout(() => {
      removeSwatches();
      if (syncToolbar()) {
        headerSwitch();
        markCategories();
        if (mode) enableOnAir();
      } else {
        mode = false;
        headerSwitch();
      }
    }, 0);
  });
}

boot();

export default enableOnAir;
