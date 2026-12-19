// «Тренеры»: сетка карточек из таблицы pages (раздел «Тренеры»).

import { fetchPages } from "../db.js";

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

function trainerCard(page) {
  const box = el("article", "card");
  box.append(el("h3", "panel__title", page.title || "Тренер"));
  const body = el("div", "reader__body");
  body.innerHTML = page.content_html || "<p>Информация уточняется.</p>";
  box.append(body);
  return box;
}

function emptyBlock() {
  const box = el("section", "card");
  box.append(el("h2", "page-title", "Тренеры скоро появятся"));
  box.append(el("p", "muted", "Карточки заполняются в разделе «Страницы» админки."));
  return box;
}

function sidebarCard() {
  const card = el("section", "panel");
  card.append(el("h2", "panel__title", "Занятия"));
  card.append(el("p", "muted", "Расписание каждого тренера — в разделе «Расписание»."));
  return card;
}

export async function render({ view, sidebar, state }) {
  let pages = [];
  try {
    pages = await fetchPages("Тренеры");
  } catch (error) {
    view.append(el("p", "muted", "Не удалось загрузить тренеров."));
    console.warn("Магма: тренеры", error);
    return;
  }
  state.pages = pages;
  view.append(el("h1", "page-title", "Тренеры"));
  view.append(el("p", "page-lead", "Наставники клуба «Магма»."));
  if (!pages.length) {
    view.append(emptyBlock());
    return;
  }
  const grid = el("div", "gyms");
  pages.forEach((page) => grid.append(trainerCard(page)));
  view.append(grid);
  if (sidebar) {
    sidebar.append(sidebarCard());
  }
}
