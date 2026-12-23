// admin.js — панель администратора Magma: Supabase Table Editor + Конструктор.
// mountAdmin(view) подключается из app.js при маршруте #admin.
import {
  PAGES,
  TABLES,
  tableCols,
  tableRows,
  setCell,
  insertTableRow,
  deleteTableRows,
  demoCreds,
  adminNow,
  adminIn,
  adminOut,
  blockCatalog,
  blockFields,
  pageBlocks,
  addPageBlock,
  dropPageBlock,
  movePageBlock,
  saveBlockProps,
  themeGet,
  themeSet,
  dbStatus,
  overviewCounts
} from "./admin_data.js";
import { toast } from "./ui.js";
import { signIn, getSettings } from "./db.js";

const state = {
  table: "overview",
  filter: "",
  sortKey: "id",
  sortDir: 1,
  page: 1,
  perPage: 100,
  selected: {},
  cpage: "home",
  block: null,
};

const STYLE = [
  "<style>",
  ".studio{display:flex;min-height:100vh;background:var(--adm-bg,#171717);",
  "color:var(--adm-ink,#e5e5e5)}\n",
  ".studio .icon-rail{width:52px;flex:0 0 52px;display:flex;",
  "flex-direction:column;align-items:center;gap:6px;padding:10px 0;",
  "border-right:1px solid var(--adm-line,#2e2e2e)}\n",
  ".studio .icon-rail .logo{font:700 18px Georgia,serif;",
  "color:var(--accent,#3b82f6);margin-bottom:8px}\n",
  ".studio .icon-rail button{width:36px;height:36px;border-radius:8px;",
  "border:1px solid transparent;background:transparent;cursor:pointer;",
  "color:var(--adm-muted,#a3a3a3)}\n",
  ".studio .icon-rail button:hover,.studio .icon-rail button.active{",
  "background:var(--adm-panel,#1f1f1f);color:var(--accent,#3b82f6)}\n",
  ".studio .table-list{width:220px;flex:0 0 220px;padding:12px 10px;",
  "border-right:1px solid var(--adm-line,#2e2e2e);font-size:13px}\n",
  ".studio .table-list .schema{color:var(--adm-muted,#a3a3a3);",
  "margin:10px 0 6px;font-size:11px;letter-spacing:.06em;text-transform:uppercase}\n",
  ".studio .table-list button.row{display:flex;width:100%;gap:8px;",
  "align-items:center;padding:6px 8px;border:0;border-radius:6px;",
  "background:transparent;color:inherit;cursor:pointer;text-align:left}\n",
  ".studio .table-list button.row:hover,.studio .table-list button.row.active{",
  "background:var(--adm-panel,#1f1f1f);color:var(--accent,#3b82f6)}\n",
  ".studio .table-list .cnt{margin-left:auto;color:var(--adm-muted,#a3a3a3)}\n",
  ".studio .admin-main{flex:1;display:flex;flex-direction:column;min-width:0}\n",
  ".studio .studio-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;",
  "padding:10px 14px;border-bottom:1px solid var(--adm-line,#2e2e2e)}\n",
  ".studio .studio-bar input[type=text]{flex:1;min-width:180px;max-width:420px}\n",
  ".studio .chip{border:1px solid var(--adm-line,#2e2e2e);border-radius:999px;",
  "padding:3px 10px;font-size:12px;color:var(--adm-muted,#a3a3a3)}\n",
  ".studio .chip.ok{color:#4ade80;border-color:#4ade80}\n",
  ".studio .palette{display:flex;gap:8px;align-items:center;",
  "padding:10px 14px;flex-wrap:wrap}\n",
  ".studio .palette .lbl{font-size:12px;color:var(--adm-muted,#a3a3a3);",
  "margin-right:6px}\n",
  ".studio .palette .sw{width:22px;height:22px;border-radius:50%;",
  "border:1px solid var(--adm-line,#2e2e2e);cursor:pointer}\n",
  ".studio .palette .sw.active{outline:2px solid #fff;outline-offset:2px}\n",
  ".studio{--accent:#3b82f6}.studio .overview{padding:22px 24px}\n",
  ".studio .ov-head{display:flex;gap:12px}.studio .ov-head h2{",
  "margin:0;font-size:20px}\n",
  ".studio .ov-stats{display:flex;gap:12px;margin:18px 0;flex-wrap:wrap}\n",
  ".studio .ov-stat{min-width:150px;padding:14px 16px;border-radius:10px;",
  "border:1px solid var(--adm-line,#2e2e2e)}\n",
  ".studio .ov-stat b{font-size:26px;display:block}",
  ".studio .ov-stat span{font-size:12px;color:var(--adm-muted,#a3a3a3)}\n",
  ".studio .ov-cards{display:grid;grid-template-columns:repeat(3,1fr);",
  "gap:12px}\n",
  ".studio .ov-card{cursor:pointer;text-align:left;padding:16px;",
  "border:1px solid var(--adm-line,#2e2e2e);border-radius:10px;",
  "background:var(--adm-panel,#1f1f1f);color:inherit}\n",
  ".studio .ov-card:hover{border-color:var(--accent,#3b82f6)}\n",
  ".studio .ov-card b{display:block;margin-top:8px;font-size:14px}\n",
  ".studio .table-list .row .col{display:flex;flex-direction:column;",
  "min-width:0}\n",
  ".studio .table-list small.desc{font-size:10px;color:var(--adm-muted,#a3a3a3)}\n",
  ".text-modal{position:fixed;inset:0;background:rgba(0,0,0,.55);",
  "display:flex;align-items:center;justify-content:center;z-index:60}\n",
  ".text-modal-box{width:min(720px,92vw);background:var(--adm-panel,#1f1f1f);",
  "border:1px solid var(--adm-line,#2e2e2e);border-radius:12px;padding:16px}\n",
  ".text-modal-head{font-size:12px;color:var(--adm-muted,#a3a3a3);",
  "margin:0 0 8px}\n",
  ".text-modal-box textarea{width:100%;height:320px;resize:vertical;",
  "box-sizing:border-box;padding:10px;border-radius:8px;",
  "border:1px solid var(--adm-line,#2e2e2e);background:transparent;",
  "color:inherit;font:inherit}\n",
  ".text-modal-foot{display:flex;gap:8px;justify-content:flex-end;",
  "margin-top:12px}\n",
  ".grid .cell-long{cursor:pointer;text-align:left;max-width:260px;",
  "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;",
  "background:transparent;border:1px dashed var(--adm-line,#2e2e2e);",
  "border-radius:6px;padding:3px 8px;color:inherit;font:inherit}\n",
  ".studio .grid-wrap{flex:1;overflow:auto;padding:0 14px 10px}\n",
  ".studio .grid{width:100%;border-collapse:collapse;font-size:13px}\n",
  ".studio .grid th{position:sticky;top:0;text-align:left;cursor:pointer;",
  "white-space:nowrap;padding:8px 10px;background:var(--adm-panel,#1f1f1f);",
  "border-bottom:1px solid var(--adm-line,#2e2e2e)}\n",
  ".studio .grid td{padding:3px 6px;max-width:280px;overflow:hidden;",
  "text-overflow:ellipsis;white-space:nowrap;",
  "border-bottom:1px solid var(--adm-line,#2e2e2e)}\n",
  ".studio .grid tr:hover td{background:rgba(59,130,246,.07)}\n",
  ".studio .grid td input.cell{width:100%;font:inherit;padding:4px 6px;",
  "border:1px solid transparent;border-radius:6px;background:transparent;",
  "color:inherit}\n",
  ".studio .grid td input.cell:focus{outline:none;",
  "border-color:var(--accent,#3b82f6)}\n",
  ".studio .pager{display:flex;gap:10px;align-items:center;padding:10px 14px;",
  "font-size:12px;color:var(--adm-muted,#a3a3a3);",
  "border-top:1px solid var(--adm-line,#2e2e2e)}\n",
  ".studio .pager select{margin-left:auto}\n",
  "</style>"
].join("");

