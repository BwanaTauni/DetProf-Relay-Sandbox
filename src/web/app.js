// Запуск SPA: настройки клуба, внешние пункты меню, мобильное меню и роутер.

import { fetchSettings, fetchMenu, isConfigured } from "./db.js";
import { CLUB_FALLBACK } from "./config.js";
import { startAdmin } from "./admin.js";
import { start as startRouter } from "./router.js";

const state = { clubName: CLUB_FALLBACK, settings: {}, menu: [] };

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
  const box = byId("site-notice");
  if (!box) {
    return;
  }
  box.textContent = message;
  box.hidden = !message;
}

function applySettings(settings) {
  const name = settings.club_name || CLUB_FALLBACK;
  state.clubName = name;
  setText("club-name", name);
  setText("footer-city", settings.city);
  setText("footer-phone", settings.phone);
  const logo = byId("club-logo");
  if (logo && settings.logo_url) {
    logo.src = settings.logo_url;
    logo.hidden = false;
  }
}

function externalItems(items) {
  return items
    .filter((item) => item.is_visible !== false)
    .filter((item) => /^https?:\/\//i.test(item.href || ""))
    .sort((left, right) => (left.sort_order || 0) - (right.sort_order || 0));
}

function renderMenu(items) {
  const list = byId("menu-list");
  if (!list) {
    return;
  }
  list.textContent = "";
  externalItems(items).forEach((item) => {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.className = "nav__link";
    link.href = item.href;
    link.rel = "noopener";
    link.textContent = item.title || "Ссылка";
    li.append(link);
    list.append(li);
  });
}

function closeMenus() {
  const nav = byId("main-nav");
  const burger = byId("burger");
  const submenu = byId("club-submenu");
  const toggle = byId("club-toggle");
  if (nav && burger) {
    nav.classList.remove("nav--open");
    burger.setAttribute("aria-expanded", "false");
  }
  if (submenu && toggle) {
    submenu.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }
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
}

function setupDropdown() {
  const toggle = byId("club-toggle");
  const submenu = byId("club-submenu");
  if (!toggle || !submenu) {
    return;
  }
  toggle.addEventListener("click", () => {
    submenu.hidden = !submenu.hidden;
    toggle.setAttribute("aria-expanded", String(!submenu.hidden));
  });
  submenu.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      closeMenus();
    }
  });
}

async function loadData() {
  const [settings, menu] = await Promise.all([fetchSettings(), fetchMenu()]);
  state.settings = settings;
  state.menu = menu;
  applySettings(settings);
  renderMenu(menu);
}

async function bootstrap() {
  setupBurger();
  setupDropdown();
  startAdmin();
  window.addEventListener("hashchange", closeMenus);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeMenus();
    }
  });
  if (!isConfigured()) {
    showNotice("Заполните src/web/config.js: адрес проекта и публичный ключ.");
    await startRouter(state);
    return;
  }
  try {
    await loadData();
  } catch (error) {
    showNotice(`Данные клуба не загрузились: ${error.message}`);
  }
  await startRouter(state);
}

bootstrap();
