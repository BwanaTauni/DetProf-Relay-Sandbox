// Библиотека чистых модульных виджетов клуба «Магма».
// Каждый виджет описывает себя: имя, подпись и рендер. Реестр строит
// упорядоченные блоки страницы из page_blocks: слоты main/sidebar, показ
// заголовка, цвет заголовка и фон. В герое — спортивное фото, без SVG-человечков.

import { withFallback } from "./seed.js";

const registry = new Map();

// Заглушка спортивного фото (Unsplash) для героя и залов, когда в базе нет
// пользовательского изображения из медиатеки Supabase.
const SPORT_PHOTO =
  "https://images.unsplash.com/photo-1571019613454-1cb2f99b2d8b?w=1200&q=80";

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

export function registerWidget(definition) {
  registry.set(definition.name, definition);
  return definition;
}

export function getWidget(name) {
  return registry.get(name) || null;
}

export function widgetCatalog() {
  return [...registry.values()];
}

function imgEl(src, alt, cls) {
  const img = el("img", cls);
  img.src = src;
  img.alt = alt || "";
  img.loading = "lazy";
  return img;
}

function mediaSrc(value, ctx) {
  if (!value) { return ""; }
  return ctx && ctx.publicUrl ? ctx.publicUrl(value) : value;
}

function shell(block) {
  const tone = block.bg_tone === "slate-50" ? "var(--slate-50)" : "#ffffff";
  const section = el("section", "card");
  section.style.background = tone;
  if (block.show_title && block.title) {
    const title = el("h3", "panel__title", block.title);
    title.style.color = block.title_color || "#0284c7";
    section.append(title);
  }
  return section;
}

export function renderBlocks(blocks, ctx) {
  const main = document.createDocumentFragment();
  const sidebar = document.createDocumentFragment();
  const rows = (blocks || [])
    .filter((b) => b.is_visible !== false)
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
  for (const block of rows) {
    const widget = getWidget(block.module);
    if (!widget) { continue; }
    const section = shell(block);
    try {
      section.append(widget.render(block, ctx));
    } catch (problem) {
      console.warn("Магма: виджет", block.module, "не отрисовался", problem);
    }
    (block.slot === "sidebar" ? sidebar : main).append(section);
  }
  return { main: main, sidebar: sidebar };
}

registerWidget({
  name: "hero",
  label: "Герой главной",
  render(block, ctx) {
    const s = block.settings || {};
    const wrap = el("div", "hero");
    const copy = el("div", "hero__copy");
    if (s.badge) { copy.append(el("p", "muted", s.badge)); }
    copy.append(el("h2", "hero__title",
      block.title || (ctx.state && ctx.state.clubName) || "Магма"));
    if (s.subtitle) { copy.append(el("p", "hero__text", s.subtitle)); }
    const link = el("a", "btn btn-primary", s.cta_text || "Записаться");
    link.href = s.cta_href || "#home";
    copy.append(link);
    wrap.append(copy);
    const src = mediaSrc(s.image, ctx) || SPORT_PHOTO;
    wrap.append(imgEl(src, s.image_alt || "Спортивная тренировка в клубе «Магма»", "hero__photo"));
    return wrap;
  },
});

registerWidget({
  name: "stats",
  label: "Цифры клуба",
  render(block) {
    const items = (block.settings && block.settings.items) || [];
    const grid = el("div", "stats");
    for (const item of items) {
      const cell = el("div", "stat");
      cell.append(el("span", "stat__value", item.value || ""));
      cell.append(el("span", "stat__label", item.label || ""));
      grid.append(cell);
    }
    return grid;
  },
});

registerWidget({
  name: "gyms_grid",
  label: "Сетка залов",
  render(block, ctx) {
    const gyms = withFallback("gyms", ctx && ctx.data && ctx.data.gyms);
    const grid = el("div", "gyms");
    if (!gyms.length) {
      grid.append(el("p", "muted", "Залы клуба скоро появятся."));
      return grid;
    }
    for (const gym of gyms) {
      const card = el("article", "card");
      const src = mediaSrc(gym.photo_path || gym.photo, ctx);
      if (src) { card.append(imgEl(src, gym.name, "gym__photo")); }
      card.append(el("h3", "panel__title", gym.name || "Зал"));
      card.append(el("p", "muted", gym.address || ""));
      grid.append(card);
    }
    return grid;
  },
});

const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

function dayLabel(value) {
  const num = Number(value);
  if (Number.isInteger(num) && num >= 1 && num <= 7) { return DAYS[num - 1]; }
  return value == null ? "" : String(value);
}

function cell(row, value) {
  row.append(el("td", "", value == null ? "" : String(value)));
}

