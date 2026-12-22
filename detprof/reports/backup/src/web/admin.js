// Полностраничный вход #admin и панель управления Magma.
// mountAdmin(view) подключается из app.js при маршруте #admin.
import {
  PAGES,
  TABS,
  CONTENT,
  accentPresets,
  demoCreds,
  checkAdmin,
  adminNow,
  adminIn,
  adminOut,
  saveAccent,
  resetDemo,
  blockCatalog,
  blockFields,
  listRows,
  saveRow,
  addRow,
  dropRow,
  pageBlocks,
  addPageBlock,
  dropPageBlock,
  movePageBlock,
  saveBlockProps
} from "./admin_data.js";
import { toast } from "./ui.js";

const state = { tab: "builder", page: "home", selected: null, onair: false };

export function mountAdmin(view) {
  if (!adminNow()) {
    renderLogin(view);
    return;
  }
  renderPanel(view);
}

function renderLogin(view) {
  const cred = demoCreds();
  view.innerHTML = '<div class="login-wrap"><div class="login-card">' +
    "<h1>#admin</h1>" +
    '<p class="hint">Демо-вход для проверки двух ролей: ' +
    cred.login + " / " + cred.password + "</p>" +
    '<div class="field"><label>Логин</label>' +
    '<input id="login-name" autocomplete="username"></div>' +
    '<div class="field"><label>Пароль</label>' +
    '<input id="login-pass" type="password" ' +
    'autocomplete="current-password"></div>' +
    '<p class="err" id="login-err" hidden>Не подходит логин или пароль</p>' +
    '<button class="btn solid" id="login-go" type="button">Войти</button>' +
    '<p><a href="#home">← вернуться на сайт</a></p>' +
    "</div></div>";
  bindLogin(view);
}

function bindLogin(view) {
  const tryLogin = () => {
    const name = view.querySelector("#login-name").value.trim();
    const pass = view.querySelector("#login-pass").value;
    if (checkAdmin(name, pass)) {
      adminIn();
      renderPanel(view);
    } else {
      view.querySelector("#login-err").hidden = false;
    }
  };
  view.querySelector("#login-go").addEventListener("click", tryLogin);
  view.querySelector("#login-pass").addEventListener("keydown", (e) => {
    if (e.key === "Enter") tryLogin();
  });
}

function renderPanel(view) {
  view.innerHTML = '<div class="admin-page">' + renderToolbar() +
    renderTabs() + '<div id="admin-body"></div>' +
    '<div class="admin-status" id="admin-status">Готово. Данные' +
    " хранятся в браузере (демо-режим).</div></div>";
  bindPanel(view);
  renderTabBody(view);
}

function renderToolbar() {
  const swatches = accentPresets().map((c) =>
    '<button class="sw" type="button" data-accent="' + c +
    '" style="--sw:' + c + '" aria-label="' + c + '"></button>'
  ).join("");
  return '<div class="admin-toolbar"><span class="title">#admin</span>' +
    '<span class="onair-box">On-Air <button class="switch" id="onair" ' +
    'type="button" aria-label="Правка текста на месте"></button></span>' +
    '<div class="spacer"></div><span class="topbar-hint">Акцент</span>' +
    '<div class="swatches" id="admin-swatches">' + swatches +
    '<input type="color" id="accent-pick" value="#e8590c" ' +
    'aria-label="Свой цвет"></div>' +
    '<button class="icon-btn" id="reset-demo" type="button">' +
    "Сбросить демо</button>" +
    '<button class="icon-btn" id="logout" type="button">Выйти</button>' +
    "</div>";
}

function renderTabs() {
  const tabs = TABS.map((t) =>
    '<button class="' + (t.id === state.tab ? "active" : "") +
    '" type="button" data-tab="' + t.id + '">' + t.label + "</button>"
  ).join("");
  return '<div class="admin-tabs" id="admin-tabs">' + tabs + "</div>";
}