function esc(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/"/g, "&quot;");
}

export function mountAdmin(view) {
  if (!adminNow()) {
    renderLogin(view);
    return;
  }
  renderStudio(view);
}

// ——— тема админки по email (контракт themes.css) ———
function currentEmail() {
  return String(demoCreds().login || "admin");
}

function applyTheme(root) {
  const theme = themeGet(currentEmail()) === "light" ? "light" : "dark";
  root.classList.remove("admin-studio-dark", "admin-studio-light");
  root.classList.add(theme === "light" ? "admin-studio-light" : "admin-studio-dark");
  root.dataset.adminTheme = theme;
}

function toggleTheme(view) {
  const next = themeGet(currentEmail()) === "light" ? "dark" : "light";
  themeSet(currentEmail(), next);
  toast(next === "light" ? "Светлая тема" : "Тёмная тема Studio");
  renderStudio(view);
}

// ——— вход ———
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

// Вход: Supabase Auth (signInWithPassword) + rpc('is_admin'), демо — локально.
function bindLogin(view) {
  const tryLogin = async () => {
    const name = view.querySelector("#login-name").value.trim();
    const pass = view.querySelector("#login-pass").value;
    const res = await signIn(name, pass);
    if (res && res.ok) {
      adminIn();
      renderStudio(view);
    } else {
      view.querySelector("#login-err").hidden = false;
    }
  };
  view.querySelector("#login-go").addEventListener("click", tryLogin);
  view.querySelector("#login-pass").addEventListener("keydown", (e) => {
    if (e.key === "Enter") tryLogin();
  });
}

