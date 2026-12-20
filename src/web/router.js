// Плавный hash-роутер SPA: строит новый вид в DocumentFragment и меняет
// содержимое одним шагом — старый вид держится на экране, пока новый не готов.
// Блоки страниц рисуют модули-виджеты из реестра core_widgets.

import {
  fetchPageBlocks, fetchGyms, fetchSchedule, fetchArticles, publicUrl,
} from "./db.js";
import { renderBlocks } from "./modules/core_widgets.js";
import { SEED_BLOCKS, withFallback } from "./seed.js";

const TITLES = {
  home: "Главная",
  club: "Клуб",
  schedule: "Расписание",
  trainers: "Тренеры",
  articles: "Статьи",
};

const ADMIN_ROUTE = "admin";

export function parseRoute(hash) {
  const raw = String(hash || "#home").replace(/^#/, "");
  const parts = raw.split("/");
  const name = parts[0] || "home";
  if (name === ADMIN_ROUTE) {
    return { name: null, param: "" };
  }
  return { name: TITLES[name] ? name : "home", param: parts[1] || "" };
}

function markActive(name) {
  document.querySelectorAll(".nav__link").forEach((link) => {
    const href = (link.getAttribute("href") || "").replace(/^#/, "");
    const target = href.split("/")[0];
    link.classList.toggle("nav__link--active", Boolean(name) && target === name);
  });
}

function notice(message) {
  const box = document.getElementById("site-notice");
  if (!box) { return; }
  box.textContent = message;
  box.hidden = !message;
}

function fade(view) {
  view.classList.remove("view--enter");
  void view.offsetWidth;
  view.classList.add("view--enter");
}

function swap(container, fragment) {
  container.replaceChildren(fragment);
}

function failureView(title, problem) {
  console.warn(`Магма: раздел «${title}» не отрисовался`, problem);
  const frag = document.createDocumentFragment();
  const box = document.createElement("section");
  box.className = "card";
  const heading = document.createElement("h2");
  heading.className = "page-title";
  heading.textContent = title;
  const text = document.createElement("p");
  text.className = "muted";
  text.textContent = "Раздел временно недоступен.";
  box.append(heading, text);
  frag.append(box);
  return frag;
}

async function loadContext(state) {
  const [gyms, schedule, articles] = await Promise.all([
    fetchGyms().catch(() => []),
    fetchSchedule().catch(() => []),
    fetchArticles().catch(() => []),
  ]);
  return {
    publicUrl: publicUrl,
    state: state,
    data: {
      gyms: gyms,
      schedule: schedule,
      articles: articles,
      trainers: withFallback("trainers", []),
    },
  };
}

async function loadBlocks(name) {
  const rows = await fetchPageBlocks(name).catch(() => []);
  if (rows.length) { return rows; }
  return SEED_BLOCKS.filter((block) => block.page_id === `page-${name}`);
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
    const pair = await Promise.all([loadBlocks(route.name), loadContext(state)]);
    const rendered = renderBlocks(pair[0], pair[1]);
    swap(view, rendered.main);
    if (sidebar) { swap(sidebar, rendered.sidebar); }
    notice("");
    fade(view);
  } catch (error) {
    swap(view, failureView(TITLES[route.name], error));
    if (sidebar) { swap(sidebar, document.createDocumentFragment()); }
    notice(`Раздел «${TITLES[route.name]}» не загрузился: ${error.message}`);
  }
  window.scrollTo({ top: 0, behavior: "auto" });
}

export function start(state) {
  window.addEventListener("hashchange", () => {
    render(window.location.hash, state);
  });
  return render(window.location.hash, state);
}
