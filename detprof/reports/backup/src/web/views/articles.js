// «Статьи»: две колонки — вкладки категорий и чтение слева, поиск и список справа.

import { fetchArticles } from "../db.js";

const ui = { rows: [], category: "", query: "", active: "" };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

function plain(html) {
  const box = document.createElement("div");
  box.innerHTML = html || "";
  return (box.textContent || "").toLowerCase();
}

function categories() {
  const names = ui.rows.map((row) => row.category).filter(Boolean);
  return Array.from(new Set(names)).sort((left, right) => left.localeCompare(right));
}

function visibleRows() {
  return ui.rows.filter((row) => {
    if (ui.category && row.category !== ui.category) {
      return false;
    }
    const query = ui.query.trim().toLowerCase();
    if (!query) {
      return true;
    }
    const hay = `${row.title || ""} ${row.category || ""} ${plain(row.content_html)}`;
    return hay.toLowerCase().includes(query);
  });
}

function ensureActive(rows) {
  const known = rows.some((row) => String(row.id) === ui.active);
  if (!known) {
    ui.active = rows.length ? String(rows[0].id) : "";
  }
}

function pickCategory(name, tabsHost, readerHost, listHost) {
  ui.category = name;
  drawTabs(tabsHost, readerHost, listHost);
  drawReader(readerHost, listHost);
  drawList(listHost);
}

function chip(label, active, onPick) {
  const button = el("button", active ? "tab tab-active" : "tab", label);
  button.type = "button";
  button.setAttribute("role", "tab");
  button.setAttribute("aria-selected", String(active));
  button.addEventListener("click", onPick);
  return button;
}

function drawTabs(host, readerHost, listHost) {
  host.textContent = "";
  host.append(chip("Все разделы", ui.category === "", () => {
    pickCategory("", host, readerHost, listHost);
  }));
  categories().forEach((name) => {
    host.append(chip(name, ui.category === name, () => {
      pickCategory(name, host, readerHost, listHost);
    }));
  });
}

function drawReader(host, listHost) {
  host.textContent = "";
  const rows = visibleRows();
  ensureActive(rows);
  const row = rows.find((item) => String(item.id) === ui.active);
  const box = el("section", "reader");
  if (!row) {
    box.append(el("h2", "reader__title", "Статья не выбрана"));
    box.append(el("p", "muted", "Выберите статью в списке справа."));
    host.append(box);
    return;
  }
  box.append(el("h1", "reader__title", row.title || "Статья"));
  const body = el("div", "reader__body");
  body.innerHTML = row.content_html || "<p>Текст статьи пока не заполнен.</p>";
  box.append(body);
  host.append(box);
  drawList(listHost);
}

function itemButton(row, listHost) {
  const active = String(row.id) === ui.active;
  const wrap = document.createElement("div");
  wrap.dataset.editTable = "articles";
  wrap.dataset.editId = String(row.id);
  wrap.dataset.dragId = String(row.id);
  const button = el("button", active ? "article-item article-item--active" : "article-item");
  button.type = "button";
  button.append(el("span", "article-item__cat", row.category || "Без раздела"));
  button.append(el("span", "", row.title || "Статья"));
  button.addEventListener("click", () => {
    ui.active = String(row.id);
    const readerHost = document.getElementById("articles-reader");
    if (readerHost) {
      drawReader(readerHost, listHost);
    }
  });
  wrap.append(button);
  return wrap;
}

function drawList(host) {
  host.textContent = "";
  const rows = visibleRows();
  if (!rows.length) {
    host.append(el("p", "muted", "Статьи не найдены. Попробуйте другой запрос."));
    return;
  }
  rows.forEach((row) => host.append(itemButton(row, host)));
}

function searchNode(listHost) {
  const input = el("input", "search__input");
  input.type = "search";
  input.placeholder = "Поиск по статьям";
  input.autocomplete = "off";
  input.addEventListener("input", () => {
    ui.query = input.value || "";
    drawList(listHost);
  });
  const wrap = el("label", "search");
  wrap.append(input);
  return wrap;
}

export async function render({ view, sidebar, state }) {
  try {
    ui.rows = await fetchArticles();
    state.articles = ui.rows;
  } catch (error) {
    view.append(el("p", "muted", "Не удалось загрузить статьи."));
    console.warn("Магма: статьи", error);
    return;
  }
  const layout = el("div", "articles-layout");
  const left = el("div", "content");
  const right = el("div", "content");
  const tabsHost = el("div", "tabs tabs-boxed tabs-scroll");
  tabsHost.setAttribute("role", "tablist");
  tabsHost.setAttribute("aria-label", "Разделы статей");
  const readerHost = el("div", "content");
  readerHost.id = "articles-reader";
  const listHost = el("div", "article-list");
  listHost.dataset.dragGroup = "articles";
  listHost.style.maxHeight = "68vh";
  listHost.style.overflowY = "auto";
  left.append(tabsHost, readerHost);
  right.append(searchNode(listHost), listHost);
  layout.append(left, right);
  view.append(el("h1", "page-title", "Статьи"));
  view.append(el("p", "page-lead", "Советы тренеров и материалы клуба."));
  view.append(layout);
  drawTabs(tabsHost, readerHost, listHost);
  drawReader(readerHost, listHost);
  drawList(listHost);
  if (sidebar) {
    const card = el("section", "panel");
    card.append(el("h2", "panel__title", "Всего статей"));
    card.append(el("p", "muted", String(ui.rows.length)));
    sidebar.append(card);
  }
}
