// «Клуб»: вложенная навигация в сайдбаре и текст страницы из таблицы pages.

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

function navButton(page, active, onPick) {
  const label = page.title || page.slug;
  const button = el("button", active ? "chip chip--active" : "chip", label);
  button.type = "button";
  button.addEventListener("click", onPick);
  return button;
}

function navCard(pages, activeSlug, onPick) {
  const card = el("section", "panel");
  card.append(el("h2", "panel__title", "Клуб"));
  const list = el("div", "links");
  pages.forEach((page) => {
    const active = page.slug === activeSlug;
    list.append(navButton(page, active, () => onPick(page.slug)));
  });
  card.append(list);
  return card;
}

function articleBlock(page) {
  const box = el("section", "reader");
  box.append(el("h1", "reader__title", page.title || "Страница клуба"));
  const body = el("div", "reader__body");
  body.innerHTML = page.content_html || "<p>Текст страницы пока не заполнен.</p>";
  box.append(body);
  return box;
}

function emptyBlock() {
  const box = el("section", "card");
  box.append(el("h2", "page-title", "Раздел наполняется"));
  box.append(el("p", "muted", "Добавьте страницы в разделе «Клуб» в админке."));
  return box;
}

function openPage(slug) {
  window.location.hash = `#club/${slug}`;
}

export async function render({ view, sidebar, param, state }) {
  let pages = [];
  try {
    pages = await fetchPages("Клуб");
  } catch (error) {
    view.append(el("p", "muted", "Не удалось загрузить страницы клуба."));
    console.warn("Магма: клуб", error);
    return;
  }
  state.pages = pages;
  if (!pages.length) {
    view.append(emptyBlock());
    return;
  }
  const active = pages.find((page) => page.slug === param) || pages[0];
  view.append(articleBlock(active));
  if (sidebar) {
    sidebar.append(navCard(pages, active.slug, openPage));
  }
}
