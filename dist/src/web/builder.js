// Админка: одна кнопка «Управление» в шапке и чистое окно с вкладками.
// Плавающая панель и ручки перетаскивания убраны; данные идут через db.js.

import {
  signOut, fetchAllPageBlocks, insertRow, updateRow, removeRow,
} from "./db.js";
import { render as renderArticles } from "./admin_articles.js";
import { render as renderData } from "./admin_data.js";
import { render as renderSettings } from "./admin_settings.js";
import { renderPages } from "./admin_pages.js";
import { status, input, select, checkbox, label, action, block } from "./admin_form.js";

const TABS = [
  ["articles", "Статьи", (host) => renderArticles(host)],
  ["schedule", "Расписание", (host) => renderData("schedule", host)],
  ["gyms", "Залы", (host) => renderData("gyms", host)],
  ["pages", "Страницы клуба", (host) => renderPages({}, host)],
  ["settings", "Настройки", (host) => renderSettings(host)],
  ["blocks", "Блоки", (host) => renderAdminBlocks(host)],
];

const state = { tab: "articles", email: "" };

function byId(id) {
  return document.getElementById(id);
}

function say(text, isError) {
  const box = byId("admin-status");
  if (!box) { return; }
  box.textContent = text;
  box.className = isError ? "admin__error" : "admin__hint";
}

function currentTab() {
  return TABS.find(([key]) => key === state.tab) || TABS[0];
}

function drawTabs() {
  const host = byId("admin-tabs");
  if (!host) { return; }
  host.querySelectorAll("[data-tab]").forEach((node) => {
    const active = node.dataset.tab === state.tab;
    node.classList.toggle("tab-active", active);
    node.setAttribute("aria-selected", String(active));
  });
}

async function drawPanel() {
  const host = byId("admin-panel");
  if (!host) { return; }
  host.textContent = "";
  drawTabs();
  say(state.email ? `Администратор: ${state.email}` : "");
  try {
    await currentTab()[2](host);
  } catch (problem) {
    host.textContent = "";
    say(problem.message, true);
  }
}

function pickTab(key) {
  state.tab = key;
  drawPanel();
}

function wireTabs() {
  const host = byId("admin-tabs");
  if (!host || host.dataset.wired) { return; }
  host.dataset.wired = "1";
  host.addEventListener("click", (event) => {
    const node = event.target.closest("[data-tab]");
    if (node) { pickTab(node.dataset.tab); }
  });
}

function wireSignOut() {
  const node = byId("admin-signout");
  if (!node || node.dataset.wired) { return; }
  node.dataset.wired = "1";
  node.addEventListener("click", async () => {
    try {
      await signOut();
    } catch (problem) {
      say(problem.message, true);
    }
    disableBuilder();
  });
}

function openModal() {
  const dialog = byId("admin-modal");
  if (!dialog) { return; }
  wireTabs();
  wireSignOut();
  if (typeof dialog.showModal === "function") { dialog.showModal(); }
  drawPanel();
}

function wireButton() {
  const button = byId("admin-open");
  if (!button || button.dataset.wired) { return; }
  button.dataset.wired = "1";
  button.addEventListener("click", openModal);
}

export function enableBuilder(email) {
  state.email = email || "";
  wireButton();
  const button = byId("admin-open");
  const login = byId("login-button");
  if (button) { button.hidden = false; }
  if (login) { login.hidden = true; }
}

export function disableBuilder() {
  const dialog = byId("admin-modal");
  if (dialog && dialog.open) { dialog.close(); }
  const button = byId("admin-open");
  const login = byId("login-button");
  if (button) { button.hidden = true; }
  if (login) { login.hidden = false; }
  const panel = byId("admin-panel");
  if (panel) { panel.textContent = ""; }
  state.email = "";
  say("");
}

// Вкладка «Блоки»: модули сайта (page_blocks) прямо из окна управления.
const BLOCK_ROUTES = [
  ["home", "Главная"],
  ["schedule", "Расписание"],
  ["club", "Клуб"],
  ["trainers", "Тренеры"],
  ["articles", "Статьи"],
];

const BLOCK_SLOTS = [
  ["main", "Основная слева"],
  ["sidebar", "Боковая справа"],
];

const BLOCK_MODULES = [
  ["rich_text", "Текст с фото"],
  ["hero", "Герой"],
  ["gyms_grid", "Залы"],
  ["schedule_table", "Расписание таблица"],
  ["schedule_compact", "Расписание карточки"],
  ["articles", "Статьи"],
];

function areaEditor(host, html) {
  const node = document.createElement("textarea");
  node.className = "search__input";
  node.rows = 8;
  node.value = html || "";
  host.append(node);
  return { read: () => node.value };
}

