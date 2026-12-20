// Блоки страницы (page_blocks): рендер пресетов и правка в конструкторе.

import {
  fetchAllPageBlocks, fetchSchedule, fetchGyms, fetchArticles, fetchPages,
  updateRow, removeRow, publicUrl,
} from "./db.js";
import { heroSection, extrasSection } from "./views/home.js";

const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

export const PRESETS = {
  rich_text: "Текст с фото",
  hero: "Герой",
  gyms_grid: "Залы",
  schedule_table: "Расписание таблица",
  schedule_compact: "Расписание карточки",
  articles: "Статьи",
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function status(text) {
  const box = document.querySelector(".builder-bar__status");
  if (box) { box.textContent = text; }
}

function byTime(left, right) {
  const day = Number(left.day_of_week) - Number(right.day_of_week);
  return day !== 0 ? day : String(left.time_range || "")
    .localeCompare(String(right.time_range || ""));
}

function scheduleTable(data) {
  const wrap = el("div", "table-wrap");
  const table = el("table", "schedule");
  const head = el("thead");
  const row = el("tr");
  ["День и время", "Группа", "Тренер"].forEach((text) => {
    const th = el("th", "", text);
    th.scope = "col";
    row.append(th);
  });
  head.append(row);
  const body = el("tbody");
  body.dataset.dragGroup = "schedule";
  const rows = (data.rows || []).slice().sort(byTime);
  rows.forEach((item) => {
    const day = DAYS[Number(item.day_of_week) - 1] || "—";
    const tr = el("tr");
    tr.append(el("td", "", `${day}, ${item.time_range || ""}`));
    tr.append(el("td", "", item.group_name || ""));
    tr.append(el("td", "", item.trainer_name || ""));
    body.append(tr);
  });
  if (!rows.length) {
    const td = el("td", "muted", "Занятий пока нет.");
    td.colSpan = 3;
    const tr = el("tr");
    tr.append(td);
    body.append(tr);
  }
  table.append(head, body);
  wrap.append(table);
  return wrap;
}

function scheduleCompact(data) {
  const list = el("div", "links");
  const rows = (data.rows || []).slice().sort(byTime);
  rows.forEach((row) => {
    const day = DAYS[Number(row.day_of_week) - 1] || "—";
    const card = el("div", "link-card");
    card.append(el("span", "", `${day}, ${row.time_range || ""}`));
    card.append(el("span", "muted", `${row.group_name || ""} · ${row.trainer_name || ""}`));
    list.append(card);
  });
  if (!rows.length) { list.append(el("p", "muted", "Занятий пока нет.")); }
  return list;
}

function gymsGrid(data) {
  const grid = el("div", "gyms");
  (data.gyms || []).forEach((gym) => {
    const card = el("article", "card");
    if (gym.photo_url) {
      const img = el("img", "gym__photo");
      img.src = publicUrl(gym.photo_url);
      img.alt = gym.name || "Зал клуба";
      img.loading = "lazy";
      card.append(img);
    }
    card.append(el("h3", "panel__title", gym.name || "Зал"));
    card.append(el("p", "muted", gym.address || "Адрес уточняется"));
    grid.append(card);
  });
  if (!grid.children.length) { grid.append(el("p", "muted", "Залы пока не заполнены.")); }
  return grid;
}

function articlesList(data) {
  const list = el("div", "links");
  const rows = (data.articles || []).slice()
    .sort((left, right) => String(left.title || "")
      .localeCompare(String(right.title || "")))
    .slice(0, 5);
  rows.forEach((row) => {
    const card = el("a", "link-card");
    card.href = "#articles";
    card.append(el("span", "", row.title || "Статья"));
    card.append(el("span", "muted", row.category || "Статья"));
    list.append(card);
  });
  if (!rows.length) { list.append(el("p", "muted", "Статьи скоро появятся.")); }
  return list;
}

function bodyFor(block, data) {
  if (block.module === "hero") { return heroSection(block, { editable: false }); }
  if (block.module === "schedule_table") { return scheduleTable(data); }
  if (block.module === "schedule_compact") { return scheduleCompact(data); }
  if (block.module === "gyms_grid") { return gymsGrid(data); }
  if (block.module === "articles") { return articlesList(data); }
  const body = el("div", "reader__body");
  body.innerHTML = block.content_html || "<p>Текст блока пока не заполнен.</p>";
  return body;
}

// Пресет «герой» уже карточка: второй рамки вокруг него быть не должно.
function blockNode(block, data) {
  const body = bodyFor(block, data);
  const box = block.module === "hero" ? body : el("section", "block");
  box.dataset.blockId = String(block.id);
  box.dataset.blockModule = block.module || "rich_text";
  box.dataset.blockRoute = block.route || "";
  box.dataset.blockSlot = block.slot === "sidebar" ? "sidebar" : "main";
  box.dataset.blockVisible = block.is_visible === false ? "0" : "1";
  box.dataset.dragId = String(block.id);
  if (block.is_visible === false) { box.classList.add("block--hidden"); }
  const head = el("div", "block-head");
  head.hidden = true;
  const actions = el("div", "block__actions");
  actions.dataset.blockActions = "1";
  head.append(actions);
  if (box === body) { box.prepend(head); } else { box.append(head, body); }
  return box;
}

function extrasFor(data) {
  const numbers = {
    gyms: (data.gyms || []).length,
    trainers: (data.trainers || []).length,
    schedule: (data.rows || []).length,
    articles: (data.articles || []).length,
  };
  return extrasSection(numbers, data.articles || []);
}

// Колонка slot: 'main' — в #view, 'sidebar' — в правую колонку #sidebar.
export function renderBlocks(view, sidebar, blocks, context) {
  const data = context.data || {};
  const main = document.createDocumentFragment();
  const side = document.createDocumentFragment();
  let sideCount = 0;
  blocks.forEach((block) => {
    if (!context.builder && block.is_visible === false) { return; }
    const node = blockNode(block, data);
    if (block.slot === "sidebar") {
      side.append(node);
      sideCount += 1;
    } else {
      main.append(node);
    }
  });
  if ((data.route || "") === "home") { main.append(extrasFor(data)); }
  view.replaceChildren(main);
  view.dataset.dragGroup = "page_blocks";
  view.style.gridColumn = sideCount ? "" : "1 / -1";
  if (sidebar) {
    sidebar.replaceChildren(side);
    sidebar.hidden = sideCount === 0;
  }
}

// Пустой #sidebar скрыт: при переходе на другой маршрут возвращаем обычную сетку.
function resetLayout() {
  const view = document.getElementById("view");
  const sidebar = document.getElementById("sidebar");
  if (view) { view.style.gridColumn = ""; }
  if (sidebar) { sidebar.hidden = false; }
}

window.addEventListener("hashchange", resetLayout);

export async function loadRouteData(route) {
  const articles = await fetchArticles().catch(() => []);
  if (route === "schedule") {
    const [rows, gyms] = await Promise.all([fetchSchedule(), fetchGyms()]);
    return { route: route, rows: rows, gyms: gyms, articles: articles };
  }
  if (route === "home") {
    const [gyms, trainers, rows] = await Promise.all([
      fetchGyms().catch(() => []),
      fetchPages("Тренеры").catch(() => []),
      fetchSchedule().catch(() => []),
    ]);
    return {
      route: route, gyms: gyms, trainers: trainers, rows: rows, articles: articles,
    };
  }
  return { route: route, articles: articles };
}
export function iconButton(label, title, onClick) {
  const node = el("button", "icon-btn", label);
  node.type = "button";
  node.title = title;
  node.setAttribute("aria-label", title);
  node.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    onClick();
  });
  return node;
}

