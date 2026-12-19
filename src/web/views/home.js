// Главная: DaisyUI-герой, статистика клуба и свежие статьи.
import {
  fetchPage, fetchPages, fetchGyms, fetchArticles, fetchMenu, fetchSchedule,
  updateRow, insertRow, upsertPage, uploadMedia, publicUrl,
} from "../db.js";

const FALLBACK_TITLE = "Клуб каратэ «Магма»";
const FALLBACK_TEXT = "Каратэ для детей и взрослых в Красноярске: залы, тренеры, " +
  "расписание занятий и статьи клуба.";
const KARATE_ART = [
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">',
  '<rect width="400" height="300" fill="#e0f2fe"/>',
  '<circle cx="200" cy="84" r="26" fill="#0284c7"/>',
  '<path d="M200 112 L200 196 M200 132 L146 170 M200 132 L254 170 ',
  'M200 196 L162 252 M200 196 L238 252" stroke="#0284c7" ',
  'stroke-width="14" stroke-linecap="round" fill="none"/>',
  "</svg>",
].join("");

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
  img.className = "hero__photo rounded-box shadow";
  img.alt = "Каратист клуба «Магма»";
  img.loading = "lazy";
  img.style.maxHeight = "240px";
  img.src = src
    ? (src.startsWith("http") ? src : publicUrl(src))
    : `data:image/svg+xml;charset=utf-8,${encodeURIComponent(KARATE_ART)}`;
  return img;
}

// Возвращает узел в обычный поток сетки: у DaisyUI .hero > * все дети в одной ячейке.
function place(node) {
  node.style.gridColumn = "auto";
  node.style.gridRow = "auto";
  return node;
}

// Герой: две колонки (текст и кнопки слева, фото или рисунок справа).
export function heroSection(page, options) {
  const opts = options || {};
  const box = el("section",
    "hero rounded-box border border-base-300 bg-base-100 shadow-sm");
  box.style.justifyItems = "stretch";
  box.style.alignItems = "center";
  box.style.gridAutoFlow = "row";
  if (opts.editable !== false) {
    box.dataset.editTable = "pages";
    box.dataset.editId = page && page.slug ? page.slug : "hero";
  }
  const parts = splitHero(page ? page.content_html : "");
  const info = el("div", "hero__info grid gap-3");
  info.style.minWidth = "0";
  place(info);
  info.append(el("span", "badge badge-primary badge-outline", "Клуб каратэ"));
  const title = (page && page.title) || FALLBACK_TITLE;
  info.append(el("h1", "hero__title text-3xl font-bold", title));
  const text = el("div", "hero__text");
  text.innerHTML = parts.html || `<p>${FALLBACK_TEXT}</p>`;
  const actions = el("div", "admin__row");
  const toSchedule = el("a", "btn btn-primary", "Смотреть расписание");
  toSchedule.href = "#schedule";
  const toArticles = el("a", "btn btn-outline", "Статьи клуба");
  toArticles.href = "#articles";
  actions.append(toSchedule, toArticles);
  info.append(text, actions);
  box.append(info, place(photoNode(parts.src)));
  return box;
}

function statCard(value, label) {
  const box = el("div", "stat");
  box.append(el("span", "stat__value", String(value)));
  box.append(el("span", "stat__label", label));
  return box;
}

function statsSection(numbers) {
  const box = el("section",
    "stats rounded-box border border-base-300 bg-base-100 p-1");
  box.append(statCard(numbers.gyms, "залов"));
  box.append(statCard(numbers.trainers, "тренеров"));
  box.append(statCard(numbers.articles, "статей в базе"));
  box.append(statCard(numbers.schedule, "занятий в расписании"));
  return box;
}

function plain(html) {
  const box = document.createElement("div");
  box.innerHTML = html || "";
  return (box.textContent || "").replace(/\s+/g, " ").trim();
}

