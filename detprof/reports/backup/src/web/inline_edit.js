// Правка On-Air: плавающая панель и текст прямо на странице.
// Сохранение идёт точечно через updateRow/updateBlockProps (без вычистки таблиц).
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
      if (row.id === id) return { table: table, row: row };
    }
  }
  return null;
}

function saveProp(blockId, prop, value) {
  const pageId = findBlockPage(blockId);
  if (!pageId) return null;
  return updateBlockProps(pageId, blockId, { [prop]: value });
}

// ————— плавающая панель On-Air —————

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
      id: "onair-toggle", type: "button", text: "Правка: вкл"
    }),
    el("span", { id: "onair-status", text: "правьте текст на странице" })
  ]);
  bar.style.cssText = "position:fixed;right:18px;bottom:18px;z-index:60;" +
    "display:flex;align-items:center;gap:10px;background:#1c2433;" +
    "color:#e8eef7;border:1px solid #2c3a52;border-radius:12px;" +
    "padding:8px 14px;font-size:13px;box-shadow:0 8px 24px rgba(10,20,40,.25)";
  const btn = document.getElementById("onair-toggle");
  if (btn && btn.style) {
    btn.style.cssText = "cursor:pointer;border:1px solid #3b82f6;" +
      "background:#2563eb;color:#fff;border-radius:8px;padding:4px 10px;" +
      "font-size:12px";
  }
  return bar;
}

function removeToolbar() {
  const bar = document.getElementById("onair-bar");
  if (bar && bar.parentNode) bar.parentNode.removeChild(bar);
}

function currentRoute() {
  const clean = String(window.location.hash || "")
    .replace(/^#\/?/, "").split("?")[0];
  return clean || "home";
}

function syncToolbar() {
  const visible = isAdmin() && PAGE_IDS.indexOf(currentRoute()) >= 0;
  if (!visible) {
    removeToolbar();
    return false;
  }
  toolbar();
  return true;
}

// ————— сохранение при уходе с поля —————

async function onBlur(node) {
  const text = node.textContent.replace(/\s+/g, " ").trim();
  const table = node.dataset.editTable;
  const rowId = node.dataset.editId;
  const key = node.dataset.editKey;
  status("сохранение…");
  let saved = null;
  if (table && rowId && key) {
    saved = await updateRow(table, rowId, { [key]: text });
  } else {
    const blockId = node.dataset.block || node.dataset.row;
    const prop = node.dataset.prop || "title";
    saved = saveProp(blockId, prop, text);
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
  if (!root) syncToolbar();
  const nodes = targets(scope);
  for (const node of nodes) makeEditable(node);
  status("правьте текст на странице");
  return nodes.length;
}

export function disableOnAir(root) {
  mode = false;
  for (const node of editable.keys()) {
    node.removeAttribute("contenteditable");
  }
  editable.clear();
  void root;
  status("правка выключена");
}

// ————— самоподключение: панель, переключатель и смена маршрута —————

function bindToggle() {
  document.addEventListener("click", (e) => {
    const btn = e.target && e.target.closest
      ? e.target.closest("#onair-toggle") : null;
    if (!btn) return;
    if (mode) {
      disableOnAir();
      btn.textContent = "Правка: выкл";
    } else {
      enableOnAir();
      btn.textContent = "Правка: вкл";
    }
  });
}

function boot() {
  installContentEditors();
  bindToggle();
  if (syncToolbar() && !mode) {
    enableOnAir();
    toast("On-Air включён");
  }
  window.addEventListener("hashchange", () => {
    window.setTimeout(() => {
      if (syncToolbar()) {
        if (mode) enableOnAir();
      } else {
        mode = false;
      }
    }, 0);
  });
}

boot();

export default enableOnAir;