function bindPanel(view) {
  for (const btn of view.querySelectorAll("[data-tab]")) {
    btn.addEventListener("click", () => {
      state.tab = btn.dataset.tab;
      state.selected = null;
      renderPanel(view);
    });
  }
  for (const btn of view.querySelectorAll("[data-accent]")) {
    btn.addEventListener("click", () => accentLive(view, btn.dataset.accent));
  }
  const pick = view.querySelector("#accent-pick");
  pick.addEventListener("input", () => accentLive(view, pick.value, true));
  pick.addEventListener("change", () => saveAccent(pick.value));
  view.querySelector("#logout").addEventListener("click", () => {
    adminOut();
    renderLogin(view);
  });
  view.querySelector("#reset-demo").addEventListener("click", () => {
    resetDemo();
    toast("Демо-данные сброшены");
    renderPanel(view);
  });
  view.querySelector("#onair").addEventListener("click", () => {
    onAirToggle(view);
  });
}

function accentLive(view, color, soft) {
  if (!color) return;
  document.documentElement.style.setProperty("--accent", color);
  for (const btn of view.querySelectorAll("[data-accent]")) {
    btn.classList.toggle("active", btn.dataset.accent === color);
  }
  const pick = view.querySelector("#accent-pick");
  if (pick && pick.value !== color) pick.value = color;
  if (!soft) saveAccent(color);
  const status = view.querySelector("#admin-status");
  if (status) status.textContent = "Акцент: " + color + " (применён сразу)";
}

function renderTabBody(view) {
  if (state.tab === "builder") renderBuilder(view);
  else if (state.tab === "look") renderLook(view);
  else renderTable(view, state.tab);
}

// ————— вкладка «Конструктор»: палитра, холст, свойства —————

function renderBuilder(view) {
  const body = view.querySelector("#admin-body");
  const pageBtns = PAGES.map((p) =>
    '<button class="' + (p.id === state.page ? "active" : "") +
    '" type="button" data-page="' + p.id + '">' + p.title + "</button>"
  ).join("");
  const title = (PAGES.find((p) => p.id === state.page) || {}).title || "";
  body.innerHTML = '<div class="admin-grid">' +
    '<div class="panel" id="palette"><h5>Блоки (перетащить)</h5>' +
    renderPalette() + "</div>" +
    '<div class="panel"><h5>Страница: ' + title + "</h5>" +
    '<div class="admin-tabs" id="page-tabs">' + pageBtns + "</div>" +
    '<div class="canvas" id="canvas">' + renderCanvas() + "</div></div>" +
    '<div class="panel" id="props"><h5>Свойства блока</h5>' +
    renderProps() + "</div></div>";
  bindBuilder(view);
}

function renderPalette() {
  return blockCatalog().map((b) =>
    '<div class="palette-item" draggable="true" data-type="' + b.type +
    '"><span class="grip">⋮⋮</span>' + b.label + "</div>"
  ).join("");
}

function renderCanvas() {
  const blocks = pageBlocks(state.page);
  if (!blocks.length) {
    return '<div class="drop-note">Перетащите блок из палитры сюда</div>';
  }
  return blocks.map((b, i) => {
    const label = (b.props && (b.props.title || b.props.name)) || b.type;
    return '<div class="canvas-block' +
      (state.selected === b.id ? " selected" : "") +
      '" draggable="true" data-id="' + b.id + '" data-index="' + i + '">' +
      '<span class="grip">⋮⋮</span><span class="blk-title" data-row="' +
      b.id + '">' + label + "</span>" +
      '<button class="icon-btn" type="button" data-move="up" data-index="' +
      i + '" title="Выше">▲</button>' +
      '<button class="icon-btn" type="button" data-move="down" data-index="' +
      i + '" title="Ниже">▼</button>' +
      '<button class="icon-btn" type="button" data-del="' + b.id +
      '" title="Удалить">✕</button>' +
      '<span class="type">' + b.type + "</span></div>";
  }).join("");
}

