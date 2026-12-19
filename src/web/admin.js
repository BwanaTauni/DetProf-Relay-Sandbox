// Админка: открытие по адресу #admin, вход и вкладки редактирования.
// Режим правки включается только если почта пользователя есть в таблице admins.

import {
  isConfigured,
  isAdmin,
  currentSession,
  signInWithGoogle,
  signInWithPassword,
  signOut,
} from "./db.js";

const PANELS = [
  ["Настройки", "./admin_settings.js", "renderSettings"],
  ["Меню", "./admin_menu.js", "renderMenuAdmin"],
  ["Залы", "./admin_gyms.js", "renderGymsAdmin"],
  ["Расписание", "./admin_schedule.js", "renderScheduleAdmin"],
  ["Статьи", "./admin_articles.js", "renderArticlesAdmin"],
  ["Страницы", "./admin_pages.js", "renderPages"],
];

const state = { session: null, email: "", allowed: false, panel: 0 };

function root() {
  return document.getElementById("admin-root");
}

function clear(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

function line(text, className) {
  const node = document.createElement("p");
  node.className = className || "admin__hint";
  node.textContent = text;
  return node;
}

function button(label, onClick, modifier) {
  const node = document.createElement("button");
  node.type = "button";
  node.className = modifier || "btn";
  node.textContent = label;
  node.addEventListener("click", onClick);
  return node;
}

function field(type, placeholder) {
  const node = document.createElement("input");
  node.type = type;
  node.required = true;
  node.placeholder = placeholder;
  node.className = "search__input";
  return node;
}

function renderLogin(box) {
  const error = line("", "admin__error");
  const email = field("email", "Почта");
  const password = field("password", "Пароль");
  const form = document.createElement("form");
  form.className = "admin__form";
  const submit = document.createElement("button");
  submit.type = "submit";
  submit.className = "btn btn--wide";
  submit.textContent = "Войти по паролю";
  form.append(email, password, submit, error);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    try {
      await signInWithPassword(email.value.trim(), password.value);
      await open();
    } catch (problem) {
      error.textContent = problem.message;
    }
  });
  const google = button("Войти через Google", async () => {
    try {
      await signInWithGoogle();
    } catch (problem) {
      error.textContent = problem.message;
    }
  }, "btn btn--wide");
  box.append(line("Вход для администратора клуба", "admin__title"));
  box.append(google);
  box.append(form);
}

async function mountPanel(body) {
  clear(body);
  const [label, path, entry] = PANELS[state.panel];
  try {
    const module = await import(path);
    await module[entry](state, body);
  } catch (error) {
    body.append(line(`Раздел «${label}» ещё в работе.`));
    console.warn("Магма: админка", error);
  }
}

async function renderPanel(box) {
  box.append(line("Редактирование сайта", "admin__title"));
  box.append(line(`Вы вошли как ${state.email}`, "admin__hint"));
  const tabs = document.createElement("div");
  tabs.className = "chips";
  PANELS.forEach(([label], index) => {
    const modifier = state.panel === index ? "chip chip--active" : "chip";
    tabs.append(button(label, () => {
      state.panel = index;
      open();
    }, modifier));
  });
  const body = document.createElement("div");
  body.className = "admin__body";
  box.append(tabs, body);
  box.append(button("Выйти", async () => {
    await signOut();
    state.session = null;
    state.email = "";
    state.allowed = false;
    open();
  }, "btn btn--ghost"));
  await mountPanel(body);
}

async function open() {
  const box = root();
  if (!box) {
    return;
  }
  box.hidden = false;
  clear(box);
  if (!isConfigured()) {
    box.append(line("Сначала заполните src/web/config.js."));
    return;
  }
  box.append(line("Проверяем доступ…"));
  try {
    const session = await currentSession();
    const email = (session && session.user && session.user.email) || "";
    state.session = session;
    state.email = email;
    state.allowed = email ? await isAdmin(email) : false;
  } catch (problem) {
    clear(box);
    box.append(line(`Проверка доступа не удалась: ${problem.message}`, "admin__error"));
    return;
  }
  clear(box);
  if (state.allowed) {
    await renderPanel(box);
  } else {
    renderLogin(box);
  }
}

function route() {
  const box = root();
  if (!box) {
    return;
  }
  if (window.location.hash === "#admin") {
    open();
  } else {
    box.hidden = true;
    clear(box);
  }
}

export function startAdmin() {
  window.addEventListener("hashchange", route);
  route();
}
