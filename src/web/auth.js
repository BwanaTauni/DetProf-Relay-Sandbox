// Авторизация в клуб «Магма»: непрозрачное модальное окно (DaisyUI dialog) для
// входа через Google, входа по почте/паролю, сброса пароля и смены пароля.
// Каждое окно — solid white modal-box с тёмным backdrop, без прозрачных
// летящих текстов.

import {
  currentSession,
  isAdmin,
  signInWithGoogle,
  signInWithPassword,
  signOut,
  getClient,
} from "./db.js";

let dialog = null;
let recovery = false;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function btn(caption, onClick, cls) {
  const node = el("button", cls || "btn", caption);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function field(caption, input) {
  const wrap = el("label", "modal__field");
  wrap.append(el("span", "", caption), input);
  return wrap;
}

function textInput(name, type) {
  const node = el("input");
  node.name = name;
  node.type = type || "text";
  node.required = true;
  return node;
}

function ensureDialog() {
  if (dialog) { return dialog; }
  dialog = el("dialog", "modal");
  dialog.id = "auth-dialog";
  dialog.setAttribute("aria-label", "Вход в клуб");
  const box = el("div", "modal-box bg-white shadow-2xl border border-slate-200");
  box.style.maxWidth = "420px";
  box.id = "auth-panel";
  dialog.append(box);
  document.body.append(dialog);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) { close(); }
  });
  getClient().auth.onAuthStateChange((event) => {
    if (event === "PASSWORD_RECOVERY") { recovery = true; }
    if (dialog.open) { show(); }
  });
  return dialog;
}

function close() {
  if (dialog) { dialog.close(); }
}

async function google(note) {
  try {
    await signInWithGoogle();
  } catch (problem) {
    note.textContent = problem.message;
  }
}

function passwordForm(note) {
  const email = textInput("email", "email");
  const password = textInput("password", "password");
  const submit = el("button", "btn btn-primary btn-block", "Войти");
  submit.type = "submit";
  const box = el("form", "modal__form");
  box.append(field("Почта", email), field("Пароль", password), submit);
  box.addEventListener("submit", async (event) => {
    event.preventDefault();
    note.textContent = "";
    try {
      await signInWithPassword(email.value.trim(), password.value);
    } catch (problem) {
      note.textContent = problem.message;
    }
  });
  return box;
}

function resetForm(note) {
  const email = textInput("email", "email");
  const submit = el("button", "btn btn-primary btn-block", "Отправить письмо");
  submit.type = "submit";
  const box = el("form", "modal__form");
  box.append(field("Почта", email), submit);
  box.addEventListener("submit", async (event) => {
    event.preventDefault();
    note.textContent = "";
    const redirectTo = window.location.origin + window.location.pathname;
    const { error } = await getClient().auth
      .resetPasswordForEmail(email.value.trim(), { redirectTo });
    note.textContent = error
      ? error.message
      : "Письмо отправлено. Проверьте почту и вернитесь по ссылке.";
  });
  return box;
}

function recoveryForm(note) {
  const first = textInput("password", "password");
  const second = textInput("password2", "password");
  const submit = el("button", "btn btn-primary btn-block", "Сменить пароль");
  submit.type = "submit";
  const box = el("form", "modal__form");
  box.append(field("Новый пароль", first), field("Повторите пароль", second), submit);
  box.addEventListener("submit", async (event) => {
    event.preventDefault();
    note.textContent = "";
    if (first.value.length < 6) { note.textContent = "Пароль короче 6 символов."; return; }
    if (first.value !== second.value) { note.textContent = "Пароли не совпадают."; return; }
    const { error } = await getClient().auth.updateUser({ password: first.value });
    note.textContent = error ? error.message : "Пароль изменён.";
    if (!error) { recovery = false; await show(); }
  });
  return box;
}

async function signedInView(note, session) {
  const email = (session.user && session.user.email) || "";
  const wrap = el("div");
  wrap.append(el("p", "modal__hint", `Вы вошли как ${email}`));
  let allowed = false;
  try {
    allowed = await isAdmin(email);
  } catch (problem) {
    note.textContent = problem.message;
  }
  if (allowed) {
    wrap.append(btn("Открыть управление", () => {
      window.location.hash = "#admin";
      close();
    }, "btn btn-primary btn-block"));
  } else {
    wrap.append(el("p", "modal__hint", "Управление доступно администраторам клуба."));
  }
  wrap.append(btn("Выйти", async () => { await signOut(); await show(); },
    "btn btn-ghost btn-block"));
  return wrap;
}

function showReset(box, note) {
  box.textContent = "";
  const head = el("div", "modal__head");
  head.append(el("h2", "modal__title", "Восстановление пароля"), btn("Закрыть", close, "modal__close"));
  box.append(head);
  box.append(resetForm(note));
  box.append(note);
  box.append(btn("Назад ко входу", () => show(), "modal__link"));
}

async function show() {
  const box = dialog.querySelector("#auth-panel");
  if (!box) { return; }
  let session = null;
  try {
    session = await currentSession();
  } catch (problem) {
    box.textContent = "";
    box.append(el("p", "modal__status", problem.message));
    return;
  }
  box.textContent = "";
  const note = el("p", "modal__status");
  const head = el("div", "modal__head");
  head.append(el("h2", "modal__title", "Вход"), btn("Закрыть", close, "modal__close"));
  box.append(head);
  if (recovery && session) {
    box.append(recoveryForm(note), note);
    return;
  }
  if (session && session.user) {
    box.append(await signedInView(note, session), note);
    return;
  }
  box.append(btn("Войти через Google", () => google(note), "btn btn-primary btn-block"));
  box.append(passwordForm(note));
  box.append(note);
  box.append(btn("Забыли пароль?", () => showReset(box, note), "modal__link"));
  box.append(btn("Закрыть окно", close, "modal__link"));
}

export function openLogin() {
  try {
    ensureDialog();
  } catch (problem) {
    const box = document.getElementById("site-notice");
    if (box) {
      box.textContent = `Вход недоступен: ${problem.message}`;
      box.hidden = false;
    }
    return;
  }
  recovery = false;
  show();
  if (!dialog.open) {
    dialog.showModal();
  }
}

export function closeLogin() {
  close();
}