function renderProps() {
  const blocks = pageBlocks(state.page);
  const block = blocks.find((b) => b.id === state.selected);
  if (!block) {
    return '<div class="drop-note">Выберите блок на холсте, чтобы ' +
      "править его свойства</div>";
  }
  const fields = blockFields(block.type).map((f) => {
    const val = (block.props && block.props[f.key]) || "";
    return '<div class="field"><label>' + f.label + "</label>" +
      '<input data-prop-key="' + f.key + '" value="' + String(val)
        .replace(/"/g, "&quot;") + '"></div>';
  }).join("");
  return '<p class="topbar-hint">Блок ' + block.id + " (" + block.type +
    ")</p>" + fields;
}

function bindBuilder(view) {
  for (const btn of view.querySelectorAll("[data-page]")) {
    btn.addEventListener("click", () => {
      state.page = btn.dataset.page;
      state.selected = null;
      renderBuilder(view);
    });
  }
  bindDnD(view);
  bindRowButtons(view);
  bindProps(view);
}

function bindDnD(view) {
  const canvas = view.querySelector("#canvas");
  for (const item of view.querySelectorAll(".palette-item")) {
    item.addEventListener("dragstart", (e) => {
      e.dataTransfer.setData("text/plain",
        JSON.stringify({ kind: "new", type: item.dataset.type }));
    });
  }
  for (const row of view.querySelectorAll(".canvas-block")) {
    row.addEventListener("dragstart", (e) => {
      row.classList.add("dragging");
      e.dataTransfer.setData("text/plain",
        JSON.stringify({ kind: "move", index: Number(row.dataset.index) }));
    });
    row.addEventListener("dragend", () => row.classList.remove("dragging"));
  }
  canvas.addEventListener("dragover", (e) => {
    e.preventDefault();
    canvas.classList.add("drop-target");
  });
  canvas.addEventListener("dragleave", () => {
    canvas.classList.remove("drop-target");
  });
  canvas.addEventListener("drop", (e) => {
    e.preventDefault();
    canvas.classList.remove("drop-target");
    let data = {};
    try {
      data = JSON.parse(e.dataTransfer.getData("text/plain"));
    } catch (err) {
      data = {};
    }
    const at = dropIndex(canvas, e.clientY);
    if (data.kind === "new") addPageBlock(state.page, data.type, at);
    else if (data.kind === "move") movePageBlock(state.page, data.index, at);
    state.selected = null;
    renderBuilder(view);
  });
}

function dropIndex(canvas, clientY) {
  const rows = Array.from(canvas.querySelectorAll(".canvas-block"));
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i].getBoundingClientRect();
    if (clientY < r.top + r.height / 2) return i;
  }
  return rows.length;
}

function bindRowButtons(view) {
  for (const btn of view.querySelectorAll("[data-move]")) {
    btn.addEventListener("click", () => {
      const i = Number(btn.dataset.index);
      const to = btn.dataset.move === "up" ? i - 1 : i + 2;
      movePageBlock(state.page, i, to);
      renderBuilder(view);
    });
  }
  for (const btn of view.querySelectorAll("[data-del]")) {
    btn.addEventListener("click", () => {
      dropPageBlock(state.page, btn.dataset.del);
      state.selected = null;
      renderBuilder(view);
    });
  }
  for (const row of view.querySelectorAll(".canvas-block")) {
    row.addEventListener("click", (e) => {
      if (e.target.closest("[data-move],[data-del]")) return;
      state.selected = row.dataset.id;
      renderBuilder(view);
    });
  }
}

function bindProps(view) {
  for (const input of view.querySelectorAll("[data-prop-key]")) {
    input.addEventListener("change", () => {
      const key = input.dataset.propKey;
      saveBlockProps(state.page, state.selected, { [key]: input.value });
      renderBuilder(view);
    });
  }
}

// ————— вкладки контента: статьи, клубы, команда —————

