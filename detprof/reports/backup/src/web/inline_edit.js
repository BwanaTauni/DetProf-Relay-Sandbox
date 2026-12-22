// Правка On-Air: плавающая панель на публичных страницах для админа.
// Тумблер «Режим правки: ВКЛ/ВЫКЛ» и живой статус; запись идёт точечно
// через updateRow (статьи) и updateBlockProps (блоки) — без вычистки таблиц.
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

// ————— плавающая панель On-Air (правый нижний угол) —————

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

// ————— поля статей: title/lead/body -> updateRow —————

function tagRow(node, id, key) {
  node.setAttribute("data-edit-table", "articles");
  node.setAttribute("data-edit-id", id);
  node.setAttribute("data-edit-key", key);
}

function markArticles() {
  const rows = loadRows("articles");
  for (const sec of document.querySelectorAll("section.block")) {
    const items = sec.querySelectorAll(".art-row");
    for (let i = 0; i < items.length; i++) {
      const a = rows[i];
      if (!a) continue;
      const h3 = items[i].querySelector("h3");
      const p = items[i].querySelector("p");
      const body = items[i].querySelector(".body");
      if (h3) tagRow(h3, a.id, "title");
      if (p) tagRow(p, a.id, "lead");
      if (body) tagRow(body, a.id, "body");
    }
  }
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
  if (!root) {
    syncToolbar();
    markArticles();
  }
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

// ————— самоподключение: панель, тумблер и смена маршрута —————

function bindToggle() {
  document.addEventListener("click", (e) => {
    const btn = e.target && e.target.closest
      ? e.target.closest("#onair-toggle") : null;
    if (!btn) return;
    if (mode) {
      disableOnAir();
      btn.textContent = "Режим правки: ВЫКЛ";
      btn.classList.add("off");
    } else {
      enableOnAir();
      btn.textContent = "Режим правки: ВКЛ";
      btn.classList.remove("off");
      toast("On-Air включён");
    }
  });
}

function boot() {
  installContentEditors();
  markCategories();
  bindToggle();
  if (syncToolbar()) {
    enableOnAir();
    toast("On-Air включён");
  }
  window.addEventListener("hashchange", () => {
    window.setTimeout(() => {
      if (syncToolbar()) {
        markCategories();
        if (mode) enableOnAir();
      } else {
        mode = false;
      }
    }, 0);
  });
}

boot();

export default enableOnAir;
