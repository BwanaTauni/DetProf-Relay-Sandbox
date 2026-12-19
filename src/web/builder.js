// ?????????? ???????????: ??????, ?????????????? ? ?????????? ???????.
// ?????? ??????????? ????? ? views/home.js (????? ???????? TABLES/editRow).

import { updateRow, signOut } from "./db.js";
import { TABLES, editRow, openPages } from "./views/home.js";

const state = { mode: false, bar: null, observer: null, dragged: null };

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
function say(text) {
  const box = document.getElementById("site-notice");
  if (box) { box.textContent = text; box.hidden = false; }
}

function saveOrder() {
  const jobs = [];
  document.querySelectorAll("[data-drag-group]").forEach((group) => {
    const table = group.dataset.dragGroup;
    if (!TABLES[table] || table === "pages") { return; }
    group.querySelectorAll("[data-drag-id]").forEach((item, index) => {
      if (item.dataset.dragId) {
        jobs.push(updateRow(table, item.dataset.dragId, { sort_order: (index + 1) * 10 }));
      }
    });
  });
  if (!jobs.length) { say("??? ?????? ??? ??????????."); return; }
  say("????????? ????????");
  Promise.all(jobs).then(() => say("??????? ????????."))
    .catch((problem) => say(`??????? ?? ????????: ${problem.message}`));
}

function setMode(next) {
  state.mode = next;
  document.body.classList.toggle("builder-on", next);
  const toggle = state.bar && state.bar.querySelector("#builder-toggle");
  if (toggle) {
    toggle.textContent = `????? ????????????: ${next ? "???" : "????"}`;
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
  const toggle = action("????? ????????????: ????",
    () => setMode(!state.mode), "builder-bar__btn");
  toggle.id = "builder-toggle";
  state.bar.append(toggle,
    action("????????? ???????", saveOrder, "builder-bar__btn"),
    action("????????", openPages, "builder-bar__btn"),
    action("?????", async () => { await signOut(); disableBuilder(); }, "builder-bar__btn"));
  document.body.append(state.bar);
}

function decorate() {
  if (!state.mode) { return; }
  document.querySelectorAll("[data-edit-table]").forEach((node) => {
    if (node.dataset.decorated) { return; }
    node.dataset.decorated = "1";
    const edit = () => editRow(node.dataset.editTable, node.dataset.editId);
    if (node.tagName === "TR") {
      const wrap = el("span", "builder-cell-wrap");
      wrap.append(action("?", edit, "builder-cell"), el("span", "builder-cell", "?"));
      (node.lastElementChild || node).append(wrap);
      node.dataset.dragId = node.dataset.editId;
    } else {
      node.append(el("span", "builder-handle", "?"), action("? ????????", edit, "builder-edit"));
    }
  });
  document.querySelectorAll("[data-drag-group]").forEach((group) => {
    if (group.dataset.decorated) { return; }
    group.dataset.decorated = "1";
    group.querySelectorAll("[data-drag-id]").forEach((item) => { item.draggable = true; });
    const table = group.dataset.dragGroup;
    const holder = group.tagName === "TBODY" ? document.createElement("tr")
      : ["UL", "OL"].includes(group.tagName) ? document.createElement("li") : el("div");
    const add = action(`+ ????????: ${TABLES[table] ? TABLES[table].name : "??????"}`,
      () => editRow(table), "builder-add");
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
  document.querySelectorAll(".builder-cell-wrap").forEach((wrap) => {
    (wrap.closest("td") || wrap).remove();
  });
  document.querySelectorAll(".builder-edit, .builder-handle").forEach((node) => node.remove());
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
  wireDrag();
  state.bar.hidden = false;
  say(email ? `?????????????: ${email}` : "");
  setMode(true);
}

export function disableBuilder() {
  state.mode = false;
  if (state.bar) { state.bar.hidden = true; }
  cleanup();
}
