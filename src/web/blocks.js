// Реестр блоков Magma и их вывод на публичных страницах.
// Модуль чистый: данные приходят аргументами, ничего не хранит.

export const BLOCK_TYPES = {
  hero: {
    label: "Герой",
    moreLabel: "",
    fields: [
      { key: "kicker", label: "Надзаголовок" },
      { key: "title", label: "Заголовок" },
      { key: "lead", label: "Лид" }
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
      { key: "body", label: "Текст" }
    ],
    defaults: { title: "Заголовок раздела", body: "Текст раздела." }
  },
  quote: {
    label: "Цитата",
    moreLabel: "",
    fields: [
      { key: "text", label: "Цитата" },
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
      { key: "text", label: "Текст" },
      { key: "button", label: "Кнопка" }
    ],
    defaults: {
      title: "Вступить в Magma",
      text: "Заявка занимает минуту.",
      button: "Заполнить заявку"
    }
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
  const month = MONTHS[Number(parts[1]) - 1] || "";
  return Number(parts[2]) + " " + month;
}

// Разметка для правки «On-Air»: блок и поле, которые правятся на месте.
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

function secTitle(props, type) {
  return '<div class="sec-title"><h2' + ed(type.blockId, "title") + ">" +
    escapeHtml(props.title || "") + "</h2>" + moreLink(props, type.name) +
    "</div>";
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

const RENDERERS = {
  hero: renderHero,
  text: renderText,
  quote: renderQuote,
  article_list: renderArticleList,
  club_grid: renderClubGrid,
  team_grid: renderTeamGrid,
  cta: renderCta
};

export function renderBlock(block, data) {
  const type = (block && block.type) || "text";
  const props = (block && block.props) || {};
  const render = RENDERERS[type] || renderText;
  return render(props, data || {}, block && block.id);
}
