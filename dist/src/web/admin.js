// Доступ к конструктору: проверка администратора и включение плавающей панели.
// Вход открывается модальным окном (login.js); формы в подвале больше не нужны.

import { isConfigured, currentSession, isAdmin, onAuthChange } from "./db.js";
import { openLogin } from "./login.js";

const state = { email: "", allowed: false };
let builder = null;
let busy = false;

async function builderModule() {
  if (!builder) {
    builder = await import("./builder.js");
  }
  return builder;
}

async function showToolbar() {
  try {
    const mod = await builderModule();
    mod.enableBuilder(state.email);
  } catch (problem) {
    console.warn("Магма: конструктор не загрузился", problem);
  }
}

async function hideToolbar() {
  if (builder) {
    builder.disableBuilder();
  }
}

async function refresh() {
  if (busy) {
    return;
  }
  busy = true;
  try {
    if (!isConfigured()) {
      state.allowed = false;
      await hideToolbar();
      return;
    }
    const session = await currentSession();
    const email = (session && session.user && session.user.email) || "";
    state.email = email;
    state.allowed = email ? await isAdmin(email) : false;
  } catch (problem) {
    console.warn("Магма: проверка доступа", problem);
    state.allowed = false;
  } finally {
    busy = false;
  }
  if (state.allowed) {
    await showToolbar();
  } else {
    await hideToolbar();
  }
}

function route() {
  if (window.location.hash !== "#admin") {
    return;
  }
  refresh().then(() => {
    if (!state.allowed) {
      openLogin();
    }
  });
}

export function startAdmin() {
  window.addEventListener("hashchange", route);
  route();
  refresh();
  try {
    onAuthChange(() => refresh());
  } catch (problem) {
    console.warn("Магма: подписка на вход", problem);
  }
}