registerWidget({
  name: "schedule_table",
  label: "Расписание таблицей",
  render(block, ctx) {
    const rows = withFallback("schedule", ctx && ctx.data && ctx.data.schedule);
    const wrap = el("div", "table-wrap");
    const table = el("table", "schedule");
    const head = el("thead");
    const hrow = document.createElement("tr");
    ["День", "Время", "Группа", "Тренер", "Зал"].forEach((t) => hrow.append(el("th", "", t)));
    head.append(hrow);
    const body = el("tbody");
    for (const item of rows) {
      const trow = document.createElement("tr");
      cell(trow, dayLabel(item.day_of_week));
      cell(trow, item.time);
      cell(trow, item.class_name);
      cell(trow, item.trainer);
      cell(trow, item.gym);
      body.append(trow);
    }
    table.append(head, body);
    wrap.append(table);
    return wrap;
  },
});

registerWidget({
  name: "schedule_cards",
  label: "Ближайшие занятия карточками",
  render(block, ctx) {
    const limit = Number((block.settings || {}).limit) || 5;
    const rows = withFallback("schedule", ctx && ctx.data && ctx.data.schedule).slice(0, limit);
    const list = el("div", "links");
    for (const item of rows) {
      const card = el("div", "link-card");
      card.append(el("span", "", `${dayLabel(item.day_of_week)} ${item.time || ""}`.trim()));
      card.append(el("span", "muted", item.class_name || ""));
      list.append(card);
    }
    return list;
  },
});

registerWidget({
  name: "trainers_grid",
  label: "Карточки тренеров",
  render(block, ctx) {
    const trainers = withFallback("trainers", ctx && ctx.data && ctx.data.trainers);
    const grid = el("div", "gyms");
    for (const trainer of trainers) {
      const card = el("article", "card");
      card.append(el("h3", "panel__title", trainer.name || "Тренер"));
      card.append(el("p", "muted", trainer.role || ""));
      card.append(el("p", "", trainer.bio || ""));
      if (Array.isArray(trainer.achievements) && trainer.achievements.length) {
        const chips = el("div", "chips");
        for (const item of trainer.achievements) { chips.append(el("span", "chip", item)); }
        card.append(chips);
      }
      grid.append(card);
    }
    return grid;
  },
});

function collectCategories(articles) {
  const names = new Set();
  for (const item of articles) {
    if (item.category) { names.add(item.category); }
  }
  return [...names].sort();
}

function matches(item, query, category) {
  const text = `${item.title || ""} ${item.summary || ""}`.toLowerCase();
  return (!query || text.includes(query)) && (!category || item.category === category);
}

function fillReader(panel, item) {
  panel.textContent = "";
  panel.append(el("h3", "reader__title", item.title || "Без названия"));
  const body = el("div", "reader__body");
  body.innerHTML = item.html || item.content_html || item.body || "";
  panel.append(body);
}

function buildChips(articles, state, rebuild) {
  const chips = el("div", "chips");
  const nodes = [];
  for (const name of ["", ...collectCategories(articles)]) {
    const chip = el("button", "chip", name || "Все");
    chip.type = "button";
    chip.classList.toggle("chip--active", name === "");
    chip.addEventListener("click", () => {
      state.category = name;
      nodes.forEach((n) => n.classList.remove("chip--active"));
      chip.classList.add("chip--active");
      rebuild();
    });
    nodes.push(chip);
    chips.append(chip);
  }
  return chips;
}

function buildList(articles, state, list, panel) {
  list.textContent = "";
  const shown = articles.filter((a) => matches(a, state.query, state.category));
  shown.forEach((item) => {
    const btn = el("button", "article-item", item.title || "Без названия");
    btn.type = "button";
    btn.append(el("span", "article-item__cat", item.category || ""));
    btn.addEventListener("click", () => {
      list.querySelectorAll(".article-item").forEach((n) => n.classList.remove("article-item--active"));
      btn.classList.add("article-item--active");
      fillReader(panel, item);
    });
    list.append(btn);
  });
  fillReader(panel, shown[0] || { title: "Ничего не найдено" });
}

registerWidget({
  name: "articles_reader",
  label: "Читалка статей",
  render(block, ctx) {
    const articles = withFallback("articles", ctx && ctx.data && ctx.data.articles);
    const state = { query: "", category: "" };
    const wrap = el("div", "layout");
    const main = el("div", "content");
    const side = el("div");
    const list = el("div", "article-list");
    const panel = el("div", "reader");
    const rebuild = () => buildList(articles, state, list, panel);
    const search = el("input", "search__input");
    search.type = "search";
    search.placeholder = "Поиск по статьям";
    search.addEventListener("input", () => { state.query = search.value.trim().toLowerCase(); rebuild(); });
    main.append(el("div", "search"), list, panel);
    const cats = el("div", "panel");
    cats.append(el("p", "panel__title", "Категории"));
    cats.append(buildChips(articles, state, rebuild));
    side.append(cats);
    wrap.append(main, side);
    rebuild();
    return wrap;
  },
});

registerWidget({
  name: "rich_text",
  label: "Богатый текст",
  render(block) {
    const box = el("div", "reader__body");
    box.innerHTML = block.content_html || "<p>Текст блока пока не заполнен.</p>";
    return box;
  },
});
