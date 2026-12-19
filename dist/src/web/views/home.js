// Главная: герой с фото каратиста, краткая статистика и быстрые ссылки.

import {
  fetchPage,
  fetchPages,
  fetchGyms,
  fetchArticles,
  publicUrl,
} from "../db.js";

const QUICK = [
  ["#schedule", "Расписание занятий"],
  ["#trainers", "Наши тренеры"],
  ["#articles", "Статьи и советы"],
  ["#club/vstup", "Как записаться"],
];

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

function splitHero(html) {
  const box = document.createElement("div");
  box.innerHTML = html || "";
  const img = box.querySelector("img");
  let src = "";
  if (img) {
    src = img.getAttribute("src") || "";
    img.remove();
  }
  return { src: src, html: box.innerHTML };
}

function photoNode(src) {
  const img = document.createElement("img");
  img.className = "hero__photo";
  img.alt = "Каратист клуба «Магма»";
  img.loading = "lazy";
  if (src) {
    img.src = src.startsWith("http") ? src : publicUrl(src);
  }
  return img;
}

function heroBlock(page) {
  const box = el("section", "hero");
  const parts = splitHero(page ? page.content_html : "");
  const info = el("div", "hero__info");
  const title = page && page.title ? page.title : "Клуб каратэ «Магма»";
  info.append(el("h1", "hero__title", title));
  const text = el("div", "hero__text");
  text.innerHTML = parts.html || "<p>Каратэ для детей и взрослых в Красноярске.</p>";
  const cta = el("a", "btn", "Смотреть расписание");
  cta.href = "#schedule";
  info.append(text, cta);
  box.append(info, photoNode(parts.src));
  return box;
}

function statCard(value, label) {
  const box = el("div", "stat");
  box.append(el("span", "stat__value", String(value)));
  box.append(el("span", "stat__label", label));
  return box;
}

function statsBlock(counts) {
  const box = el("section", "stats");
  box.append(statCard(counts.gyms, "залов"));
  box.append(statCard(counts.trainers, "тренеров"));
  box.append(statCard(counts.articles, "статей"));
  box.append(statCard(7, "дней в неделю"));
  return box;
}

function linksBlock() {
  const box = el("section", "card");
  box.append(el("h2", "panel__title", "С чего начать"));
  const list = el("div", "links");
  QUICK.forEach(([href, label]) => {
    const link = el("a", "link-card", label);
    link.href = href;
    list.append(link);
  });
  box.append(list);
  return box;
}

async function counts() {
  const [gyms, articles, trainers] = await Promise.all([
    fetchGyms().catch(() => []),
    fetchArticles().catch(() => []),
    fetchPages("Тренеры").catch(() => []),
  ]);
  return {
    gyms: gyms.length,
    articles: articles.length,
    trainers: trainers.length,
  };
}

function sidebarCard(state) {
  const card = el("section", "panel");
  card.append(el("h2", "panel__title", "Клуб «Магма»"));
  card.append(el("p", "muted", state.settings.city || "Красноярск"));
  card.append(el("p", "muted", state.settings.phone || "Телефон уточняется"));
  return card;
}

export async function render({ view, sidebar, state }) {
  const page = await fetchPage("hero").catch(() => null);
  const numbers = await counts();
  view.append(heroBlock(page));
  view.append(statsBlock(numbers));
  view.append(linksBlock());
  if (sidebar) {
    sidebar.append(sidebarCard(state));
  }
}
