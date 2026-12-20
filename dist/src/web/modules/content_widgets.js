// Контентные виджеты «Магма»: залы, тренеры, читалка статей и богатый текст.
// Каждый виджет регистрирует свою декларативную схему настроек в реестре
// core_widgets: заголовок, цвет, фон — общие поля добавляет реестр.

import { registerWidget, el } from "./core_widgets.js";
import { withFallback } from "../seed.js";

function photo(value, ctx, alt) {
  const src = value ? (ctx.publicUrl ? ctx.publicUrl(value) : value) : "";
  if (!src) { return null; }
  const img = el("img", "gym__photo");
  img.src = src;
  img.alt = alt || "";
  return img;
}

registerWidget({
  name: "gyms_grid",
  label: "Сетка залов",
  schema: [{ key: "show_photos", kind: "toggle", label: "Показывать фото" }],
  render(block, ctx) {
    const gyms = withFallback("gyms", ctx.data && ctx.data.gyms);
    const grid = el("div", "gyms");
    if (!gyms.length) {
      grid.append(el("p", "muted", "Залы клуба скоро появятся."));
      return grid;
    }
    const showPhotos = (block.settings || {}).show_photos !== false;
    for (const gym of gyms) {
      const card = el("article", "card");
      if (showPhotos) {
        const img = photo(gym.photo_path || gym.photo, ctx, gym.name);
        if (img) { card.append(img); }
      }
      card.append(el("h3", "panel__title", gym.name || "Зал"));
      card.append(el("p", "muted", gym.address || ""));
      grid.append(card);
    }
    return grid;
  },
});

registerWidget({
  name: "trainers_grid",
  label: "Карточки тренеров",
  schema: [{ key: "show_achievements", kind: "toggle", label: "Показывать достижения" }],
  render(block, ctx) {
    const trainers = withFallback("trainers", ctx.data && ctx.data.trainers);
    const showAch = (block.settings || {}).show_achievements !== false;
    const grid = el("div", "gyms");
    for (const trainer of trainers) {
      const card = el("article", "card");
      card.append(el("h3", "panel__title", trainer.name || "Тренер"));
      card.append(el("p", "muted", trainer.role || ""));
      card.append(el("p", "", trainer.bio || ""));
      if (showAch && Array.isArray(trainer.achievements) && trainer.achievements.length) {
        const chips = el("div", "chips");
        for (const item of trainer.achievements) {
          chips.append(el("span", "chip", item));
        }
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
  const byText = !query || text.includes(query);
  const byCat = !category || item.category === category;
  return byText && byCat;
}

function articleBody(item) {
  return item.html || item.content_html || item.body || "";
}

function fillReader(panel, item) {
  panel.textContent = "";
  panel.append(el("h3", "reader__title", item.title || "Без названия"));
  const body = el("div", "reader__body");
  body.innerHTML = articleBody(item) || "<p>Текст статьи появится здесь.</p>";
  panel.append(body);
}

function buildSearch(state, rebuild) {
  const search = el("div", "search");
  const input = el("input", "search__input");
  input.type = "search";
  input.placeholder = "Поиск по статьям";
  input.addEventListener("input", () => {
    state.query = input.value.trim().toLowerCase();
    rebuild();
  });
  search.append(input);
  return search;
}

function refreshList(articles, state, list, panel) {
  list.textContent = "";
  const shown = articles.filter((item) => matches(item, state.query, state.category));
  for (const item of shown) {
    const button = el("button", "article-item", item.title || "Без названия");
    button.type = "button";
    button.append(el("span", "article-item__cat", item.category || ""));
    button.addEventListener("click", () => {
      list.querySelectorAll(".article-item")
        .forEach((node) => node.classList.remove("article-item--active"));
      button.classList.add("article-item--active");
      fillReader(panel, item);
    });
    list.append(button);
  }
  const first = shown[0] || { title: "Ничего не найдено", html: "" };
  fillReader(panel, first);
}

function buildCategories(articles, state, rebuild) {
  const categories = el("div", "panel");
  categories.append(el("p", "panel__title", "Категории"));
  const chips = el("div", "chips");
  const chipNodes = [];
  for (const name of ["", ...collectCategories(articles)]) {
    const chip = el("button", "chip chip--active", name || "Все");
    chip.type = "button";
    chip.addEventListener("click", () => {
      state.category = name;
      chipNodes.forEach((node) => node.classList.remove("chip--active"));
      chip.classList.add("chip--active");
      rebuild();
    });
    chipNodes.push(chip);
    chips.append(chip);
  }
  categories.append(chips);
  return categories;
}

function buildReader(articles, settings) {
  const state = { query: "", category: "" };
  const wrap = el("div", "layout");
  const main = el("div", "content");
  const side = el("div");
  const list = el("div", "article-list");
  const panel = el("div", "reader");
  const rebuild = () => refreshList(articles, state, list, panel);
  if (settings.show_search !== false) {
    main.append(buildSearch(state, rebuild));
  }
  main.append(list, panel);
  side.append(buildCategories(articles, state, rebuild));
  wrap.append(main, side);
  rebuild();
  return wrap;
}

registerWidget({
  name: "articles_reader",
  label: "Читалка статей",
  schema: [
    { key: "show_search", kind: "toggle", label: "Показывать поиск" },
    { key: "category_first", kind: "toggle", label: "Категории сверху справа" },
  ],
  render(block, ctx) {
    const articles = withFallback("articles", ctx.data && ctx.data.articles);
    return buildReader(articles, block.settings || {});
  },
});

registerWidget({
  name: "rich_text",
  label: "Богатый текст",
  schema: [{ key: "content_html", kind: "html", label: "Текст блока (HTML)" }],
  render(block) {
    const box = el("div", "reader__body");
    box.innerHTML = block.content_html || "<p>Текст блока пока не заполнен.</p>";
    return box;
  },
});
