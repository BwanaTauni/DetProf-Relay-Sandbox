// Помощники интерфейса Magma: узлы DOM, уведомления, каркас страницы.
// Сохраняет обещания el и toast — их использует inline_edit.js.

const NAV = [
  { href: "#home", label: "Главная" },
  { href: "#team", label: "Команда" },
  { href: "#clubs", label: "Клубы" },
  { href: "#articles", label: "Статьи" }
];

export function normalizeRoute(hash) {
  const clean = String(hash || "").replace(/^#\/?/, "").split("?")[0];
  const name = clean || "home";
  if (name === "admin") return "admin";
  if (name.indexOf("article/") === 0) return "article";
  if (name === "team" || name === "clubs" || name === "articles") return name;
  return "home";
}

// Аргументы маршрута: id статьи (#article/<id>) и рубрика (?cat=).
export function routeArgs(hash) {
  const raw = String(hash || "").replace(/^#\/?/, "");
  const parts = raw.split("?");
  const head = parts[0].split("/");
  let cat = "";
  for (const pair of String(parts[1] || "").split("&")) {
    const kv = pair.split("=");
    if (kv[0] === "cat") cat = decodeURIComponent(kv[1] || "");
  }
  return {
    id: head[0] === "article" ? (head[1] || "") : "",
    cat: cat
  };
}

export function el(tag, attrs, children) {
  const node = document.createElement(tag);
  const a = attrs || {};
  for (const key of Object.keys(a)) {
    if (key === "text") node.textContent = a[key];
    else if (key === "html") node.innerHTML = a[key];
    else if (key.slice(0, 2) === "on") node.addEventListener(key.slice(2), a[key]);
    else node.setAttribute(key, a[key]);
  }
  for (const child of children || []) {
    if (child) node.appendChild(child);
  }
  return node;
}

export function toast(message) {
  let box = document.getElementById("toast");
  if (!box) {
    box = el("div", { id: "toast", class: "toast" });
    box.style.cssText = "position:fixed;left:50%;bottom:24px;transform:" +
      "translateX(-50%);background:#fff;border:1px solid #e3e3dc;" +
      "border-radius:10px;padding:10px 18px;font-size:13px;" +
      "box-shadow:0 4px 14px rgba(30,30,20,.10);opacity:0;" +
      "transition:opacity .25s;pointer-events:none;z-index:50";
    document.body.appendChild(box);
  }
  box.textContent = message;
  box.style.opacity = "1";
  window.clearTimeout(toast._timer);
  toast._timer = window.setTimeout(() => {
    box.style.opacity = "0";
  }, 2500);
}

export function pageShell(contentHtml, railHtml) {
  return '<div class="shell"><div class="content">' + contentHtml +
    '</div><aside class="rail">' + railHtml + "</aside></div>";
}

function num(index) {
  return String(index + 1).padStart(2, "0");
}

function card(title, itemsHtml) {
  return '<div class="card"><h4>' + title + "</h4>" +
    '<ul class="list">' + itemsHtml + "</ul></div>";
}

// Правый сайдбар: вертикальные списки навигации, рубрик и статей.
function escHtml(value) {
  return String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Уникальные категории статей (поле tag) для блока «Рубрики».
function categories(articles) {
  const out = [];
  for (const a of articles || []) {
    const tag = String(a.tag || "").trim();
    if (tag && out.indexOf(tag) < 0) out.push(tag);
  }
  return out;
}

export function renderSidebar(route, data, cat) {
  const nav = NAV.map((n) =>
    '<li><span class="num">' + num(NAV.indexOf(n)) + '</span><a href="' +
    n.href + '">' + n.label + "</a></li>"
  ).join("");
  const active = String(cat || "");
  const rubrics = categories((data && data.articles) || []).map((s, i) =>
    '<li><span class="num">' + num(i) + '</span><a class="cat' +
    (s === active ? " active" : "") + '" href="#articles?cat=' +
    encodeURIComponent(s) + '">' + escHtml(s) + "</a></li>"
  ).join("");
  const arts = ((data && data.articles) || []).slice(0, 4).map((a, i) =>
    '<li><span class="num">' + num(i) + '</span><a href="#article/' +
    encodeURIComponent(a.id) + '">' + escHtml(a.title) + "</a></li>"
  ).join("");
  return card("Навигация", nav) + card("Рубрики", rubrics) +
    card("Статьи", arts);
}

export function markActiveNav(route) {
  const links = document.querySelectorAll("[data-route]");
  for (const link of links) {
    const target = normalizeRoute(link.getAttribute("data-route") || "");
    if (target === route) link.classList.add("active");
    else link.classList.remove("active");
  }
}