function latestRows(rows) {
  const sorted = rows.slice().sort((left, right) => {
    const order = (Number(right.sort_order) || 0) - (Number(left.sort_order) || 0);
    return order || String(left.title || "").localeCompare(String(right.title || ""));
  });
  return sorted.slice(0, 3);
}

function articleCard(row) {
  const card = el("article", "card");
  card.append(el("span", "badge badge-primary badge-outline",
    row.category || "Статья"));
  const link = el("a", "panel__title", row.title || "Статья");
  link.href = "#articles";
  card.append(link);
  const teaser = plain(row.content_html).slice(0, 120);
  card.append(el("p", "muted", teaser ? `${teaser}…` : "Читать статью"));
  return card;
}

function latestSection(rows) {
  const box = el("section", "card");
  const head = el("div", "admin__row");
  head.append(el("h2", "panel__title", "Свежие статьи"));
  const more = el("a", "", "Все статьи →");
  more.href = "#articles";
  head.append(more);
  box.append(head);
  if (!rows.length) {
    box.append(el("p", "muted", "Статьи скоро появятся."));
    return box;
  }
  const grid = el("div", "grid gap-3 md:grid-cols-3");
  latestRows(rows).forEach((row) => grid.append(articleCard(row)));
  box.append(grid);
  return box;
}
async function counts() {
  const [gyms, articles, trainers, schedule] = await Promise.all([
    fetchGyms().catch(() => []),
    fetchArticles().catch(() => []),
    fetchPages("Тренеры").catch(() => []),
    fetchSchedule().catch(() => []),
  ]);
  return {
    gyms: gyms.length,
    articles: articles.length,
    trainers: trainers.length,
    schedule: schedule.length,
  };
}

function sidebarCard(state) {
  const card = el("section", "panel");
  card.append(el("h2", "panel__title", "Клуб «Магма»"));
  card.append(el("p", "muted", state.settings.city || "Красноярск"));
  card.append(el("p", "muted", state.settings.phone || "Телефон уточняется"));
  return card;
}

// Статистика клуба и «Свежие статьи»: один блок ниже верхней части Главной.
export function extrasSection(numbers, articles) {
  const wrap = el("div", "content");
  wrap.append(statsSection(numbers), latestSection(articles));
  return wrap;
}

export async function render({ view, sidebar, state }) {
  const [page, numbers, articles] = await Promise.all([
    fetchPage("hero").catch(() => null),
    counts(),
    fetchArticles().catch(() => []),
  ]);
  view.style.gridColumn = "";
  view.append(heroSection(page));
  view.append(extrasSection(numbers, articles));
  if (sidebar) {
    sidebar.hidden = false;
    sidebar.append(sidebarCard(state));
  }
}
// Общий редактор конструктора: окно правки, фото и сохранение (builder.js).
export const TABLES = {
  menu_items: { name: "Пункт меню", load: fetchMenu, columns: [
    ["title", "Название"], ["href", "Ссылка"],
    ["sort_order", "Порядок", "number"], ["is_visible", "Виден", "check"]] },
  gyms: { name: "Зал", load: fetchGyms, columns: [
    ["name", "Название"], ["address", "Адрес"], ["description", "Описание", "area"],
    ["photo_url", "Фото", "photo"], ["sort_order", "Порядок", "number"]] },
  schedule: { name: "Занятие", load: fetchSchedule, columns: [
    ["day_of_week", "День (1–7)", "number"], ["time_range", "Время"],
    ["group_name", "Группа"], ["trainer_name", "Тренер"],
    ["sort_order", "Порядок", "number"]] },
  articles: { name: "Статья", load: fetchArticles, columns: [
    ["title", "Заголовок"], ["category", "Раздел"],
    ["content_html", "Текст (HTML)", "area"], ["sort_order", "Порядок", "number"]] },
  pages: { name: "Страница", load: fetchPages, columns: [
    ["title", "Заголовок"], ["section", "Раздел"],
    ["content_html", "Текст (HTML)", "area"], ["photo", "Фото", "photo"]] },
};
function act(caption, onClick, modifier) {
  const node = el("button", modifier || "btn", caption);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}