function quillEditor(host, html) {
  const mount = document.createElement("div");
  host.append(mount);
  const quill = new globalThis.Quill(mount, {
    theme: "snow",
    placeholder: "Текст модуля",
    modules: {
      toolbar: [
        ["bold", "italic", "underline"],
        [{ header: [2, 3, false] }],
        [{ list: "ordered" }, { list: "bullet" }],
        ["link", "blockquote", "clean"],
      ],
    },
  });
  quill.root.innerHTML = html || "";
  return { read: () => quill.root.innerHTML };
}

function editorField(html) {
  const host = document.createElement("div");
  const editor = globalThis.Quill ? quillEditor(host, html) : areaEditor(host, html);
  return { field: label("Текст модуля", host), read: editor.read };
}

function blockFields(row) {
  const order = row.sort_order === undefined || row.sort_order === null
    ? 100 : row.sort_order;
  return {
    route: select("route", BLOCK_ROUTES, row.route || "home"),
    slot: select("slot", BLOCK_SLOTS, row.slot === "sidebar" ? "sidebar" : "main"),
    module: select("module", BLOCK_MODULES, row.module || "rich_text"),
    title: input("title", row.title),
    sort_order: input("sort_order", order, "number"),
    is_visible: checkbox(row.is_visible !== false),
    body: editorField(row.content_html),
  };
}

function blockValues(fields) {
  return {
    route: fields.route.value,
    slot: fields.slot.value,
    module: fields.module.value,
    title: fields.title.value.trim() || "Новый модуль",
    sort_order: Number(fields.sort_order.value) || 0,
    is_visible: fields.is_visible.checked,
    content_html: fields.body.read(),
  };
}

async function saveBlock(row, form, note, refresh) {
  try {
    const values = blockValues(form);
    if (row.id) { await updateRow("page_blocks", row.id, values); }
    else { await insertRow("page_blocks", values); }
    note.textContent = "Модуль сохранён.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function removeBlock(row, note, refresh) {
  if (!window.confirm("Удалить модуль со страницы?")) { return; }
  try {
    await removeRow("page_blocks", row.id);
    note.textContent = "Модуль удалён.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function toggleVisible(row, note, refresh) {
  try {
    await updateRow("page_blocks", row.id, { is_visible: row.is_visible === false });
    note.textContent = row.is_visible === false ? "Модуль показан." : "Модуль скрыт.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function blockCard(row, note, refresh) {
  const form = blockFields(row);
  const caption = row.is_visible === false ? "Показать" : "Скрыть";
  return block([
    label("Страница", form.route),
    label("Колонка", form.slot),
    label("Тип модуля", form.module),
    label("Заголовок", form.title),
    label("Порядок", form.sort_order),
    label("Виден на сайте", form.is_visible),
    form.body.field,
    action("Сохранить", () => saveBlock(row, form, note, refresh)),
    action(caption, () => toggleVisible(row, note, refresh), "btn btn--ghost"),
    action("Удалить", () => removeBlock(row, note, refresh), "btn btn--ghost"),
  ]);
}

async function addBlock(form, body, note, refresh) {
  const data = form.elements;
  const values = {
    route: data.route.value,
    slot: data.slot.value,
    module: data.module.value,
    title: data.title.value.trim() || "Новый модуль",
    sort_order: Number(data.sort_order.value) || 100,
    is_visible: data.is_visible.checked,
    content_html: body.read() || "<p></p>",
  };
  try {
    await insertRow("page_blocks", values);
    note.textContent = "Модуль добавлен.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addBlockForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  const body = editorField("");
  form.append(
    label("Страница", select("route", BLOCK_ROUTES, "home")),
    label("Колонка", select("slot", BLOCK_SLOTS, "main")),
    label("Тип модуля", select("module", BLOCK_MODULES, "rich_text")),
    label("Заголовок", input("title", "")),
    label("Порядок", input("sort_order", 100, "number")),
    label("Виден на сайте", checkbox(true)),
    body.field,
  );
  const submit = document.createElement("button");
  submit.type = "submit";
  submit.className = "btn";
  submit.textContent = "Добавить модуль";
  form.append(submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addBlock(form, body, note, refresh);
  });
  return form;
}

async function renderAdminBlocks(host) {
  host.textContent = "";
  const note = status("", false);
  const refresh = () => renderAdminBlocks(host);
  let rows = [];
  try {
    rows = await fetchAllPageBlocks();
  } catch (error) {
    host.append(status(`Модули не загрузились: ${error.message}`, true));
    return;
  }
  const hint = "Боковая колонка заполняет правую часть, остальные модули идут слева.";
  host.append(status(`Модулей сайта: ${rows.length}. ${hint}`, false));
  rows.forEach((row) => host.append(blockCard(row, note, refresh)));
  host.append(addBlockForm(note, refresh), note);
}
