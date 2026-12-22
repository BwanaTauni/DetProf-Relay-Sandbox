// Полноценное редактирование контента Magma: команда, клубы, статьи, рубрики.
// Модуль сам подключается к панели администратора при её появлении.
import { getDB, saveDB, loadRows, updateRow } from "./db.js";

export const CONTENT_KINDS = {
  articles: {
    label: "Статьи",
    prefix: "a",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "date", label: "Дата (ГГГГ-ММ-ДД)" },
      { key: "tag", label: "Рубрика", kind: "rubric" },
      { key: "lead", label: "Лид" },
      { key: "body", label: "Текст", kind: "textarea" }
    ]
  },
  clubs: {
    label: "Клубы",
    prefix: "c",
    fields: [
      { key: "name", label: "Название" },
      { key: "schedule", label: "Расписание" },
      { key: "members", label: "Участников", kind: "number" },
      { key: "note", label: "Заметка" }
    ]
  },
  team: {
    label: "Команда",
    prefix: "t",
    fields: [
      { key: "name", label: "Имя" },
      { key: "role", label: "Роль" },
      { key: "initials", label: "Инициалы" }
    ]
  }
};

// ————— операции со строками контента —————

export function listContent(table) {
  return loadRows(table);
}

export function saveContentField(table, id, patch) {
  return updateRow(table, id, patch);
}

function nextId(rows, prefix) {
  let max = 0;
  const re = new RegExp("^" + prefix + "(\\d+)$");
  for (const row of rows) {
    const m = re.exec(row.id || "");
    if (m) max = Math.max(max, Number(m[1]));
  }
  return prefix + (max + 1);
}

export function addContentRow(table) {
  const conf = CONTENT_KINDS[table];
  if (!conf) return null;
  const db = getDB();
  db[table] = db[table] || [];
  const row = { id: nextId(db[table], conf.prefix) };
  for (const f of conf.fields) row[f.key] = "";
  if (table === "clubs") row.members = 0;
  if (table === "articles") row.tag = listRubrics()[0] || "";
  db[table].push(row);
  saveDB(db);
  return row;
}

export function dropContentRow(table, id) {
  const db = getDB();
  db[table] = (db[table] || []).filter((r) => r.id !== id);
  saveDB(db);
  return (db[table] || []).length;
}

// ————— рубрики (список правой колонки и рубрики статей) —————

export function listRubrics() {
  const db = getDB();
  return ((db.rail && db.rail.sections) || []).slice();
}

export function addRubric(name) {
  const db = getDB();
  db.rail = db.rail || { sections: [], tags: [] };
  const clean = String(name || "").trim();
  if (!clean) return null;
  db.rail.sections.push(clean);
  saveDB(db);
  return clean;
}

export function renameRubric(index, name) {
  const db = getDB();
  const list = (db.rail && db.rail.sections) || [];
  const clean = String(name || "").trim();
  if (!list[index] || !clean) return null;
  list[index] = clean;
  saveDB(db);
  return clean;
}

export function dropRubric(index) {
  const db = getDB();
  const list = (db.rail && db.rail.sections) || [];
  if (!list[index]) return null;
  const gone = list.splice(index, 1)[0];
  saveDB(db);
  return gone;
}

// ————— разметка вкладок контента —————

