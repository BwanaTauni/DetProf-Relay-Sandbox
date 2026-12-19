// Админка: одна кнопка «Управление» в шапке и чистое окно с вкладками.
// Плавающая панель и ручки перетаскивания убраны; данные идут через db.js.

import { signOut } from "./db.js";
import { render as renderArticles } from "./admin_articles.js";
import { render as renderData } from "./admin_data.js";
import { render as renderSettings } from "./admin_settings.js";
import { renderPages } from "./admin_pages.js";

const TABS = [
  ["articles", "Статьи", (host) => renderArticles(host)],
  ["schedule", "Расписание", (host) => renderData("schedule", host)],
  ["gyms", "Залы", (host) => renderData("gyms", host)],
  ["pages", "Страницы клуба", (host) => renderPages({}, host)],
  ["settings", "Настройки", (host) => renderSettings(host)],
];

const state = { tab: "articles", email: "" };

function byId(id) {
  return document.getElementById(id);
}

function say(text, isError) {
  const box = byId("admin-status");
  if (!box) { return; }
  box.textContent = text;
  box.className = isError ? "admin__error" : "admin__hint";
}

function currentTab() {
  return TABS.find(([key]) => key === state.tab) || TABS[0];
}

function drawTabs() {
  const host = byId("admin-tabs");
  if (!host) { return; }
  host.querySelectorAll("[data-tab]").forEach((node) => {
    const active = node.dataset.tab === state.tab;
    node.classList.toggle("tab-active", active);
    node.setAttribute("aria-selected", String(active));
  });
}

async function drawPanel() {
  const host = byId("admin-panel");
  if (!host) { return; }
  host.textContent = "";
  drawTabs();
  say(state.email ? `Администратор: ${state.email}` : "");
  try {
    await currentTab()[2](host);
  } catch (problem) {
    host.textContent = "";
    say(problem.message, true);
  }
}

function pickTab(key) {
  state.tab = key;
  drawPanel();
}

function wireTabs() {
  const host = byId("admin-tabs");
  if (!host || host.dataset.wired) { return; }
  host.dataset.wired = "1";
  host.addEventListener("click", (event) => {
    const node = event.target.closest("[data-tab]");
    if (node) { pickTab(node.dataset.tab); }
  });
}

function wireSignOut() {
  const node = byId("admin-signout");
  if (!node || node.dataset.wired) { return; }
  node.dataset.wired = "1";
  node.addEventListener("click", async () => {
    try {
      await signOut();
    } catch (problem) {
      say(problem.message, true);
    }
    disableBuilder();
  });
}

function openModal() {
  const dialog = byId("admin-modal");
  if (!dialog) { return; }
  wireTabs();
  wireSignOut();
  if (typeof dialog.showModal === "function") { dialog.showModal(); }
  drawPanel();
}

function wireButton() {
  const button = byId("admin-open");
  if (!button || button.dataset.wired) { return; }
  button.dataset.wired = "1";
  button.addEventListener("click", openModal);
}

export function enableBuilder(email) {
  state.email = email || "";
  wireButton();
  const button = byId("admin-open");
  const login = byId("login-button");
  if (button) { button.hidden = false; }
  if (login) { login.hidden = true; }
}

export function disableBuilder() {
  const dialog = byId("admin-modal");
  if (dialog && dialog.open) { dialog.close(); }
  const button = byId("admin-open");
  const login = byId("login-button");
  if (button) { button.hidden = true; }
  if (login) { login.hidden = false; }
  const panel = byId("admin-panel");
  if (panel) { panel.textContent = ""; }
  state.email = "";
  say("");
}
