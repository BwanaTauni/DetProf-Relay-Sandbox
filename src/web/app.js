// Публичные страницы Magma: роутинг по адресу и журнальная подача блоков.
// Маршруты: #home, #team, #clubs, #articles; #admin — скрытый (без кнопки).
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
  normalizeRoute
} from "./ui.js";

const PAGE_IDS = { home: "home", team: "team", clubs: "clubs", articles: "articles" };

function pageData() {
  return {
    articles: listArticles(),
    clubs: listClubs(),
    team: listTeam(),
    db: getDB()
  };
}

function renderPage(route) {
  const pageId = PAGE_IDS[route] || "home";
  const data = pageData();
  const blocks = getPageBlocks(pageId);
  const content = blocks.map((b) => renderBlock(b, data)).join("");
  return pageShell(content, renderSidebar(route, data));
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
  document.body.classList.toggle("admin-mode", route === "admin");
  markActiveNav(route);
  if (route === "admin") {
    mountAdminRoute(view);
    return;
  }
  view.innerHTML = renderPage(route);
}

function init() {
  applyAccent(getSettings().accent);
  bindSwatches();
  window.addEventListener("hashchange", render);
  render();
}

init();