function dialog(title, wide) {
  const box = el("dialog", wide ? "modal modal--wide" : "modal");
  const panel = el("div", "modal__panel");
  const head = el("div", "modal__head");
  const note = el("p", "modal__status");
  head.append(el("h2", "modal__title", title), act("Закрыть", () => box.close(), "modal__close"));
  panel.append(head);
  box.append(panel);
  document.body.append(box);
  box.addEventListener("click", (event) => { if (event.target === box) { box.close(); } });
  box.addEventListener("close", () => box.remove());
  box.showModal();
  return { box, panel, note };
}
function field(name, caption, type, value) {
  const wrap = el("label", "admin__field");
  wrap.append(el("span", "", type === "photo" ? "Фото" : caption));
  let node = document.createElement("input");
  if (type === "area") {
    node = document.createElement("textarea");
    node.className = "search__input";
    node.value = value || "";
  } else if (type === "photo") {
    node.type = "file";
    node.accept = "image/*";
  } else if (type === "check") {
    node.type = "checkbox";
    node.checked = value !== false;
  } else {
    node.className = "search__input";
    node.type = type === "number" ? "number" : "text";
    node.value = value === undefined || value === null ? "" : value;
  }
  node.name = name;
  wrap.append(node);
  return wrap;
}
function read(columns, fields) {
  const values = {};
  columns.forEach(([name, , type]) => {
    const wrap = fields[name];
    if (!wrap || type === "photo") { return; }
    const node = wrap.querySelector("input, textarea");
    if (type === "check") { values[name] = node.checked; }
    else { values[name] = type === "number" ? Number(node.value) || 0 : node.value; }
  });
  return values;
}
async function saveRow(table, row, fields, note, box) {
  const values = read(TABLES[table].columns, fields);
  const wrap = fields.photo || fields.photo_url;
  const file = wrap && wrap.querySelector("input[type=file]");
  const path = file && file.files.length ? await uploadMedia(file.files[0], table) : "";
  const url = path ? publicUrl(path) : "";
  if (table === "pages") {
    const html = values.content_html || "";
    if (url) {
      values.content_html = html.includes("<img")
        ? html.replace(/<img[^>]*>/, `<img src="${url}" alt="">`)
        : `<img src="${url}" alt="">${html}`;
    }
    await upsertPage(Object.assign({ slug: row.slug || `page-${Date.now()}` }, values));
  } else {
    if (url) { values.photo_url = url; }
    if (row.id) { await updateRow(table, row.id, values); }
    else { await insertRow(table, values); }
  }
  note.textContent = "Сохранено.";
  box.close();
  window.dispatchEvent(new Event("hashchange"));
}
export async function editRow(table, key) {
  const info = TABLES[table];
  const list = await info.load();
  const row = list.find((item) => String(item.id) === String(key)
    || String(item.slug) === String(key)) || {};
  const { box, panel, note } = dialog(`${info.name}: ${row.title || row.name || "новая"}`);
  const form = el("form", "modal__form");
  const fields = {};
  info.columns.forEach(([name, caption, type]) => {
    fields[name] = field(name, caption, type, row[name]);
    form.append(fields[name]);
  });
  const submit = el("button", "btn", row.id || row.slug ? "Сохранить" : "Добавить");
  submit.type = "submit";
  form.append(submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    saveRow(table, row, fields, note, box).catch((problem) => {
      note.textContent = problem.message;
    });
  });
  panel.append(form, note);
}
export async function openPages() {
  const { panel } = dialog("Страницы сайта", true);
  const host = el("div", "admin__body");
  panel.append(host);
  const mod = await import("./admin_pages.js");
  await mod.renderPages({}, host).catch((problem) => { host.textContent = problem.message; });
}

