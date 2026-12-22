// Полный каталог модульных блоков Magma: типы, параметры, вывод, перестановка.
// Подключает редакторы контента (admin_content.js) к панели администратора.
import "./admin_content.js";

export const BLOCK_TYPES = {
  hero: {
    label: "Герой",
    moreLabel: "",
    fields: [
      { key: "kicker", label: "Надзаголовок" },
      { key: "title", label: "Заголовок" },
      { key: "lead", label: "Лид", kind: "textarea" }
    ],
    defaults: {
      kicker: "Клуб Magma",
      title: "Новый заголовок",
      lead: "Короткий лид раздела."
    }
  },
  text: {
    label: "Текст",
    moreLabel: "",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "body", label: "Текст", kind: "textarea" }
    ],
    defaults: { title: "Заголовок раздела", body: "Текст раздела." }
  },
  quote: {
    label: "Цитата",
    moreLabel: "",
    fields: [
      { key: "text", label: "Цитата", kind: "textarea" },
      { key: "cite", label: "Автор" }
    ],
    defaults: { text: "Текст цитаты.", cite: "Автор" }
  },
  article_list: {
    label: "Список статей",
    moreLabel: "все статьи →",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "limit", label: "Сколько показать (0 — все)", kind: "number" },
      { key: "moreHref", label: "Ссылка «ещё»" }
    ],
    defaults: { title: "Статьи", limit: 3, moreHref: "#/articles" }
  },
  club_grid: {
    label: "Список клубов",
    moreLabel: "все клубы →",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "limit", label: "Сколько показать (0 — все)", kind: "number" },
      { key: "moreHref", label: "Ссылка «ещё»" }
    ],
    defaults: { title: "Клубы", limit: 3, moreHref: "#/clubs" }
  },
  team_grid: {
    label: "Команда",
    moreLabel: "вся команда →",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "limit", label: "Сколько показать (0 — все)", kind: "number" },
      { key: "moreHref", label: "Ссылка «ещё»" }
    ],
    defaults: { title: "Команда", limit: 4, moreHref: "#/team" }
  },
  cta: {
    label: "Призыв",
    moreLabel: "",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "text", label: "Текст", kind: "textarea" },
      { key: "button", label: "Кнопка" }
    ],
    defaults: {
      title: "Вступить в Magma",
      text: "Заявка занимает минуту.",
      button: "Заполнить заявку"
    }
  },
  list: {
    label: "Список",
    moreLabel: "",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "items", label: "Пункты через «;»", kind: "textarea" }
    ],
    defaults: { title: "Разделы", items: "Первый пункт; Второй пункт" }
  },
  tags: {
    label: "Метки",
    moreLabel: "",
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "items", label: "Метки через «;»", kind: "textarea" }
    ],
    defaults: { title: "Теги", items: "новости; гайд; события" }
  }
};

const MONTHS = ["янв", "фев", "мар", "апр", "мая", "июн",
  "июл", "авг", "сен", "окт", "ноя", "дек"];