// ——— оболочка Table Editor: иконки, список таблиц, рабочая область ———
function renderStudio(view) {
  view.innerHTML = '<div class="shell studio" id="admin-shell">' + STYLE +
    renderIconRail() + renderTableList() +
    '<main class="admin-main"><div id="main-body"></div></main></div>';
  applyTheme(view.querySelector("#admin-shell"));
  bindShell(view);
  renderMain(view);
}

function renderIconRail() {
  const t = state.table === "constructor";
  return '<aside class="icon-rail"><span class="logo">M</span>' +
    '<button type="button" data-act="tables" title="Таблицы"' +
    (t ? "" : ' class="active"') + ">▦</button>" +
    '<button type="button" data-table="constructor" ' +
    'title="Конструктор блоков"' + (t ? ' class="active"' : "") + ">✎</button>" +
    '<div class="spacer"></div>' +
    '<button type="button" data-act="theme" title="Тема">◐</button>' +
    '<button type="button" data-act="logout" title="Выйти">⏻</button></aside>';
}

function renderTableList() {
  const items = TABLES.map((t) =>
    '<button class="row' + (t.name === state.table ? " active" : "") +
    '" type="button" data-table="' + t.name + '"><span>' + t.icon + "</span>" +
    '<span class="col"><b>' + esc(t.title || t.name) + "</b>" +
    '<small class="desc">' + esc(t.desc || "") + "</small></span>" +
    '<span class="cnt">' + tableRows(t.name).length + "</span></button>"
  ).join("");
  return '<aside class="table-list"><b>Magma-Team</b>' +
    '<div class="schema">schema public</div>' +
    '<input type="text" id="table-search" placeholder="Search tables...">' +
    '<button class="btn ghost" type="button" disabled ' +
    'title="В демо-режиме схема фиксирована">+ New table</button>' +
    '<button class="row' + (state.table === "overview" ? " active" : "") +
    '" type="button" data-table="overview"><span>◈</span>' +
    '<span class="col"><b>Обзор проекта</b>' +
    '<small class="desc">статус базы, счётчики, быстрый переход</small>' +
    "</span></button>" +
    '<div class="schema">Таблицы</div>' + items +
    '<div class="schema">Страницы</div>' +
    '<button class="row' + (state.table === "constructor" ? " active" : "") +
    '" type="button" data-table="constructor"><span>✎</span>' +
    "<span>Конструктор блоков</span></button></aside>";
}

function bindShell(view) {
  for (const btn of view.querySelectorAll("[data-table]")) {
    btn.addEventListener("click", () => {
      state.table = btn.dataset.table;
      state.page = 1;
      state.selected = {};
      renderStudio(view);
    });
  }
  for (const btn of view.querySelectorAll("[data-act]")) {
    btn.addEventListener("click", () => shellAction(view, btn.dataset.act));
  }
  const search = view.querySelector("#table-search");
  if (search) {
    search.addEventListener("input", () => {
      const q = search.value.trim().toLowerCase();
      for (const btn of view.querySelectorAll("[data-table]")) {
        btn.style.display = btn.dataset.table.toLowerCase()
          .indexOf(q) >= 0 ? "" : "none";
      }
    });
  }
}

