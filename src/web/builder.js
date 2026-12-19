// Визуальный конструктор: панель, шапки блоков, перетаскивание и сохранение порядка.
// Правка содержимого живёт в views/home.js (общий редактор TABLES/editRow).

import { updateRow, insertRow, signOut } from "./db.js";
import { TABLES, editRow, openPages } from "./views/home.js";
import { decorateBlocks, iconButton } from "./blocks.js";

const state = { mode: false, bar: null, observer: null, dragged: null, wired: false };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function action(caption, onClick, modifier) {
  const node = el("button", modifier || "btn", caption);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function status(text) {
  const box = state.bar && state.bar.querySelector(".builder-bar__status");
  if (box) { box.textContent = text; }
}

function routeName() {
  const raw = (window.location.hash || "#home").replace(/^#/, "");
  const name = raw.split("/")[0] || "home";
  return name === "admin" ? "home" : name;
}

async function addBlock() {
  await insertRow("page_blocks", {
    route: routeName(),
    module: "rich_text",
    title: "Новый блок",
    content_html: "<p>Заполните текст блока.</p>",
    sort_order: 9999,
    is_visible: true,
  });
  status("Блок добавлен.");
  window.dispatchEvent(new Event("hashchange"));
}

function saveOrder() {
  const jobs = [];
  document.querySelectorAll("[data-drag-group]").forEach((group) => {
    const table = group.dataset.dragGroup;
    if (table === "pages" || (!TABLES[table] && table !== "page_blocks")) { return; }
    group.querySelectorAll("[data-drag-id]").forEach((item, index) => {
      if (item.dataset.dragId) {
        jobs.push(updateRow(table, item.dataset.dragId, { sort_order: (index + 1) * 10 }));
      }
    });
  });
  if (!jobs.length) { status("Нет блоков для сохранения."); return; }
  status("Сохраняем порядок…");
  Promise.all(jobs).then(() => status("Порядок сохранён."))
    .catch((problem) => status(`Порядок не сохранён: ${problem.message}`));
}

function setMode(next) {
  state.mode = next;
  document.body.classList.toggle("builder-on", next);
  const toggle = state.bar && state.bar.querySelector("#builder-toggle");
  if (toggle) {
    toggle.textContent = next ? "Режим: ВКЛ" : "Режим: ВЫКЛ";
    toggle.classList.toggle("builder-bar__btn--on", next);
  }
  decorate();
  watch(next);
}

function makeBar() {
  if (state.bar) { return; }
  state.bar = el("div", "builder-bar");
  state.bar.id = "builder-bar";
  state.bar.hidden = true;
  const toggle = action("Режим: ВЫКЛ", () => setMode(!state.mode), "builder-bar__btn");
  toggle.id = "builder-toggle";
  const add = action("＋ Блок", () => addBlock().catch((problem) => status(problem.message)),
    "builder-bar__btn");
  add.title = "Добавить блок текста на страницу";
  state.bar.append(toggle, add,
    action("Сохранить порядок", saveOrder, "builder-bar__btn"),
    action("Страницы", openPages, "builder-bar__btn"),
    action("Выйти", async () => { await signOut(); disableBuilder(); }, "builder-bar__btn"),
    el("span", "builder-bar__status", ""));
  document.body.append(state.bar);
}
function cardHead(node, onEdit) {
  const head = el("div", "block-head");
  head.dataset.legacyHead = "1";
  const actions = el("div", "block__actions");
  const drag = el("span", "icon-btn icon-btn--drag", "⠿");
  drag.title = "Перетащить";
  actions.append(drag, iconButton("✎", "Изменить", onEdit));
  head.append(actions);
  node.prepend(head);
}

function decorateCards() {
  document.querySelectorAll("[data-edit-table]").forEach((node) => {
    if (node.tagName === "TR" || node.dataset.decorated) { return; }
    node.dataset.decorated = "1";
    cardHead(node, () => editRow(node.dataset.editTable, node.dataset.editId));
  });
}

function decorateRows() {
  document.querySelectorAll("tr[data-edit-table]").forEach((node) => {
    if (node.dataset.decorated) { return; }
    node.dataset.decorated = "1";
    const wrap = el("span", "builder-cell-wrap");
    wrap.append(
      iconButton("✎", "Изменить", () => editRow(node.dataset.editTable, node.dataset.editId)),
      el("span", "builder-cell", "⠿"),
    );
    (node.lastElementChild || node).append(wrap);
    node.dataset.dragId = node.dataset.editId;
  });
}

function decorateGroups() {
  document.querySelectorAll("[data-drag-group]").forEach((group) => {
    if (group.dataset.decorated) { return; }
    group.dataset.decorated = "1";
    group.querySelectorAll("[data-drag-id]").forEach((item) => { item.draggable = true; });
    const table = group.dataset.dragGroup;
    if (table === "page_blocks") { return; }
    const holder = group.tagName === "TBODY" ? document.createElement("tr")
      : ["UL", "OL"].includes(group.tagName) ? document.createElement("li") : el("div");
    const add = action("＋", () => editRow(table), "builder-add");
    add.title = `Добавить: ${TABLES[table] ? TABLES[table].name : "запись"}`;
    add.setAttribute("aria-label", add.title);
    add.dataset.builderAdd = "1";
    if (holder.tagName === "TR") {
      const cell = document.createElement("td");
      cell.colSpan = 9;
      cell.append(add);
      holder.append(cell);
    } else { holder.append(add); }
    holder.dataset.builderAdd = "1";
    group.append(holder);
  });
}

function decorate() {
  if (!state.mode) { return; }
  decorateCards();
  decorateRows();
  decorateGroups();
  const view = document.getElementById("view");
  if (view) { decorateBlocks(view); }
}

function watch(on) {
  if (!on) {
    if (state.observer) { state.observer.disconnect(); }
    state.observer = null;
    return;
  }
  if (state.observer) { return; }
  state.observer = new MutationObserver(() => window.requestAnimationFrame(decorate));
  ["view", "sidebar", "menu-list"].forEach((id) => {
    const node = document.getElementById(id);
    if (node) { state.observer.observe(node, { childList: true, subtree: true }); }
  });
}

function cleanup() {
  watch(false);
  document.querySelectorAll("[data-builder-add]").forEach((node) => node.remove());
  document.querySelectorAll("[data-legacy-head]").forEach((node) => node.remove());
  document.querySelectorAll(".builder-cell-wrap").forEach((wrap) => wrap.remove());
  document.querySelectorAll("[data-block-actions]").forEach((box) => { box.textContent = ""; });
  document.querySelectorAll("[data-block-id] .block-head").forEach((head) => {
    head.hidden = true;
  });
  document.querySelectorAll("[data-block-decorated]").forEach((box) => {
    delete box.dataset.blockDecorated;
    box.draggable = false;
  });
  document.querySelectorAll("[data-decorated]").forEach((node) => {
    delete node.dataset.decorated;
    node.draggable = false;
    node.classList.remove("builder-dragging", "builder-drag-over");
  });
  document.body.classList.remove("builder-on");
}

function wireDrag() {
  document.addEventListener("dragstart", (event) => {
    const item = event.target.closest("[data-drag-id]");
    if (!state.mode || !item) { return; }
    state.dragged = item;
    item.classList.add("builder-dragging");
    event.dataTransfer.setData("text/plain", item.dataset.dragId || "");
  });
  document.addEventListener("dragover", (event) => {
    if (state.mode && event.target.closest("[data-drag-id]")) { event.preventDefault(); }
  });
  document.addEventListener("drop", (event) => {
    const item = event.target.closest("[data-drag-id]");
    if (!state.dragged || !item || item === state.dragged) { return; }
    event.preventDefault();
    const box = item.getBoundingClientRect();
    const after = event.clientY > box.top + box.height / 2;
    item.parentNode.insertBefore(state.dragged, after ? item.nextSibling : item);
  });
  document.addEventListener("dragend", () => {
    if (state.dragged) { state.dragged.classList.remove("builder-dragging"); }
    state.dragged = null;
  });
}

export function enableBuilder(email) {
  makeBar();
  if (!state.wired) { wireDrag(); state.wired = true; }
  state.bar.hidden = false;
  status(email ? `Администратор: ${email}` : "");
  setMode(true);
}

export function disableBuilder() {
  state.mode = false;
  if (state.bar) { state.bar.hidden = true; }
  cleanup();
}

