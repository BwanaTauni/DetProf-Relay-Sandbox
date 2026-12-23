// Публичные страницы Magma: роутинг по адресу и журнальная подача блоков.
// Маршруты: #home, #team, #clubs, #articles, #article/<id>; #admin — скрытый.
import { renderBlock } from "./blocks.js";
import {
  getDB,
  getPageBlocks,
  listArticles,
  listClubs,
  listTeam,
  getSettings,
  setSetting
} from "./db.js";
import {
  el,
  toast,
  pageShell,
  renderSidebar,
  markActiveNav,
  normalizeRoute,
  routeArgs
} from "./ui.js";

const PAGE_IDS = {
  home: "home", team: "team", clubs: "clubs",
  articles: "articles", article: "articles"
};

function esc(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Тело статьи — как HTML, но без скриптов и inline-событий.
function sanitizeHtml(html) {
  let out = String(html === undefined || html === null ? "" : html);
  out = out.replace(
    /<\s*(script|style|iframe|object|embed)\b[^>]*>[\s\S]*?(<\s*\/\s*\1\s*>|$)/gi,
    "");
  out = out.replace(/<\s*\/?\s*(script|style|iframe|object|embed)\b[^>]*>/gi, "");
  out = out.replace(/\son\w+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, "");
  out = out.replace(/(href|src)\s*=\s*(["'])\s*javascript:[\s\S]*?\2/gi,
    '$1="#"');
  return out;
}

function pageData() {
  return {
    articles: listArticles(),
    clubs: listClubs(),
    team: listTeam(),
    db: getDB()
  };
}

// ————— секции с реальными данными таблиц —————

function feedSection(list) {
  const rows = list.map((a) =>
    '<div class="art-row"><div class="date">' + esc(a.date) + "</div><div><h3>" +
    esc(a.title) + '<span class="tag">' + esc(a.tag) + "</span></h3><p>" +
    esc(a.lead) + "</p></div></div>"
  ).join("");
  return '<section class="block"><div class="sec-title"><h2>Статьи</h2></div>' +
    rows + "</section>";
}

function gymsSection(data) {
  const rows = data.clubs.map((c) =>
    '<div class="club-row"><span class="dot"></span><div class="grow"><b>' +
    esc(c.name) + "</b><br><small>" + esc(c.schedule || "") +
    '</small></div><span class="count">' + esc(c.members) +
    " участников</span></div>"
  ).join("");
  return '<section class="block"><div class="sec-title"><h2>Залы</h2></div>' +
    rows + "</section>";
}

function scheduleSection(data) {
  const rows = ((data.db && data.db.schedule) || []).map((s) =>
    "<tr><td>" + esc(s.day) + "</td><td>" + esc(s.time) + "</td><td>" +
    esc(s.lesson) + "</td><td>" + esc(s.coach) + "</td></tr>"
  ).join("");
  return '<section class="block"><div class="sec-title"><h2>Расписание</h2>' +
    "</div>" + '<table class="grid"><thead><tr><th>День</th><th>Время</th>' +
    "<th>Занятие</th><th>Тренер</th></tr></thead><tbody>" + rows +
    "</tbody></table></section>";
}

function teamSection(data) {
  const rows = data.team.map((t) =>
    '<div class="person"><span class="ava">' + esc(t.initials) +
    "</span><div><b>" + esc(t.name) + "</b><small>" + esc(t.role) +
    "</small></div></div>"
  ).join("");
  return '<section class="block"><div class="sec-title"><h2>Тренеры</h2></div>' +
    '<div class="people">' + rows + "</div></section>";
}

// ————— полный текст статьи (#article/<id>) —————

function renderArticleView(id, data) {
  const a = data.articles.find((r) => r.id === id);
  if (!a) {
    return '<section class="block"><p>Статья не найдена — ' +
      '<a href="#articles">к ленте</a></p></section>';
  }
  return '<article class="block"><div class="sec-title"><h2>' +
    esc(a.title) + "</h2></div>" +
    '<p class="topbar-hint">' + esc(a.date || "") +
    (a.tag ? " · " + esc(a.tag) : "") + "</p>" +
    '<p class="lead">' + esc(a.lead || "") + "</p>" +
    '<div class="art-body" data-edit-table="articles"' +
    ' data-edit-id="' + esc(a.id) + '" data-edit-key="body"' +
    ' data-edit-html="1">' + sanitizeHtml(a.body) + "</div>" +
    '<p><a class="more" href="#articles">← все статьи</a></p></article>';
}

function renderPage(route, args) {
  const pageId = PAGE_IDS[route] || "home";
  const data = pageData();
  const all = data.articles;
  if (route === "articles" && args.cat) {
    data.articles = all.filter((a) => a.tag === args.cat);
  }
  let content;
  if (route === "article") {
    content = renderArticleView(args.id, data);
  } else {
    const blocks = getPageBlocks(pageId);
    content = blocks.map((b) => renderBlock(b, data)).join("");
    if (route === "articles" && !blocks.some((b) => b.type === "article_list")) {
      content += feedSection(data.articles);
    }
    if (route === "clubs") {
      if (!blocks.some((b) => b.type === "club_grid")) content += gymsSection(data);
      content += scheduleSection(data);
    }
    if (route === "team" && !blocks.some((b) => b.type === "team_grid")) {
      content += teamSection(data);
    }
  }
  const side = renderSidebar(route, Object.assign({}, data, {
    articles: all
  }), args.cat);
  return { html: pageShell(content, side), list: data.articles };
}

// Клик по статье в ленте открывает полный текст этой статьи.
function bindArticleRows(view, list) {
  for (const sec of view.querySelectorAll("section.block")) {
    const rows = sec.querySelectorAll(".art-row");
    for (let i = 0; i < rows.length; i++) {
      const a = list[i];
      if (!a) continue;
      rows[i].style.cursor = "pointer";
      rows[i].addEventListener("click", () => {
        window.location.hash = "#article/" + a.id;
      });
    }
  }
}

function applyAccent(color) {
  if (!color) return;
  document.documentElement.style.setProperty("--accent", color);
  for (const btn of document.querySelectorAll("[data-accent]")) {
    btn.classList.toggle("active", btn.getAttribute("data-accent") === color);
  }
}

function bindSwatches() {
  for (const btn of document.querySelectorAll("[data-accent]")) {
    btn.addEventListener("click", () => {
      const color = btn.getAttribute("data-accent");
      applyAccent(color);
      setSetting("accent", color);
    });
  }
}

// Скрытая админка: admin.js монтирует панель Table Editor (имя или default).
function mountAdminRoute(view) {
  import("./admin.js")
    .then((mod) => {
      const mount = (mod && (mod.mountAdmin || mod.default)) || null;
      if (typeof mount !== "function") {
        throw new Error("admin.js: нет mountAdmin(view)");
      }
      mount(view);
    })
    .catch((e) => {
      console.error("admin.js:", e);
      const msg = String((e && e.message) || e).replace(/</g, "&lt;");
      view.innerHTML = '<div class="login-wrap"><div class="login-card">' +
        "<h1>#admin</h1>" +
        '<p class="err">Ошибка загрузки админки: ' + msg + "</p>" +
        '<p><a href="#home">← вернуться на сайт</a></p>' +
        "</div></div>";
    });
}

function render() {
  const view = document.getElementById("view");
  if (!view) return;
  const route = normalizeRoute(window.location.hash);
  const args = routeArgs(window.location.hash);
  document.body.classList.toggle("admin-mode", route === "admin");
  markActiveNav(route === "article" ? "articles" : route);
  document.body.dataset.route = route;
  if (route === "admin") {
    mountAdminRoute(view);
    return;
  }
  const page = renderPage(route, args);
  view.innerHTML = page.html;
  bindArticleRows(view, page.list);
}

function init() {
  applyAccent(getSettings().accent);
  bindSwatches();
  window.addEventListener("hashchange", render);
  render();
}

init();