function shellAction(view, act) {
  if (act === "tables") {
    if (state.table === "constructor") {
      state.table = "articles";
      renderStudio(view);
    }
    return;
  }
  if (act === "logout") {
    adminOut();
    renderLogin(view);
    return;
  }
  if (act === "theme") {
    toggleTheme(view);
    return;
  }
  if (act === "accent") {
    const color = btn.dataset.color;
    void setCell("site_settings", "accent", "value", color).then((ok) => {
      toast(ok ? "Акцент сохранён" : "Ошибка сохранения");
      renderMain(view);
    });
    return;
  }
}

// ——— рабочая область: таблица или конструктор ———
function renderOverview() {
  const st = dbStatus();
  const c = overviewCounts();
  const cards = [
    ["Управление статьями", "articles", "▤"], ["Конструктор страниц",
      "constructor", "▦"], ["Клубы и расписание", "gyms", "▣"],
    ["Команда", "team", "☰"], ["Настройки и тема", "site_settings", "⚙"]
  ];
  return '<div class="overview">' +
    '<div class="ov-head"><h2>Обзор проекта</h2>' +
    '<span class="chip ok">' + esc(st.label) + "</span></div>" +
    '<div class="ov-stats">' +
    '<div class="ov-stat"><b>' + c.articles + "</b><span>статей</span></div>" +
    '<div class="ov-stat"><b>' + c.gyms + "</b><span>залов</span></div>" +
    '<div class="ov-stat"><b>' + c.blocks + "</b><span>блоков</span></div>" +
    "</div>" +
    '<div class="ov-cards">' + cards.map((k) =>
      '<button type="button" class="ov-card" data-table="' + k[1] + '">' +
      "<span>" + k[2] + "</span><b>" + k[0] + "</b></button>").join("") +
    "</div></div>";
}

function renderMain(view) {
  const body = view.querySelector("#main-body");
  if (state.table === "overview") {
    body.innerHTML = renderOverview();
    return;
  }
  if (state.table === "constructor") {
    body.innerHTML = renderConstructor();
    bindConstructor(view);
    return;
  }
  const def = TABLES.find((t) => t.name === state.table) || TABLES[0];
  body.innerHTML = renderTableView(def);
  bindTableView(view, def);
}

const ACCENTS = ["#2563eb", "#0284c7", "#0d9488", "#16a34a",
  "#4f46e5", "#7c3aed", "#b45309", "#475569"];

function renderAccentPalette() {
  const cur = getSettings().accent || "";
  return '<div class="palette"><span class="lbl">Акцент сайта</span>' +
    ACCENTS.map((c) => '<button type="button" data-act="accent" ' +
      'data-color="' + c + '" class="sw' + (c === cur ? " active" : "") +
      '" style="background:' + c + '" title="' + c + '"></button>').join("") +
    "</div>";
}

function renderTableView(def) {
  return renderToolbar() +
    (def.name === "site_settings" ? renderAccentPalette() : "") +
    '<div class="grid-wrap"><table class="grid">' +
    renderGridHead(def) + renderGridBody(def) + "</table></div>" +
    renderPager();
}

function renderToolbar() {
  const sel = Object.keys(state.selected).length;
  return '<div class="studio-bar">' +
    '<input type="text" id="grid-filter" ' +
    'placeholder="Фильтр по колонкам..." value="' + esc(state.filter) + '">' +
    '<span class="chip">Sort: ' + esc(state.sortKey) +
    (state.sortDir > 0 ? " ↑" : " ↓") + "</span>" +
    '<span class="chip">роль: админ</span>' +
    '<div class="spacer"></div>' +
    '<button class="btn ghost" type="button" id="refresh-btn" ' +
    'title="Обновить">⟳</button>' +
    '<button class="btn ghost" type="button" id="bulk-del"' +
    (sel ? "" : " disabled") + ">Удалить выбранное (" + sel + ")</button>" +
    '<button class="btn solid" type="button" id="insert-btn">+ Insert</button>' +
    "</div>";
}

function gridRows() {
  let rows = tableRows(state.table).slice();
  const q = state.filter.trim().toLowerCase();
  if (q) {
    rows = rows.filter((r) => Object.keys(r).some((k) =>
      String(r[k] === undefined ? "" : r[k]).toLowerCase().indexOf(q) >= 0));
  }
  const key = state.sortKey;
  rows.sort((a, b) => {
    const va = String(a[key] === undefined ? "" : a[key]);
    const vb = String(b[key] === undefined ? "" : b[key]);
    if (va === vb) return 0;
    return (va > vb ? 1 : -1) * state.sortDir;
  });
  return rows;
}