function renderTable(view, table) {
  const conf = CONTENT[table];
  const rows = listRows(table).map((row) => {
    const inputs = conf.fields.map((f) =>
      '<div class="field"><label>' + f.label + "</label>" +
      '<input data-row="' + row.id + '" data-key="' + f.key + '" value="' +
      String(row[f.key] === undefined ? "" : row[f.key])
        .replace(/"/g, "&quot;") + '"></div>'
    ).join("");
    return '<div class="canvas-block" style="display:block">' +
      '<div style="display:flex;align-items:center;gap:10px">' +
      "<b>" + (row[conf.fields[0].key] || row.id) + "</b>" +
      '<button class="icon-btn" type="button" data-drop-row="' + row.id +
      '" style="margin-left:auto">Удалить</button></div>' + inputs + "</div>";
  }).join("");
  view.querySelector("#admin-body").innerHTML =
    '<div class="panel" style="margin:18px 22px">' +
    '<h5>Управление: ' + table + "</h5>" +
    '<button class="btn" type="button" id="add-row">+ добавить</button>' +
    '<div class="canvas" style="margin-top:14px">' +
    (rows || '<div class="drop-note">Пока пусто</div>') + "</div></div>";
  bindTable(view, table);
}

function bindTable(view, table) {
  for (const input of view.querySelectorAll("[data-row][data-key]")) {
    input.addEventListener("change", () => {
      saveRow(table, input.dataset.row, { [input.dataset.key]: input.value });
      toast("Сохранено");
    });
  }
  for (const btn of view.querySelectorAll("[data-drop-row]")) {
    btn.addEventListener("click", () => {
      dropRow(table, btn.dataset.dropRow);
      renderTable(view, table);
    });
  }
  view.querySelector("#add-row").addEventListener("click", () => {
    addRow(table);
    renderTable(view, table);
  });
}

// ————— вкладка «Оформление»: акцент и сброс —————

function renderLook(view) {
  const swatches = accentPresets().map((c) =>
    '<button class="sw" type="button" data-accent="' + c +
    '" style="--sw:' + c + ';width:28px;height:28px" aria-label="' + c +
    '"></button>'
  ).join("");
  view.querySelector("#admin-body").innerHTML =
    '<div class="panel" style="margin:18px 22px"><h5>Цвет-акцент</h5>' +
    '<p class="topbar-hint">Меняется в реальном времени для всего сайта.</p>' +
    '<div class="swatches" style="gap:12px;margin:12px 0">' + swatches +
    '<input type="color" id="look-pick" value="#e8590c"></div>' +
    '<button class="btn ghost" id="look-reset" type="button">' +
    "Сбросить демо-данные</button></div>";
  bindLook(view);
}

function bindLook(view) {
  for (const btn of view.querySelectorAll("[data-accent]")) {
    btn.addEventListener("click", () => accentLive(view, btn.dataset.accent));
  }
  const pick = view.querySelector("#look-pick");
  pick.addEventListener("input", () => accentLive(view, pick.value, true));
  pick.addEventListener("change", () => saveAccent(pick.value));
  view.querySelector("#look-reset").addEventListener("click", () => {
    resetDemo();
    toast("Демо-данные сброшены");
    renderPanel(view);
  });
}

// ————— On-Air: правка текста прямо на странице —————

function onAirToggle(view) {
  state.onair = !state.onair;
  view.querySelector("#onair").classList.toggle("on", state.onair);
  if (!state.onair) {
    renderTabBody(view);
    toast("On-Air выключен");
    return;
  }
  toast("On-Air включён: правьте текст прямо на холсте");
  import("./inline_edit.js")
    .then((mod) => {
      const start = mod && (mod.enableOnAir || mod.startOnAir || mod.default);
      if (typeof start === "function") start(view);
      else fallbackOnAir(view);
    })
    .catch(() => fallbackOnAir(view));
}

function fallbackOnAir(view) {
  for (const node of view.querySelectorAll(".blk-title")) {
    node.setAttribute("contenteditable", "true");
    node.addEventListener("blur", () => {
      saveBlockProps(state.page, node.dataset.row, {
        title: node.textContent.trim()
      });
      toast("Текст сохранён");
    });
  }
}
