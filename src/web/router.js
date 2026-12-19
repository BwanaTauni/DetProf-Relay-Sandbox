// Hash-роутер SPA: маршрут -> вид, активная ссылка, заголовок вкладки.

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

function clear(node) {
  if (node) {
    node.textContent = "";
  }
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
  const box = document.createElement("section");
  box.className = "card";
  const title = document.createElement("h2");
  title.className = "page-title";
  title.textContent = text;
  const note = document.createElement("p");
  note.className = "muted";
  note.textContent = "Раздел появится в следующей волне.";
  box.append(title, note);
  return box;
}

export async function render(hash, state) {
  const route = parseRoute(hash);
  if (!route.name) {
    return;
  }
  const view = document.getElementById("view");
  const sidebar = document.getElementById("sidebar");
  if (!view) {
    return;
  }
  markActive(route.name);
  clear(view);
  clear(sidebar);
  document.title = `${TITLES[route.name]} — ${state.clubName}`;
  try {
    const module = await import(VIEWS[route.name]);
    await module.render({ view, sidebar, param: route.param, state });
  } catch (error) {
    view.append(placeholder(TITLES[route.name]));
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
