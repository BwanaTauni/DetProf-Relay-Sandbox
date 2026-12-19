// Запуск сайта: настройки клуба, меню, мобильное меню и разделы страницы.
// Разделы подключаются по мере готовности: если файла ещё нет, страница
// продолжает работать, а в консоль уходит предупреждение.

import { fetchSettings, fetchMenu, isConfigured } from "./db.js";
import { CLUB_FALLBACK } from "./config.js";
import { startAdmin } from "./admin.js";

const SECTIONS = [
  ["шапка", "./header.js", "renderHeader"],
  ["залы", "./gyms.js", "renderGyms"],
  ["расписание", "./schedule.js", "renderSchedule"],
  ["библиотека", "./articles.js", "renderArticles"],
];

const state = {
  settings: {},
  menu: [],
  gyms: [],
  schedule: [],
  articles: [],
};

function byId(id) {
  return document.getElementById(id);
}

function setText(id, value) {
  const node = byId(id);
  if (node && value) {
    node.textContent = value;
  }
}

function showNotice(message) {
  let box = byId("site-notice");
  if (!box) {
    box = document.createElement("p");
    box.id = "site-notice";
    box.className = "notice";
    document.body.prepend(box);
  }
  box.textContent = message;
  box.hidden = !message;
}

function applySettings(settings) {
  const name = settings.club_name || CLUB_FALLBACK;
  document.title = `${name} — спортивный клуб`;
  setText("club-name", name);
  setText("club-city", settings.city);
  setText("footer-city", settings.city);
  setText("footer-phone", settings.phone);
  const logo = byId("club-logo");
  if (logo && settings.logo_url) {
    logo.src = settings.logo_url;
    logo.hidden = false;
  }
}

function renderMenu(items) {
  const list = byId("menu-list");
  if (!list) {
    return;
  }
  const visible = items
    .filter((item) => item.is_visible !== false)
    .sort((left, right) => (left.sort_order || 0) - (right.sort_order || 0));
  list.textContent = "";
  visible.forEach((item) => {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.className = "nav__link";
    link.href = item.href || "#";
    link.textContent = item.title || "Раздел";
    li.append(link);
    list.append(li);
  });
}

function setupBurger() {
  const burger = byId("burger");
  const nav = byId("main-nav");
  if (!burger || !nav) {
    return;
  }
  burger.addEventListener("click", () => {
    const open = nav.classList.toggle("nav--open");
    burger.setAttribute("aria-expanded", String(open));
  });
  nav.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      nav.classList.remove("nav--open");
      burger.setAttribute("aria-expanded", "false");
    }
  });
}

async function mountSections() {
  for (const [name, path, entry] of SECTIONS) {
    try {
      const module = await import(path);
      await module[entry](state);
    } catch (error) {
      console.warn(`Магма: раздел «${name}» пока не подключён`, error);
    }
  }
}

async function loadData() {
  const [settings, menu] = await Promise.all([fetchSettings(), fetchMenu()]);
  state.settings = settings;
  state.menu = menu;
  applySettings(settings);
  renderMenu(menu);
}

async function start() {
  setupBurger();
  startAdmin();
  if (!isConfigured()) {
    showNotice("Заполните src/web/config.js: адрес проекта и публичный ключ.");
    return;
  }
  try {
    await loadData();
  } catch (error) {
    showNotice(`Данные клуба не загрузились: ${error.message}`);
  }
  await mountSections();
}

start();
