// Библиотека статей: каталог по разделам, поиск и раскрытие текста.

import { fetchArticles } from "./db.js";

const view = { rows: [], category: "", query: "" };

function plainText(html) {
  const box = document.createElement("div");
  box.innerHTML = html || "";
  return (box.textContent || "").toLowerCase();
}

function categories() {
  const names = view.rows.map((row) => row.category).filter(Boolean);
  return Array.from(new Set(names)).sort((left, right) => left.localeCompare(right));
}

function chip(label, active, onPick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = active ? "chip chip--active" : "chip";
  button.textContent = label;
  button.addEventListener("click", onPick);
  return button;
}

function pickCategory(name) {
  view.category = name;
  renderChips();
  renderList();
}

function renderChips() {
  const box = document.getElementById("category-chips");
  if (!box) {
    return;
  }
  box.textContent = "";
  box.append(chip("Все разделы", view.category === "", () => pickCategory("")));
  categories().forEach((name) => {
    box.append(chip(name, view.category === name, () => pickCategory(name)));
  });
}

function matches(row) {
  if (view.category && row.category !== view.category) {
    return false;
  }
  const query = view.query.trim().toLowerCase();
  if (!query) {
    return true;
  }
  const haystack = `${row.title || ""} ${row.category || ""} ${plainText(row.content_html)}`;
  return haystack.toLowerCase().includes(query);
}

function card(row) {
  const item = document.createElement("article");
  item.className = "article";
  const category = document.createElement("span");
  category.className = "article__category";
  category.textContent = row.category || "Без раздела";
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.className = "article__title";
  summary.textContent = row.title || "Статья";
  const body = document.createElement("div");
  body.className = "article__body";
  body.innerHTML = row.content_html || "";
  details.append(summary, body);
  item.append(category, details);
  return item;
}

function renderList() {
  const list = document.getElementById("articles-list");
  if (!list) {
    return;
  }
  list.textContent = "";
  const rows = view.rows.filter(matches);
  if (!rows.length) {
    const note = document.createElement("p");
    note.className = "section__lead";
    note.textContent = "Статьи не найдены. Попробуйте другой запрос.";
    list.append(note);
    return;
  }
  rows.forEach((row) => list.append(card(row)));
}

function setupSearch() {
  const input = document.getElementById("article-search");
  if (!input) {
    return;
  }
  input.addEventListener("input", (event) => {
    view.query = event.target.value || "";
    renderList();
  });
}

export async function renderArticles(state) {
  const list = document.getElementById("articles-list");
  if (!list) {
    return;
  }
  try {
    view.rows = await fetchArticles();
    state.articles = view.rows;
  } catch (error) {
    list.textContent = "Не удалось загрузить статьи.";
    console.warn("Магма: библиотека", error);
    return;
  }
  setupSearch();
  renderChips();
  renderList();
}
