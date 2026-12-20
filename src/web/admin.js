// Оркестратор модальной админки «Управление сайтом»: доступ, вкладки и статус.
// Вкладки: Статьи (Quill), Залы и расписание, Настройки клуба, Блоки.

import { isConfigured, currentSession, isAdmin, signOut, onAuthChange } from "./db.js";
import { openLogin } from "./auth.js";
import { renderBlocksTab } from "./admin_blocks.js";
import { renderArticlesTab, renderGymsScheduleTab, renderSettingsTab } from "./admin_editors.js";
import { ADMIN_HASH } from "./config.js";

const TABS = [
  { key: "articles", label: "Статьи (Quill)", render: renderArticlesTab },
  { key: "gyms", label: "Залы и расписание", render: renderGymsScheduleTab },
  { key: "settings", label: "Настройки клуба", render: renderSettingsTab },
  { key: "blocks", label: "Блоки", render: renderBlocksTab },
];

const state = { email: "", allowed: false, active: "articles" };

function byId(id) {
  return document.getElementById(id);
}

function dialog() {
  return byId("admin-modal");
}

function setStatus(message) {
  const box = byId("admin-status");
  if (box) {
    box.textContent = message;
  }
}

function tabButtons() {
  return [...document.querySelectorAll("#admin-tabs [data-tab]")];
}

function wireTabs() {
  tabButtons().forEach((btn) => {
    const key = btn.getAttribute("data-tab");
    const tab = TABS.find((item) => item.key === key);
    if (!tab) {
      btn.hidden = true;
      return;
    }
    btn.textContent = tab.label;
    btn.addEventListener("click", () => showTab(key));
  });
}

async function showTab(key) {
  const tab = TABS.find((item) => item.key === key) || TABS[0];
  state.active = tab.key;
  tabButtons().forEach((btn) => {
    const active = btn.getAttribute("data-tab") === tab.key;
    btn.classList.toggle("tab-active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  const panel = byId("admin-panel");
  if (!panel) {
    return;
  }
  panel.textContent = "";
  setStatus("");
  try {
    await tab.render(panel, setStatus);
  } catch (error) {
    setStatus(`Вкладка не открылась: ${error.message}`);
  }
}

function openAdmin() {
  const box = dialog();
  if (!box) {
    return;
  }
  if (!box.open) {
    box.showModal();
  }
  showTab(state.active);
}

function closeAdmin() {
  const box = dialog();
  if (box && box.open) {
    box.close();
  }
}

async function sessionAllowed() {
  const session = await currentSession();
  const email = (session && session.user && session.user.email) || "";
  state.email = email;
  return email ? await isAdmin(email) : false;
}

async function refresh() {
  try {
    state.allowed = isConfigured() ? await sessionAllowed() : false;
  } catch (error) {
    state.allowed = false;
    console.warn("Магма: проверка доступа", error);
  }
  const opener = byId("admin-open");
  if (opener) {
    opener.hidden = !state.allowed;
  }
  if (!state.allowed) {
    closeAdmin();
  }
}

function route() {
  if (window.location.hash !== ADMIN_HASH) {
    return;
  }
  refresh().then(() => {
    if (state.allowed) {
      openAdmin();
    } else {
      openLogin();
    }
  });
}

export function startAdmin() {
  wireTabs();
  const opener = byId("admin-open");
  if (opener) {
    opener.addEventListener("click", async () => {
      await refresh();
      if (state.allowed) {
        openAdmin();
      } else {
        openLogin();
      }
    });
  }
  const signout = byId("admin-signout");
  if (signout) {
    signout.addEventListener("click", async () => {
      await signOut();
      closeAdmin();
      await refresh();
    });
  }
  window.addEventListener("hashchange", route);
  try {
    onAuthChange(() => {
      refresh();
      route();
    });
  } catch (error) {
    console.warn("Магма: подписка на вход", error);
  }
  route();
  refresh();
}
