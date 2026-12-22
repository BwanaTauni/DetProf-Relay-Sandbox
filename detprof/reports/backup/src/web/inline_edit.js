// Правка On-Air: текст прямо на странице с сохранением в демо-базу.
// Изменения пишутся в localStorage через db.js и переживают перезагрузку.
import {
  getPageBlocks,
  updateBlockProps,
  loadRows,
  updateRow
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
  if (!pageId) return false;
  updateBlockProps(pageId, blockId, { [prop]: value });
  return true;
}

function saveRowField(table, id, key, value) {
  return Boolean(updateRow(table, id, { [key]: value }));
}

// ————— сохранение при уходе с поля —————

function onBlur(node) {
  const text = node.textContent.replace(/\s+/g, " ").trim();
  const table = node.dataset.editTable;
  const rowId = node.dataset.editId;
  const key = node.dataset.editKey;
  let saved = false;
  if (table && rowId && key) {
    saved = saveRowField(table, rowId, key, text);
  } else {
    const blockId = node.dataset.block || node.dataset.row;
    const prop = node.dataset.prop || "title";
    saved = saveProp(blockId, prop, text);
  }
  if (saved) toast("Сохранено: изменения останутся после перезагрузки");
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

function showBadge(root) {
  const host = root.body || root;
  if (!host || !host.querySelector) return;
  if (host.querySelector("#onair-badge")) return;
  const badge = el("span", {
    id: "onair-badge",
    class: "onair-badge",
    text: "On-Air: правьте текст прямо здесь"
  });
  if (host.insertBefore && host.firstChild) {
    host.insertBefore(badge, host.firstChild);
  } else if (host.appendChild) {
    host.appendChild(badge);
  }
}

// ————— включение и выключение правки —————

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
  showBadge(scope);
  const nodes = targets(scope);
  for (const node of nodes) makeEditable(node);
  toast("On-Air включён");
  return nodes.length;
}

export function disableOnAir(root) {
  mode = false;
  for (const node of editable.keys()) {
    node.removeAttribute("contenteditable");
  }
  editable.clear();
  const scope = root || document;
  const host = scope.body || scope;
  const badge = host && host.querySelector ? host.querySelector("#onair-badge") : null;
  if (badge && badge.parentNode) badge.parentNode.removeChild(badge);
}

// ————— самоподключение: переключатель и смена маршрута —————

function syncFromToggle() {
  const btn = document.getElementById("onair");
  if (!btn) return;
  if (btn.classList.contains("on")) enableOnAir(document);
  else disableOnAir(document);
}

function watch() {
  installContentEditors();
  document.addEventListener("click", (e) => {
    const node = e.target && e.target.closest ? e.target.closest("#onair") : null;
    if (node) window.setTimeout(syncFromToggle, 0);
  });
  window.addEventListener("hashchange", () => {
    if (mode) window.setTimeout(() => enableOnAir(document), 0);
  });
}

watch();

export default enableOnAir;