function pageSlice(rows) {
  const start = (state.page - 1) * state.perPage;
  return rows.slice(start, start + state.perPage);
}

function isEditable(name, col) {
  if (col === "id") return false;
  if (name === "admins" || name === "pages") return false;
  if (name === "menu_items" && col === "kind") return false;
  if (name === "page_blocks" && col === "page") return false;
  return true;
}

function renderGridHead(def) {
  const cells = tableCols(def.name).map((c) => {
    const mark = state.sortKey === c ? (state.sortDir > 0 ? " ↑" : " ↓") : "";
    return '<th data-col="' + c + '">' + c + mark + "</th>";
  }).join("");
  return "<thead><tr><th><input type=\"checkbox\" id=\"check-all\"></th>" +
    cells + "</tr></thead>";
}

const LONG_COLS = { body: 1, lead: 1, text: 1, description: 1 };

function isLongText(col, value) {
  return Boolean(LONG_COLS[col]) &&
    String(value === undefined ? "" : value).length > 50;
}

function closeTextModal() {
  const box = document.getElementById("text-modal");
  if (box && box.parentNode) box.parentNode.removeChild(box);
}

function openTextModal(view, id, col, value) {
  closeTextModal();
  const box = document.createElement("div");
  box.id = "text-modal";
  box.className = "text-modal";
  box.innerHTML = '<div class="text-modal-box">' +
    '<div class="text-modal-head">' + esc(col) + "</div>" +
    '<textarea id="text-modal-area"></textarea>' +
    '<div class="text-modal-foot">' +
    '<button type="button" class="btn ghost" id="text-modal-cancel">' +
    "Отмена</button>" +
    '<button type="button" class="btn solid" id="text-modal-save">' +
    "Сохранить</button></div></div>";
  document.body.appendChild(box);
  const area = box.querySelector("#text-modal-area");
  area.value = value;
  box.querySelector("#text-modal-cancel")
    .addEventListener("click", closeTextModal);
  box.querySelector("#text-modal-save").addEventListener("click", async () => {
    const ok = await setCell(state.table, id, col, area.value);
    toast(ok ? "Сохранено" : "Только чтение");
    closeTextModal();
    renderMain(view);
  });
}

function renderGridBody(def) {
  const rows = pageSlice(gridRows());
  if (!rows.length) {
    return '<tbody><tr><td><div class="drop-note">Нет строк — ' +
      "добавьте кнопкой + Insert</div></td></tr></tbody>";
  }
  const cols = tableCols(def.name);
  const body = rows.map((r) => {
    const cells = cols.map((c) => {
      const val = r[c] === undefined ? "" : r[c];
      if (!isEditable(def.name, c)) return "<td>" + esc(val) + "</td>";
      if (isLongText(c, val)) {
        return '<td><button type="button" class="cell-long" data-id="' +
          esc(r.id) + '" data-col="' + c + '">' +
          esc(String(val).slice(0, 50)) + "…</button></td>";
      }
      return '<td><input class="cell" data-id="' + esc(r.id) +
        '" data-col="' + c + '" value="' + esc(val) + '"></td>';
    }).join("");
    const on = state.selected[r.id] ? " checked" : "";
    return '<tr><td><input type="checkbox" class="row-check" data-id="' +
      esc(r.id) + '"' + on + "></td>" + cells + "</tr>";
  }).join("");
  return "<tbody>" + body + "</tbody>";
}

function renderPager() {
  const total = gridRows().length;
  const pages = Math.max(1, Math.ceil(total / state.perPage));
  const from = total ? (state.page - 1) * state.perPage + 1 : 0;
  const to = Math.min(total, state.page * state.perPage);
  const opts = [10, 25, 50, 100].map((n) =>
    '<option value="' + n + '"' + (n === state.perPage ? " selected" : "") +
    ">" + n + " rows</option>").join("");
  return '<div class="pager">' +
    '<button class="icon-btn" type="button" id="pg-prev">‹</button>' +
    "<span>page " + state.page + " of " + pages + "</span>" +
    '<button class="icon-btn" type="button" id="pg-next">›</button>' +
    "<span>Строки " + from + "–" + to + " из " + total + "</span>" +
    '<select id="pg-size">' + opts + "</select></div>";
}

// ——— привязка сетки: фильтр, сортировка, ячейки, вставка, удаление ———
function bindTableView(view, def) {
  bindGridToolbar(view);
  bindLongCells(view);
  bindGridCells(view, def);
  bindPager(view);
}

