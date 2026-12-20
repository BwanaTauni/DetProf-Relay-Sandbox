// Вход в клуб: модальное окно с Google, паролем, восстановлением и сменой пароля.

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
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

function button(caption, onClick, modifier) {
  const node = el("button", modifier || "btn", caption);
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

function input(name, type) {
  const node = el("input");
  node.name = name;
  node.type = type || "text";
  node.required = true;
  return node;
}

function label(caption, node) {
  const wrap = el("label", "modal__field");
  wrap.append(el("span", "", caption), node);
  return wrap;
}

function form(children) {
  const node = el("form", "modal__form");
  children.forEach((child) => node.append(child));
  return node;
}
function close() {
  if (dialog) {
    dialog.close();
  }
}

function ensureDialog() {
  if (dialog) {
    return dialog;
  }
  dialog = el("dialog", "modal");
  dialog.id = "login-dialog";
  dialog.setAttribute("aria-label", "Вход в клуб");
  const panel = el("div", "modal__panel");
  panel.id = "login-panel";
  dialog.append(panel);
  document.body.append(dialog);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      close();
    }
  });
  getClient().auth.onAuthStateChange((event) => {
    if (event === "PASSWORD_RECOVERY") {
      recovery = true;
    }
    if (dialog.open) {
      show();
    }
  });
  return dialog;
}
async function google(note) {
  try {
    await signInWithGoogle();
  } catch (problem) {
    note.textContent = problem.message;
  }
}
function passwordForm(note) {
  const email = input("email", "email");
  const password = input("password", "password");
  const submit = el("button", "btn btn--wide", "Войти по паролю");
  submit.type = "submit";
  const box = form([label("Почта", email), label("Пароль", password), submit]);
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
  const email = input("email", "email");
  const submit = el("button", "btn btn--wide", "Отправить письмо");
  submit.type = "submit";
  const box = form([label("Почта", email), submit]);
  box.addEventListener("submit", async (event) => {
    event.preventDefault();
    note.textContent = "";
    try {
      const redirectTo = window.location.origin + window.location.pathname;
      const { error } = await getClient()
        .auth.resetPasswordForEmail(email.value.trim(), { redirectTo });
      note.textContent = error
        ? error.message
        : "Письмо отправлено. Проверьте почту и вернитесь по ссылке.";
    } catch (problem) {
      note.textContent = problem.message;
    }
  });
  return box;
}

function recoveryForm(note) {
  const first = input("password", "password");
  const second = input("password2", "password");
  const submit = el("button", "btn btn--wide", "Сменить пароль");
  submit.type = "submit";
  const box = form([
    label("Новый пароль", first),
    label("Повторите пароль", second),
    submit,
  ]);
  box.addEventListener("submit", async (event) => {
    event.preventDefault();
    note.textContent = "";
    if (first.value.length < 6) {
      note.textContent = "Пароль короче 6 символов.";
      return;
    }
    if (first.value !== second.value) {
      note.textContent = "Пароли не совпадают.";
      return;
    }
    try {
      const { error } = await getClient().auth.updateUser({ password: first.value });
      if (error) {
        note.textContent = error.message;
        return;
      }
      recovery = false;
      await show();
    } catch (problem) {
      note.textContent = problem.message;
    }
  });
  return box;
}

function resetView(panel) {
  panel.textContent = "";
  const note = el("p", "modal__status");
  panel.append(el("h2", "modal__title", "Восстановление пароля"));
  panel.append(resetForm(note));
  panel.append(note);
  panel.append(button("Назад ко входу", show, "modal__link"));
}

async function signedIn(panel, note, session) {
  const email = (session.user && session.user.email) || "";
  panel.append(el("h2", "modal__title", "Вход выполнен"));
  panel.append(el("p", "modal__hint", `Вы вошли как ${email}`));
  let allowed = false;
  try {
    allowed = await isAdmin(email);
  } catch (problem) {
    note.textContent = problem.message;
  }
  if (allowed) {
    panel.append(button("Открыть управление сайтом", () => {
      window.location.hash = "#admin";
      close();
    }, "btn btn--wide"));
  } else {
    panel.append(el("p", "modal__hint", "Управление сайтом доступно администраторам клуба."));
  }
  panel.append(button("Выйти", async () => {
    await signOut();
    await show();
  }, "btn btn--ghost btn--wide"));
}

async function show() {
  const panel = dialog.querySelector("#login-panel");
  if (!panel) {
    return;
  }
  let session = null;
  try {
    session = await currentSession();
  } catch (problem) {
    panel.textContent = "";
    panel.append(el("p", "modal__status", problem.message));
    return;
  }
  panel.textContent = "";
  const note = el("p", "modal__status");
  const head = el("div", "modal__head");
  head.append(el("h2", "modal__title", "Вход"), button("Закрыть", close, "modal__close"));
  panel.append(head);
  if (recovery && session) {
    panel.append(recoveryForm(note), note);
    return;
  }
  if (session && session.user) {
    await signedIn(panel, note, session);
    panel.append(note);
    return;
  }
  panel.append(button("Войти через Google", () => google(note), "btn btn--wide"));
  panel.append(passwordForm(note));
  panel.append(note);
  panel.append(button("Забыли пароль?", () => resetView(panel), "modal__link"));
  panel.append(button("Закрыть окно", close, "modal__link"));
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
