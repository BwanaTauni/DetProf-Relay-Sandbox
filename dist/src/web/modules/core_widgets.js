// Ядро модульной системы «Магма»: реестр самоописываемых виджетов.
// Каждый виджет описывает себя: имя, подпись, декларативную схему настроек
// (показ/скрытие заголовка, цвет заголовка, фон блока и свои поля) и функцию
// рендера. Реестр строит упорядоченные блоки страницы из page_blocks.

import { withFallback } from "../seed.js";

const registry = new Map();

const COMMON_SETTINGS = [
  { key: "show_title", kind: "toggle", label: "Показывать заголовок" },
  { key: "title_color", kind: "color", label: "Цвет заголовка" },
  { key: "bg_tone", kind: "choice", label: "Фон блока", options: ["white", "slate-50"] },
];

export function registerWidget(definition) {
  const widget = {
    ...definition,
    schema: [...COMMON_SETTINGS, ...(definition.schema || [])],
  };
  registry.set(widget.name, widget);
  return widget;
}

export function getWidget(name) {
  return registry.get(name) || null;
}

export function widgetCatalog() {
  return [...registry.values()];
}

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

export function blockShell(block) {
  const section = el("section", "block");
  section.dataset.module = block.module || "rich_text";
  section.dataset.bgTone = block.bg_tone || "white";
  section.dataset.blockId = block.id || "";
  if (block.is_visible === false) { section.classList.add("block--hidden"); }
  if (block.show_title !== false && block.title) {
    const title = el("h2", "block__title", block.title);
    if (block.title_color) { title.style.color = block.title_color; }
    section.append(title);
  }
  return section;
}

function unknownWidget(block) {
  return el("p", "muted", `Модуль «${block.module}» ещё не подключён.`);
}

export function renderBlock(block, ctx) {
  const widget = getWidget(block.module);
  const shell = blockShell(block);
  try {
    shell.append(widget ? widget.render(block, ctx) : unknownWidget(block));
  } catch (problem) {
    console.warn(`Магма: блок «${block.module}» не отрисовался`, problem);
    shell.append(el("p", "muted", "Блок временно недоступен."));
  }
  return shell;
}

export function renderBlocks(blocks, ctx) {
  const main = document.createDocumentFragment();
  const sidebar = document.createDocumentFragment();
  const ordered = [...(blocks || [])]
    .sort((left, right) => (left.sort_order || 0) - (right.sort_order || 0));
  for (const block of ordered) {
    const target = block.slot === "sidebar" ? sidebar : main;
    target.append(renderBlock(block, ctx));
  }
  return { main, sidebar };
}

const SILHOUETTE = [
  '<svg viewBox="0 0 240 180" role="img" aria-label="Силуэт каратиста">',
  '<rect width="240" height="180" fill="#f0f9ff"/>',
  '<circle cx="120" cy="46" r="18" fill="#0369a1"/>',
  '<path d="M84 76 L120 62 L156 76 L150 132 L90 132 Z" fill="#0284c7"/>',
  '<rect x="86" y="112" width="68" height="12" fill="#0f172a"/>',
  '<path d="M90 132 L82 172 L102 172 L112 140 Z" fill="#0369a1"/>',
  '<path d="M150 132 L158 172 L138 172 L128 140 Z" fill="#0369a1"/>',
  "</svg>",
].join("");

function heroPhoto(settings, ctx) {
  const src = settings.image
    ? (ctx.publicUrl ? ctx.publicUrl(settings.image) : settings.image)
    : "";
  if (src) {
    const img = el("img", "hero__photo");
    img.src = src;
    img.alt = settings.image_alt || "Тренировка в клубе «Магма»";
    return img;
  }
  const frame = el("div", "hero__photo");
  frame.innerHTML = SILHOUETTE;
  return frame;
}

registerWidget({
  name: "hero",
  label: "Герой главной",
  schema: [
    { key: "badge", kind: "text", label: "Плашка" },
    { key: "subtitle", kind: "text", label: "Подзаголовок" },
    { key: "cta_text", kind: "text", label: "Текст кнопки" },
    { key: "cta_href", kind: "text", label: "Ссылка кнопки" },
    { key: "image", kind: "text", label: "Фото из медиатеки" },
    { key: "image_alt", kind: "text", label: "Подпись к фото" },
  ],
  render(block, ctx) {
    const settings = block.settings || {};
    const wrap = el("div", "hero");
    const copy = el("div", "hero__copy");
    if (settings.badge) { copy.append(el("p", "muted", settings.badge)); }
    const heading = block.title || (ctx.state && ctx.state.clubName) || "Магма";
    copy.append(el("h2", "hero__title", heading));
    if (settings.subtitle) { copy.append(el("p", "hero__text", settings.subtitle)); }
    const link = el("a", "btn btn-primary", settings.cta_text || "Записаться");
    link.href = settings.cta_href || "#home";
    copy.append(link);
    wrap.append(copy);
    wrap.append(heroPhoto(settings, ctx));
    return wrap;
  },
});

registerWidget({
  name: "stats",
  label: "Цифры клуба",
  schema: [{ key: "items", kind: "json", label: "Показатели [{value,label}]" }],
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

const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

function dayLabel(value) {
  const num = Number(value);
  if (Number.isInteger(num) && num >= 1 && num <= 7) { return DAYS[num - 1]; }
  return value == null ? "" : String(value);
}

function tableRow(values, tag) {
  const row = document.createElement("tr");
  for (const value of values) {
    row.append(el(tag, "", value == null ? "" : String(value)));
  }
  return row;
}

registerWidget({
  name: "schedule_table",
  label: "Расписание таблицей",
  schema: [],
  render(block, ctx) {
    const rows = withFallback("schedule", ctx.data && ctx.data.schedule);
    const wrap = el("div", "table-wrap");
    const table = el("table", "schedule");
    const head = el("thead");
    head.append(tableRow(["День", "Время", "Занятие", "Тренер", "Зал"], "th"));
    const body = el("tbody");
    for (const item of rows) {
      body.append(tableRow(
        [dayLabel(item.day_of_week), item.time, item.class_name, item.trainer, item.gym], "td"));
    }
    table.append(head, body);
    wrap.append(table);
    return wrap;
  },
});

registerWidget({
  name: "schedule_cards",
  label: "Ближайшие занятия карточками",
  schema: [{ key: "limit", kind: "number", label: "Сколько показывать" }],
  render(block, ctx) {
    const limit = Number((block.settings || {}).limit) || 5;
    const rows = withFallback("schedule", ctx.data && ctx.data.schedule).slice(0, limit);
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