function esc(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fieldInput(table, row, f) {
  const val = row[f.key] === undefined ? "" : row[f.key];
  const head = '<div class="field"><label>' + esc(f.label) + "</label>";
  if (f.kind === "rubric") {
    const opts = listRubrics();
    if (val && opts.indexOf(val) < 0) opts.push(val);
    const items = opts.map((o) =>
      '<option' + (o === val ? " selected" : "") + ">" + esc(o) + "</option>"
    ).join("");
    return head + '<select data-row="' + row.id + '" data-key="' + f.key +
      '">' + items + "</select></div>";
  }
  return head + '<input data-row="' + row.id + '" data-key="' + f.key +
    '" value="' + esc(val) + '"></div>';
}

function rowCard(table, row) {
  const conf = CONTENT_KINDS[table];
  const fields = conf.fields.map((f) => fieldInput(table, row, f)).join("");
  const title = row[conf.fields[0].key] || row.id;
  return '<div class="canvas-block" style="display:block" data-card="' +
    row.id + '"><div style="display:flex;align-items:center;gap:10px">' +
    "<b>" + esc(title) + "</b>" +
    '<button class="icon-btn" type="button" data-drop-row="' + row.id +
    '" style="margin-left:auto">Удалить</button></div>' + fields + "</div>";
}

function rubricCard() {
  const rows = listRubrics().map((r, i) =>
    '<li><span class="num">' + String(i + 1).padStart(2, "0") + "</span>" +
    '<input data-rubric="' + i + '" value="' + esc(r) + '" ' +
    'style="flex:1;min-width:0">' +
    '<button class="icon-btn" type="button" data-drop-rubric="' + i +
    '">✕</button></li>'
  ).join("");
  return '<div class="card" id="rubric-card"><h4>Рубрики</h4>' +
    '<ul class="list">' + (rows || "<li>Пока пусто</li>") + "</ul>" +
    '<div class="field" style="margin-top:10px">' +
    '<input id="rubric-new" placeholder="Новая рубрика"></div>' +
    '<button class="btn" type="button" id="rubric-add">Добавить' +
    "</button></div>";
}

export function renderContentTab(container, table) {
  const conf = CONTENT_KINDS[table];
  if (!conf) return;
  const rows = listContent(table).map((row) => rowCard(table, row)).join("");
  const rubrics = table === "articles" ? rubricCard() : "";
  container.innerHTML = '<div id="content-editor" data-table="' + table +
    '"><div class="panel" style="margin:18px 22px"><h5>Управление: ' +
    conf.label + "</h5>" + rubrics +
    '<button class="btn" type="button" id="content-add" ' +
    'style="margin:12px 0">+ добавить</button>' +
    '<div class="canvas">' + (rows || '<div class="drop-note">Пока пусто' +
    "</div>") + "</div></div></div>";
  bindContentTab(container, table);
}

export function bindContentTab(container, table) {
  for (const input of container.querySelectorAll("[data-row][data-key]")) {
    input.addEventListener("change", () => {
      saveContentField(table, input.dataset.row, {
        [input.dataset.key]: input.value
      });
    });
  }
  for (const btn of container.querySelectorAll("[data-drop-row]")) {
    btn.addEventListener("click", () => {
      dropContentRow(table, btn.dataset.dropRow);
      renderContentTab(container, table);
    });
  }
  const add = container.querySelector("#content-add");
  if (add) add.addEventListener("click", () => {
    addContentRow(table);
    renderContentTab(container, table);
  });
  bindRubrics(container, table);
}

function bindRubrics(container, table) {
  for (const input of container.querySelectorAll("[data-rubric]")) {
    input.addEventListener("change", () => {
      renameRubric(Number(input.dataset.rubric), input.value);
      renderContentTab(container, table);
    });
  }
  for (const btn of container.querySelectorAll("[data-drop-rubric]")) {
    btn.addEventListener("click", () => {
      dropRubric(Number(btn.dataset.dropRubric));
      renderContentTab(container, table);
    });
  }
  const add = container.querySelector("#rubric-add");
  if (add) add.addEventListener("click", () => {
    const field = container.querySelector("#rubric-new");
    addRubric(field.value);
    renderContentTab(container, table);
  });
}

// ————— совместимость с прежними именами вкладок —————

export function renderClubTab(container) {
  renderContentTab(container, "clubs");
}

export function renderTeamArticlesTab(container) {
  renderContentTab(container, "team");
}

// ————— самоподключение к панели администратора —————

let installed = false;

export function installContentEditors() {
  if (installed) return;
  installed = true;
  const observer = new MutationObserver(() => {
    const body = document.getElementById("admin-body");
    if (!body) return;
    const tab = document.querySelector("#admin-tabs [data-tab].active");
    const name = tab ? tab.dataset.tab : "";
    const editable = ["articles", "clubs", "team"];
    if (editable.indexOf(name) < 0) return;
    if (body.querySelector("#content-editor")) return;
    renderContentTab(body, name);
  });
  observer.observe(document.body, { childList: true, subtree: true });
}