function bindGridToolbar(view) {
  const filter = view.querySelector("#grid-filter");
  filter.addEventListener("input", () => {
    state.filter = filter.value;
    state.page = 1;
    renderMain(view);
    const again = view.querySelector("#grid-filter");
    if (again) {
      again.focus();
      const v = again.value;
      again.value = "";
      again.value = v;
    }
  });
  view.querySelector("#refresh-btn").addEventListener("click", () => {
    renderMain(view);
    toast("Данные обновлены");
  });
  view.querySelector("#insert-btn").addEventListener("click", () => {
    const row = insertTableRow(state.table, state.cpage);
    if (!row) {
      toast("В этой таблице нельзя добавлять строки");
      return;
    }
    toast("Строка добавлена: " + (row.id || ""));
    renderMain(view);
  });
  view.querySelector("#bulk-del").addEventListener("click", () => {
    const n = deleteTableRows(state.table, Object.keys(state.selected));
    state.selected = {};
    toast(n ? "Удалено строк: " + n : "Нечего удалять");
    renderMain(view);
  });
}

function bindLongCells(view) {
  for (const btn of view.querySelectorAll(".cell-long")) {
    btn.addEventListener("click", () => {
      const rec = tableRows(state.table)
        .find((r) => String(r.id) === String(btn.dataset.id));
      openTextModal(view, btn.dataset.id, btn.dataset.col,
        rec ? rec[btn.dataset.col] : "");
    });
  }
}

function bindGridCells(view, def) {
  for (const input of view.querySelectorAll("input.cell")) {
    input.addEventListener("change", async () => {
      const ok = await setCell(state.table, input.dataset.id,
        input.dataset.col, input.value);
      toast(ok ? "Сохранено" : "Только чтение");
      renderMain(view);
    });
  }
  for (const box of view.querySelectorAll(".row-check")) {
    box.addEventListener("change", () => {
      if (box.checked) state.selected[box.dataset.id] = true;
      else delete state.selected[box.dataset.id];
      renderMain(view);
    });
  }
  const all = view.querySelector("#check-all");
  if (all) {
    all.addEventListener("change", () => {
      for (const r of pageSlice(gridRows())) {
        if (all.checked) state.selected[r.id] = true;
        else delete state.selected[r.id];
      }
      renderMain(view);
    });
  }
  for (const th of view.querySelectorAll("th[data-col]")) {
    th.addEventListener("click", () => {
      const col = th.dataset.col;
      if (state.sortKey === col) state.sortDir = -state.sortDir;
      else {
        state.sortKey = col;
        state.sortDir = 1;
      }
      renderMain(view);
    });
  }
}

function bindPager(view) {
  const pages = Math.max(1, Math.ceil(gridRows().length / state.perPage));
  view.querySelector("#pg-prev").addEventListener("click", () => {
    if (state.page > 1) {
      state.page--;
      renderMain(view);
    }
  });
  view.querySelector("#pg-next").addEventListener("click", () => {
    if (state.page < pages) {
      state.page++;
      renderMain(view);
    }
  });
  view.querySelector("#pg-size").addEventListener("change", (e) => {
    state.perPage = Number(e.target.value) || 100;
    state.page = 1;
    renderMain(view);
  });
}

// Видимое подтверждение записи блоков в page_blocks.
function markSaved(view) {
  const note = view.querySelector("#pb-note");
  if (note) {
    note.textContent = "✓ сохранено в page_blocks";
    note.classList.add("ok");
  }
  toast("Сохранено в page_blocks");
}

// ——— вкладка «Конструктор блоков»: палитра, холст, свойства ———
function renderConstructor() {
  const pageBtns = PAGES.map((p) =>
    '<button class="' + (p.id === state.cpage ? "active" : "") +
    '" type="button" data-page="' + p.id + '">' + p.title + "</button>"
  ).join("");
  return '<div class="studio-bar"><span class="chip">Конструктор: ' +
    esc(state.cpage) + "</span>" +
    '<span class="chip" id="pb-note">page_blocks</span>' +
    '<div class="spacer"></div><span class="topbar-hint">' +
    "Перетащите блок или меняйте порядок стрелками ▼▲</span></div>" +
    '<div class="admin-tabs" id="page-tabs">' + pageBtns + "</div>" +
    '<div class="admin-grid">' +
    '<div class="panel" id="palette"><h5>Блоки (перетащить)</h5>' +
    renderPalette() + "</div>" +
    '<div class="panel"><h5>Страница</h5><div class="canvas" id="canvas">' +
    renderCanvas() + "</div></div>" +
    '<div class="panel" id="props"><h5>Свойства блока</h5>' +
    renderProps() + "</div></div>";
}

