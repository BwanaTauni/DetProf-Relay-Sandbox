// Панели «Расписание» и «Залы»: таблица, форма правки и фото в бакете media.

import { insertRow, updateRow, removeRow, uploadMedia, publicUrl } from "./db.js";
import { TABLES } from "./views/home.js";

const state = { table: "", rows: [], editing: null, note: null, host: null };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function say(text, isError) {
  if (!state.note) { return; }
  state.note.textContent = text;
  state.note.className = isError ? "admin__error" : "admin__hint";
}

function button(caption, onClick, modifier) {
  const node = el("button", modifier || "btn btn-sm btn-primary", caption);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function fieldNode(name, caption, kind, value) {
  const wrap = el("label", "admin__field");
  wrap.append(el("span", "", caption));
  let node = null;
  if (kind === "area") {
    node = el("textarea", "search__input");
    node.rows = 3;
    node.value = value || "";
  } else if (kind === "photo") {
    node = el("input", "search__input");
    node.type = "file";
    node.accept = "image/*";
  } else {
    node = el("input", "search__input");
    node.type = kind === "number" ? "number" : "text";
    node.value = value === undefined || value === null ? "" : String(value);
  }
  node.name = name;
  wrap.append(node);
  return wrap;
}

function photoCell(item, name) {
  const cell = el("td");
  if (!item[name]) { cell.textContent = "—"; return cell; }
  const img = el("img", "admin__logo");
  img.src = publicUrl(item[name]);
  img.alt = "Фото";
  cell.append(img);
  return cell;
}

function findEditing() {
  const hit = state.rows.find((item) => String(item.id) === String(state.editing));
  return hit || {};
}

function listRow(item) {
  const row = el("tr");
  TABLES[state.table].columns.forEach(([name, , kind]) => {
    if (kind === "photo") { row.append(photoCell(item, name)); return; }
    const cell = el("td");
    const value = item[name];
    cell.textContent = value === undefined || value === null ? "" : String(value);
    row.append(cell);
  });
  const actions = el("td", "admin__row");
  actions.append(
    button("Изменить", () => { state.editing = item.id; render(state.table, state.host); },
      "btn btn-ghost btn-sm"),
    button("Удалить", () => drop(item).catch((problem) => say(problem.message, true)),
      "btn btn-ghost btn-sm"),
  );
  row.append(actions);
  return row;
}

function list() {
  const columns = TABLES[state.table].columns;
  const wrap = el("div", "table-wrap");
  const grid = el("table", "table table-sm");
  const head = el("thead");
  const hrow = el("tr");
  columns.forEach(([, caption]) => { hrow.append(el("th", "", caption)); });
  hrow.append(el("th", "", ""));
  head.append(hrow);
  const body = el("tbody");
  if (!state.rows.length) {
    const row = el("tr");
    const cell = el("td", "muted", "Пока пусто. Нажмите «Добавить».");
    cell.colSpan = columns.length + 1;
    row.append(cell);
    body.append(row);
  }
  state.rows.forEach((item) => body.append(listRow(item)));
  grid.append(head, body);
  wrap.append(grid);
  return wrap;
}

function toolbar() {
  const bar = el("div", "admin__row");
  bar.append(
    button("Добавить", () => { state.editing = ""; render(state.table, state.host); }),
    el("span", "admin__hint", `Всего записей: ${state.rows.length}`),
  );
  return bar;
}

function values(form) {
  const data = {};
  TABLES[state.table].columns.forEach(([name, , kind]) => {
    const node = form.elements[name];
    if (!node || kind === "photo") { return; }
    data[name] = kind === "number" ? Number(node.value) || 0 : node.value;
  });
  return data;
}

async function photoValue(form, row) {
  const node = form.elements.photo_url;
  if (!node || !node.files || !node.files.length) { return row.photo_url || ""; }
  const path = await uploadMedia(node.files[0], state.table);
  return publicUrl(path);
}

async function save(row, form) {
  const data = values(form);
  const hasPhoto = TABLES[state.table].columns.some((column) => column[2] === "photo");
  if (hasPhoto) { data.photo_url = await photoValue(form, row); }
  if (row && row.id) { await updateRow(state.table, row.id, data); }
  else { await insertRow(state.table, data); }
  state.editing = null;
  await render(state.table, state.host);
  say("Запись сохранена.");
}

async function drop(item) {
  if (!window.confirm("Удалить запись?")) { return; }
  await removeRow(state.table, item.id);
  state.editing = null;
  await render(state.table, state.host);
  say("Запись удалена.");
}

function editor(row) {
  const form = el("form", "admin__form");
  TABLES[state.table].columns.forEach(([name, caption, kind]) => {
    form.append(fieldNode(name, caption, kind, row[name]));
  });
  if (row.photo_url) {
    const preview = el("img", "admin__logo");
    preview.src = publicUrl(row.photo_url);
    preview.alt = "Текущее фото";
    form.append(preview);
  }
  const actions = el("div", "admin__row");
  actions.append(
    button("Сохранить", () => save(row, form).catch((problem) => say(problem.message, true))),
    button("Отмена", () => { state.editing = null; render(state.table, state.host); },
      "btn btn-ghost btn-sm"),
  );
  form.append(actions);
  form.addEventListener("submit", (event) => event.preventDefault());
  return form;
}

export async function render(table, host) {
  state.table = table;
  state.host = host;
  host.textContent = "";
  state.note = el("p", "admin__hint", "");
  try {
    state.rows = await TABLES[table].load();
  } catch (error) {
    host.append(el("p", "admin__error", `Данные не загрузились: ${error.message}`));
    return;
  }
  host.append(toolbar());
  if (state.editing !== null) { host.append(editor(findEditing())); }
  host.append(list(), state.note);
}