async function editBlock(id) {
  const home = await import("./views/home.js");
  if (!home.TABLES.page_blocks) {
    home.TABLES.page_blocks = {
      name: "Блок страницы",
      load: fetchAllPageBlocks,
      columns: [
        ["route", "Маршрут"], ["module", "Модуль"], ["title", "Заголовок"],
        ["content_html", "Текст (HTML)", "area"],
        ["sort_order", "Порядок", "number"], ["is_visible", "Виден", "check"],
      ],
    };
  }
  await home.editRow("page_blocks", id);
}

async function toggleBlock(box) {
  const next = box.dataset.blockVisible !== "1";
  await updateRow("page_blocks", box.dataset.blockId, { is_visible: next });
  box.dataset.blockVisible = next ? "1" : "0";
  box.classList.toggle("block--hidden", !next);
}

async function dropBlock(box) {
  if (!window.confirm("Удалить блок со страницы?")) { return; }
  await removeRow("page_blocks", box.dataset.blockId);
  box.remove();
  status("Блок удалён.");
}

function presetSelect(box) {
  const select = el("select", "block__preset");
  select.title = "Пресет модуля";
  Object.entries(PRESETS).forEach(([value, caption]) => {
    const option = el("option", "", caption);
    option.value = value;
    option.selected = box.dataset.blockModule === value;
    select.append(option);
  });
  select.addEventListener("change", () => {
    updateRow("page_blocks", box.dataset.blockId, { module: select.value })
      .then(() => window.dispatchEvent(new Event("hashchange")))
      .catch((problem) => status(problem.message));
  });
  return select;
}

export function decorateBlocks(root) {
  if (!document.body.classList.contains("builder-on")) { return; }
  root.querySelectorAll("[data-block-id]").forEach((box) => {
    if (box.dataset.blockDecorated) { return; }
    box.dataset.blockDecorated = "1";
    const head = box.querySelector(".block-head");
    const actions = box.querySelector("[data-block-actions]");
    if (!head || !actions) { return; }
    head.hidden = false;
    const drag = el("span", "icon-btn icon-btn--drag", "⠿");
    drag.title = "Перетащить блок";
    actions.append(
      drag,
      iconButton("✎", "Изменить блок", () => editBlock(box.dataset.blockId)),
      iconButton("👁", "Показать или скрыть", () => toggleBlock(box)),
      iconButton("✕", "Удалить блок", () => dropBlock(box)),
      presetSelect(box),
    );
    box.draggable = true;
  });
}