function renderPalette() {
  return blockCatalog().map((b) =>
    '<div class="palette-item" draggable="true" data-type="' + b.type +
    '"><span class="grip">⋮⋮</span>' + b.label + "</div>"
  ).join("");
}

function renderCanvas() {
  const blocks = pageBlocks(state.cpage);
  if (!blocks.length) {
    return '<div class="drop-note">Перетащите блок из палитры сюда</div>';
  }
  return blocks.map((b, i) => {
    const label = (b.props && (b.props.title || b.props.name)) || b.type;
    return '<div class="canvas-block' +
      (state.block === b.id ? " selected" : "") +
      '" draggable="true" data-id="' + b.id + '" data-index="' + i + '">' +
      '<span class="grip">⋮⋮</span><span class="blk-title" data-row="' +
      b.id + '">' + esc(label) + "</span>" +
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
  const block = pageBlocks(state.cpage).find((b) => b.id === state.block);
  if (!block) {
    return '<div class="drop-note">Выберите блок на холсте, чтобы ' +
      "править его свойства</div>";
  }
  const fields = blockFields(block.type).map((f) => {
    const val = (block.props && block.props[f.key]) || "";
    return '<div class="field"><label>' + f.label + "</label>" +
      '<input data-prop-key="' + f.key + '" value="' + esc(val) + '"></div>';
  }).join("");
  return '<p class="topbar-hint">Блок ' + block.id + " (" + block.type +
    ")</p>" + fields;
}

function bindConstructor(view) {
  for (const btn of view.querySelectorAll("[data-page]")) {
    btn.addEventListener("click", () => {
      state.cpage = btn.dataset.page;
      state.block = null;
      renderMain(view);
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
      if (!e.dataTransfer) return;
      e.dataTransfer.effectAllowed = "copyMove";
      e.dataTransfer.setData("text/plain",
        JSON.stringify({ kind: "new", type: item.dataset.type }));
    });
  }
  for (const row of view.querySelectorAll(".canvas-block")) {
    row.addEventListener("dragstart", (e) => {
      if (!e.dataTransfer) return;
      row.classList.add("dragging");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain",
        JSON.stringify({ kind: "move", index: Number(row.dataset.index) }));
    });
    row.addEventListener("dragend", () => row.classList.remove("dragging"));
  }
  canvas.addEventListener("dragover", (e) => {
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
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
      data = JSON.parse(
        e.dataTransfer ? e.dataTransfer.getData("text/plain") : "{}");
    } catch (err) {
      data = {};
    }
    const at = dropIndex(canvas, e.clientY);
    if (data.kind === "new") addPageBlock(state.cpage, data.type, at);
    else if (data.kind === "move") movePageBlock(state.cpage, data.index, at);
    state.block = null;
    renderMain(view);
    markSaved(view);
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
      movePageBlock(state.cpage, i, to);
      renderMain(view);
      markSaved(view);
    });
  }
  for (const btn of view.querySelectorAll("[data-del]")) {
    btn.addEventListener("click", () => {
      dropPageBlock(state.cpage, btn.dataset.del);
      state.block = null;
      renderMain(view);
      markSaved(view);
    });
  }
  for (const row of view.querySelectorAll(".canvas-block")) {
    row.addEventListener("click", (e) => {
      if (e.target.closest("[data-move],[data-del]")) return;
      state.block = row.dataset.id;
      renderMain(view);
    });
  }
}

function bindProps(view) {
  for (const input of view.querySelectorAll("[data-prop-key]")) {
    input.addEventListener("change", () => {
      const key = input.dataset.propKey;
      saveBlockProps(state.cpage, state.block, { [key]: input.value });
      renderMain(view);
      markSaved(view);
    });
  }
}

// ——— On-Air живёт в плавающей плашке на публичных страницах
// ——— (src/web/inline_edit.js: #onair-bar для залогиненного админа) ———

// Именованный и default-экспорт для app.js (проверка загрузки модуля).
export default mountAdmin;
