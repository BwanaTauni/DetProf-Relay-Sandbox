// Панель «Статьи»: раздел, заголовок и текст статьи в HTML.

import { fetchArticles, updateRow, insertRow, removeRow } from "./db.js";
import { status, input, label, action, block } from "./admin_form.js";

function area(name, value) {
  const node = document.createElement("textarea");
  node.className = "search__input";
  node.name = name;
  node.rows = 6;
  node.value = value || "";
  return node;
}

function fields(row) {
  return {
    category: input("category", row.category),
    title: input("title", row.title),
    content: area("content_html", row.content_html),
  };
}

async function saveRow(row, form, note, refresh) {
  try {
    await updateRow("articles", row.id, {
      category: form.category.value.trim(),
      title: form.title.value.trim(),
      content_html: form.content.value,
    });
    note.textContent = "Статья сохранена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function dropRow(row, note, refresh) {
  try {
    await removeRow("articles", row.id);
    note.textContent = "Статья удалена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function rowBlock(row, note, refresh) {
  const form = fields(row);
  return block([
    label("Раздел", form.category),
    label("Заголовок", form.title),
    label("Текст статьи (HTML)", form.content),
    action("Сохранить", () => saveRow(row, form, note, refresh)),
    action("Удалить", () => dropRow(row, note, refresh), "btn btn--ghost"),
  ]);
}

async function addRow(form, note, refresh) {
  try {
    await insertRow("articles", {
      category: form.category.value.trim() || "Без раздела",
      title: form.title.value.trim() || "Новая статья",
      content_html: form.content.value || "<p></p>",
    });
    note.textContent = "Статья добавлена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  form.append(label("Раздел", input("category", "")));
  form.append(label("Заголовок", input("title", "")));
  form.append(label("Текст статьи (HTML)", area("content_html", "")));
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn";
  add.textContent = "Добавить статью";
  form.append(add);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addRow(form, note, refresh);
  });
  return form;
}

export async function renderArticlesAdmin(state, body) {
  body.textContent = "";
  const note = status("", false);
  const refresh = () => renderArticlesAdmin(state, body);
  let rows = [];
  try {
    rows = await fetchArticles();
  } catch (error) {
    body.append(status(`Статьи не загрузились: ${error.message}`, true));
    return;
  }
  state.articles = rows;
  body.append(status(`Всего статей: ${rows.length}.`, false));
  body.append(addForm(note, refresh));
  rows.forEach((row) => body.append(rowBlock(row, note, refresh)));
  body.append(note);
}