function escapeHtml(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatDate(iso) {
  const parts = String(iso || "").split("-");
  if (parts.length < 3) return String(iso || "");
  return Number(parts[2]) + " " + (MONTHS[Number(parts[1]) - 1] || "");
}

function ed(blockId, prop) {
  return ' data-block="' + escapeHtml(blockId) +
    '" data-prop="' + prop + '"';
}

function moreLink(props, type) {
  const href = props.moreHref;
  const label = (BLOCK_TYPES[type] || {}).moreLabel || "подробнее →";
  if (!href) return "";
  return '<a class="more" href="' + escapeHtml(href) + '">' +
    escapeHtml(label) + "</a>";
}

function splitItems(value) {
  return String(value || "").split(";").map((s) => s.trim())
    .filter(Boolean);
}

function renderHero(props, data, blockId) {
  return '<section class="block hero">' +
    '<p class="kicker"' + ed(blockId, "kicker") + ">" +
    escapeHtml(props.kicker || "") + "</p>" +
    "<h1" + ed(blockId, "title") + ">" + escapeHtml(props.title || "") +
    "</h1>" +
    '<p class="lead"' + ed(blockId, "lead") + ">" +
    escapeHtml(props.lead || "") + "</p></section>";
}

function renderText(props, data, blockId) {
  return '<section class="block text-block"><h2' + ed(blockId, "title") +
    ">" + escapeHtml(props.title || "") + "</h2><p" + ed(blockId, "body") +
    ">" + escapeHtml(props.body || "") + "</p></section>";
}

function renderQuote(props, data, blockId) {
  return '<blockquote class="quote"><span' + ed(blockId, "text") + ">" +
    escapeHtml(props.text || "") + "</span><cite" + ed(blockId, "cite") +
    ">" + escapeHtml(props.cite || "") + "</cite></blockquote>";
}

function renderArticleList(props, data, blockId) {
  const limit = Number(props.limit) || 0;
  let rows = data.articles || [];
  if (limit > 0) rows = rows.slice(0, limit);
  const items = rows.map((a) =>
    '<div class="art-row"><div class="date">' +
    escapeHtml(formatDate(a.date)) + "</div><div><h3>" +
    escapeHtml(a.title) + '<span class="tag">' + escapeHtml(a.tag) +
    "</span></h3><p>" + escapeHtml(a.lead) + "</p></div></div>"
  ).join("");
  const head = '<div class="sec-title"><h2' + ed(blockId, "title") + ">" +
    escapeHtml(props.title || "Статьи") + "</h2>" +
    moreLink(props, "article_list") + "</div>";
  return '<section class="block">' + head + items + "</section>";
}

function renderClubGrid(props, data, blockId) {
  const limit = Number(props.limit) || 0;
  let rows = data.clubs || [];
  if (limit > 0) rows = rows.slice(0, limit);
  const items = rows.map((c) =>
    '<div class="club-row"><span class="dot"></span><div class="grow">' +
    "<b>" + escapeHtml(c.name) + "</b><br><small>" +
    escapeHtml(c.schedule) + '</small></div><span class="count">' +
    escapeHtml(c.members) + " участников</span></div>"
  ).join("");
  const head = '<div class="sec-title"><h2' + ed(blockId, "title") + ">" +
    escapeHtml(props.title || "Клубы") + "</h2>" +
    moreLink(props, "club_grid") + "</div>";
  return '<section class="block">' + head + items + "</section>";
}

function renderTeamGrid(props, data, blockId) {
  const limit = Number(props.limit) || 0;
  let rows = data.team || [];
  if (limit > 0) rows = rows.slice(0, limit);
  const items = rows.map((t) =>
    '<div class="person"><span class="ava">' + escapeHtml(t.initials) +
    "</span><div><b>" + escapeHtml(t.name) + "</b><small>" +
    escapeHtml(t.role) + "</small></div></div>"
  ).join("");
  const head = '<div class="sec-title"><h2' + ed(blockId, "title") + ">" +
    escapeHtml(props.title || "Команда") + "</h2>" +
    moreLink(props, "team_grid") + "</div>";
  return '<section class="block">' + head +
    '<div class="people">' + items + "</div></section>";
}

function renderCta(props, data, blockId) {
  return '<section class="block"><div class="card"><h2' +
    ed(blockId, "title") + ">" + escapeHtml(props.title || "") +
    "</h2><p" + ed(blockId, "text") + ">" + escapeHtml(props.text || "") +
    '</p><button class="btn solid" type="button"' + ed(blockId, "button") +
    ">" + escapeHtml(props.button || "") + "</button></div></section>";
}

function renderList(props, data, blockId) {
  const items = splitItems(props.items).map((s, i) =>
    '<li><span class="num">' + String(i + 1).padStart(2, "0") +
    "</span><span>" + escapeHtml(s) + "</span></li>"
  ).join("");
  return '<section class="block"><div class="card"><h4' +
    ed(blockId, "title") + ">" + escapeHtml(props.title || "") +
    '</h4><ul class="list">' + items + "</ul></div></section>";
}

function renderTags(props, data, blockId) {
  const chips = splitItems(props.items).map((s) =>
    '<span class="chip">' + escapeHtml(s) + "</span>"
  ).join("");
  return '<section class="block"><div class="card"><h4' +
    ed(blockId, "title") + ">" + escapeHtml(props.title || "") +
    '</h4><div class="chips">' + chips + "</div></div></section>";
}

const RENDERERS = {
  hero: renderHero,
  text: renderText,
  quote: renderQuote,
  article_list: renderArticleList,
  club_grid: renderClubGrid,
  team_grid: renderTeamGrid,
  cta: renderCta,
  list: renderList,
  tags: renderTags
};

export function renderBlock(block, data) {
  const type = (block && block.type) || "text";
  const props = (block && block.props) || {};
  const render = RENDERERS[type] || renderText;
  return render(props, data || {}, block && block.id);
}

// Перестановка блоков в списке: from — откуда, to — куда (индекс вставки).
export function moveInArray(items, from, to) {
  const list = items.slice();
  const i = Math.max(0, Math.min(from, list.length - 1));
  let j = Math.max(0, Math.min(to, list.length));
  const moved = list.splice(i, 1)[0];
  if (j > i) j = j - 1;
  list.splice(j, 0, moved);
  return list;
}
