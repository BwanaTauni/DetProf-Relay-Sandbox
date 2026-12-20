// Hash-роутер SPA: маршрут -> блоки страницы или вид, активная ссылка, заголовок.

import {
  fetchPageBlocks, fetchSettings, fetchMenu, fetchGyms, fetchSchedule,
  fetchArticles, fetchPages, fetchPage,
} from "./db.js";

const VIEWS = {
  home: "./views/home.js",
  club: "./views/club.js",
  schedule: "./views/schedule.js",
  trainers: "./views/trainers.js",
  articles: "./views/articles.js",
};

const TITLES = {
  home: "Главная",
  club: "Клуб",
  schedule: "Расписание",
  trainers: "Тренеры",
  articles: "Статьи",
};

const ADMIN_ROUTE = "admin";
let errorShown = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function clear(node) {
  if (node) { node.textContent = ""; }
}

export function parseRoute(hash) {
  const raw = String(hash || "#home").replace(/^#/, "");
  const parts = raw.split("/");
  const name = parts[0] || "home";
  if (name === ADMIN_ROUTE) {
    return { name: null, param: "" };
  }
  return { name: VIEWS[name] ? name : "home", param: parts[1] || "" };
}

function markActive(name) {
  document.querySelectorAll(".nav__link").forEach((link) => {
    const href = (link.getAttribute("href") || "").replace(/^#/, "");
    const target = href.split("/")[0];
    link.classList.toggle("nav__link--active", Boolean(name) && target === name);
  });
}

function placeholder(text) {
  const box = el("section", "card");
  box.append(el("h2", "page-title", text));
  box.append(el("p", "muted", "Раздел временно недоступен."));
  return box;
}

function notice(message) {
  const box = document.getElementById("site-notice");
  if (!box) { return; }
  box.textContent = message;
  box.hidden = !message;
  errorShown = Boolean(message);
}

function fade(view) {
  view.classList.remove("view--enter");
  void view.offsetWidth;
  view.classList.add("view--enter");
}

async function warmRoute(name) {
  const jobs = [fetchSettings(), fetchMenu()];
  if (name === "home") {
    jobs.push(fetchPage("hero"), fetchGyms(), fetchArticles(), fetchPages("Тренеры"));
  }
  if (name === "schedule") { jobs.push(fetchSchedule(), fetchGyms()); }
  if (name === "articles") { jobs.push(fetchArticles()); }
  if (name === "club") { jobs.push(fetchPages("Клуб")); }
  if (name === "trainers") { jobs.push(fetchPages("Тренеры")); }
  await Promise.all(jobs.map((job) => job.catch(() => null)));
}

async function renderBlocks(view, sidebar, route, state) {
  const list = await fetchPageBlocks(route);
  if (!list.length) { return false; }
  const blocks = await import("./blocks.js");
  const data = await blocks.loadRouteData(route);
  blocks.renderBlocks(view, sidebar, list, {
    state: state,
    data: data,
    builder: document.body.classList.contains("builder-on"),
  });
  return true;
}
export async function render(hash, state) {
  const route = parseRoute(hash);
  if (!route.name) { return; }
  const view = document.getElementById("view");
  const sidebar = document.getElementById("sidebar");
  if (!view) { return; }
  markActive(route.name);
  document.title = `${TITLES[route.name]} — ${state.clubName}`;
  try {
    await warmRoute(route.name);
    if (!(await renderBlocks(view, sidebar, route.name, state))) {
      clear(view);
      clear(sidebar);
      delete view.dataset.dragGroup;
      const module = await import(VIEWS[route.name]);
      await module.render({ view, sidebar, param: route.param, state });
    }
    if (errorShown) { notice(""); }
    fade(view);
  } catch (error) {
    clear(view);
    clear(sidebar);
    view.append(placeholder(TITLES[route.name]));
    notice(`Раздел «${TITLES[route.name]}» не загрузился: ${error.message}`);
    console.warn(`Магма: вид «${route.name}» не загрузился`, error);
  }
  window.scrollTo({ top: 0, behavior: "auto" });
}

export function start(state) {
  window.addEventListener("hashchange", () => {
    render(window.location.hash, state);
  });
  return render(window.location.hash, state);
}

