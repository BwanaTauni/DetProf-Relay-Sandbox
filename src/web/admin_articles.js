// Панель «Статьи»: список, форма и редактор Quill (тема snow) с сохранением.

import { fetchArticles, insertRow, updateRow, removeRow } from "./db.js";

const state = { rows: [], editing: null, note: null, host: null };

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

function input(name, value, type) {
  const node = el("input", "search__input");
  node.name = name;
  node.type = type || "text";
  node.value = value === undefined || value === null ? "" : String(value);
  return node;
}

function field(caption, node) {
  const wrap = el("label", "admin__field");
  wrap.append(el("span", "", caption), node);
  return wrap;
}

function findEditing() {
  const hit = state.rows.find((item) => String(item.id) === String(state.editing));
  return hit || {};
}

function toolbar() {
  const bar = el("div", "admin__row");
  bar.append(
    button("Новая статья", () => { state.editing = ""; render(state.host); }),
    el("span", "admin__hint", `Всего статей: ${state.rows.length}`),
  );
  return bar;
}

function listRow(item) {
  const row = el("tr");
  row.append(el("td", "", item.title || "Без названия"));
  row.append(el("td", "", item.category || "Без раздела"));
  row.append(el("td", "", String(item.sort_order || 0)));
  const actions = el("td", "admin__row");
  actions.append(
    button("Изменить", () => { state.editing = item.id; render(state.host); },
      "btn btn-ghost btn-sm"),
    button("Удалить", () => drop(item).catch((problem) => say(problem.message, true)),
      "btn btn-ghost btn-sm"),
  );
  row.append(actions);
  return row;
}

function list() {
  const wrap = el("div", "table-wrap");
  const grid = el("table", "table table-sm");
  const head = el("thead");
  const hrow = el("tr");
  ["Заголовок", "Раздел", "Порядок", ""].forEach((caption) => {
    hrow.append(el("th", "", caption));
  });
  head.append(hrow);
  const body = el("tbody");
  if (!state.rows.length) {
    const row = el("tr");
    const cell = el("td", "muted", "Пока нет статей. Нажмите «Новая статья».");
    cell.colSpan = 4;
    row.append(cell);
    body.append(row);
  }
  state.rows.forEach((item) => body.append(listRow(item)));
  grid.append(head, body);
  wrap.append(grid);
  return wrap;
}

function mountQuill(host, html) {
  const factory = globalThis.Quill;
  if (!factory) {
    const area = el("textarea", "search__input");
    area.rows = 12;
    area.value = html || "";
    host.append(area);
    return { read: () => area.value };
  }
  const mount = el("div");
  host.append(mount);
  const quill = new factory(mount, {
    theme: "snow",
    placeholder: "Текст статьи",
    modules: {
      toolbar: [["bold", "italic", "underline"], [{ header: [2, 3, false] }],
        [{ list: "ordered" }, { list: "bullet" }], ["link", "clean"]],
    },
  });
  quill.root.innerHTML = html || "";
  return { read: () => quill.root.innerHTML };
}

function editor(row) {
  const form = el("form", "admin__form");
  const title = input("title", row.title);
  const category = input("category", row.category);
  const order = input("sort_order", row.sort_order || 0, "number");
  const bodyHost = el("div", "admin__editor");
  form.append(field("Заголовок", title), field("Раздел", category),
    field("Порядок", order));
  form.append(el("p", "admin__hint", "Текст статьи"), bodyHost);
  const quill = mountQuill(bodyHost, row.content_html);
  const actions = el("div", "admin__row");
  actions.append(
    button("Сохранить", () => save(row, title, category, order, quill).catch(
      (problem) => say(problem.message, true))),
    button("Отмена", () => { state.editing = null; render(state.host); },
      "btn btn-ghost btn-sm"),
  );
  form.append(actions);
  form.addEventListener("submit", (event) => event.preventDefault());
  return form;
}

async function save(row, title, category, order, quill) {
  const data = {
    title: title.value.trim() || "Статья",
    category: category.value.trim(),
    sort_order: Number(order.value) || 0,
    content_html: quill.read(),
  };
  if (row && row.id) { await updateRow("articles", row.id, data); }
  else { await insertRow("articles", data); }
  state.editing = null;
  await render(state.host);
  say("Статья сохранена.");
}

async function drop(item) {
  const name = item.title || "без названия";
  if (!window.confirm(`Удалить статью «${name}»?`)) { return; }
  await removeRow("articles", item.id);
  state.editing = null;
  await render(state.host);
  say("Статья удалена.");
}

export async function render(host) {
  state.host = host;
  host.textContent = "";
  state.note = el("p", "admin__hint", "");
  try {
    state.rows = await fetchArticles();
  } catch (error) {
    host.append(el("p", "admin__error", `Статьи не загрузились: ${error.message}`));
    return;
  }
  host.append(toolbar());
  if (state.editing !== null) { host.append(editor(findEditing())); }
  host.append(list(), state.note);
}
