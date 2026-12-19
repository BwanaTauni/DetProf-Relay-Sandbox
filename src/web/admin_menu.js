// Панель «Меню»: порядок пунктов, видимость, добавление и удаление.

import { fetchMenu, updateRow, insertRow, removeRow } from "./db.js";
import { status, input, checkbox, label, action, block } from "./admin_form.js";

function fields(item) {
  return {
    title: input("title", item.title),
    href: input("href", item.href),
    order: input("sort_order", item.sort_order, "number"),
    visible: checkbox(item.is_visible !== false),
  };
}

async function saveItem(item, form, note, refresh) {
  try {
    await updateRow("menu_items", item.id, {
      title: form.title.value.trim(),
      href: form.href.value.trim(),
      sort_order: Number(form.order.value) || 0,
      is_visible: form.visible.checked,
    });
    note.textContent = "Пункт сохранён.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function dropItem(item, note, refresh) {
  try {
    await removeRow("menu_items", item.id);
    note.textContent = "Пункт удалён.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function itemRow(item, note, refresh) {
  const form = fields(item);
  return block([
    label("Название", form.title),
    label("Ссылка", form.href),
    label("Порядок", form.order),
    label("Виден на сайте", form.visible),
    action("Сохранить", () => saveItem(item, form, note, refresh)),
    action("Удалить", () => dropItem(item, note, refresh), "btn btn--ghost"),
  ]);
}

async function addItem(form, note, refresh) {
  const orderField = form.elements.namedItem("sort_order");
  const order = orderField ? Number(orderField.value) || 100 : 100;
  try {
    await insertRow("menu_items", {
      title: form.title.value.trim() || "Новый пункт",
      href: form.href.value.trim() || "#",
      sort_order: order,
      is_visible: true,
    });
    note.textContent = "Пункт добавлен.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  form.append(label("Название", input("title", "")));
  form.append(label("Ссылка", input("href", "#gyms")));
  const order = input("sort_order", 100, "number");
  form.append(label("Порядок", order));
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn";
  add.textContent = "Добавить пункт";
  form.append(add);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addItem(form, note, refresh);
  });
  return form;
}

export async function renderMenuAdmin(state, body) {
  body.textContent = "";
  const note = status("", false);
  const refresh = () => renderMenuAdmin(state, body);
  let items = [];
  try {
    items = await fetchMenu();
  } catch (error) {
    body.append(status(`Меню не загрузилось: ${error.message}`, true));
    return;
  }
  body.append(status("Эти пункты видит посетитель в шапке сайта.", false));
  items.forEach((item) => body.append(itemRow(item, note, refresh)));
  body.append(addForm(note, refresh));
  body.append(note);
  state.menu = items;
}
