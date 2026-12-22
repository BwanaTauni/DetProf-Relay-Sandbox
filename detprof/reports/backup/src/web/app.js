/* app.js — загрузка, роутинг, шапка без прыжков, сборка страниц из блоков */
import { el, swap, skeleton, retryCard, toast, openModal, btn, field, emptyState } from "./ui.js";
import {
  ADMIN_PATH, FALLBACK, isAdmin, loadSettings, loadMenu, loadPages, loadBlocks,
  loadGyms, loadSchedule, loadArticles, signIn, sendReset,
} from "./db.js";
import { DEMO, fill } from "./seed.js";
import { renderBlock } from "./blocks.js";

let data = null;

// Состояние сети: один источник правды для индикатора шапки и тостов.
const net = {
  online: typeof navigator !== "undefined" ? navigator.onLine : true,
  loaded: false,
  failed: false,
};

function rowsOf(rows) {
  return Array.isArray(rows) ? rows : [];
}

function cacheRows(prefix) {
  try {
    for (let i = localStorage.length - 1; i >= 0; i -= 1) {
      const key = localStorage.key(i);
      if (!key || key.indexOf("magma-cache:" + prefix) !== 0) continue;
      const rows = JSON.parse(localStorage.getItem(key) || "[]");
      if (Array.isArray(rows) && rows.length) return rows;
    }
  } catch (err) {
    return null;
  }
  return null;
}

// Единая структура данных: любая загрузка проходит через один конструктор.
function makeData(settings, menu, pages, blocks, gyms, schedule, articles) {
  const safeSettings = settings || FALLBACK;
  const g = fill("gyms", rowsOf(gyms));
  const s = fill("schedule", rowsOf(schedule));
  const a = fill("articles", rowsOf(articles));
  return {
    settings: safeSettings,
    menu: fill("menu", rowsOf(menu)),
    pages: fill("pages", rowsOf(pages)),
    blocks: fill("blocks", rowsOf(blocks)),
    gyms: g,
    schedule: s,
    articles: a,
    ctx: {
      settings: safeSettings,
      gyms: g,
      schedule: s,
      articles: a,
      team: fill("team", []),
      awards: fill("awards", []),
      contacts: fill("contacts", []),
    },
  };
}

function hydrateLocal() {
  const settingsRows = cacheRows("site_settings|") || [];
  if (!settingsRows.length) return null;
  return makeData(
    settingsRows[0] || DEMO.settings,
    cacheRows("menu_items|") || [],
    cacheRows("pages|") || [],
    cacheRows("page_blocks|") || [],
    cacheRows("gyms|") || [],
    cacheRows("schedule|") || [],
    cacheRows("articles|") || [],
  );
}

async function loadAll() {
  const [settingsRows, menuRows, pagesRows, blocksRows, gymsRows, scheduleRows,
    articlesRows] = await Promise.all([
    loadSettings(), loadMenu(), loadPages(true), loadBlocks(true),
    loadGyms(), loadSchedule(), loadArticles(),
  ]);
  const settings = rowsOf(settingsRows).length ? settingsRows[0] : DEMO.settings;
  return makeData(settings, menuRows, pagesRows, blocksRows, gymsRows,
    scheduleRows, articlesRows);
}

function toHash(href) {
  const value = String(href || "").trim();
  if (!value) return "#/";
  if (value.startsWith("#")) return value;
  return "#" + (value.startsWith("/") ? value : "/" + value);
}

// Логотип: пока загрузка не завершена — виден svg-mark; ошибка — снова mark.
function applyLogo(settings, name) {
  const img = document.getElementById("club-logo");
  const mark = document.querySelector(".logo__mark");
  if (!img || !mark) return;
  const url = settings.logo_url || "";
  if (!url) {
    img.setAttribute("hidden", "");
    mark.removeAttribute("hidden");
    return;
  }
  if (img.dataset.url === url) return;
  img.dataset.url = url;
  img.alt = name;
  img.onload = () => {
    img.removeAttribute("hidden");
    mark.setAttribute("hidden", "");
  };
  img.onerror = () => {
    img.setAttribute("hidden", "");
    mark.removeAttribute("hidden");
  };
  img.src = url;
}

function renderHeader() {
  const settings = (data && data.settings) || FALLBACK;
  const name = settings.club_name || FALLBACK.club_name || "Магма";
  const nameNode = document.getElementById("club-name");
  if (nameNode) nameNode.textContent = name;
  applyLogo(settings, name);
  const list = document.getElementById("menu-list");
  if (!list) return;
  const clubItem = document.getElementById("btn-club").parentElement;
  for (const node of [...list.children]) {
    if (node !== clubItem) node.remove();
  }
  for (const item of rowsOf(data && data.menu)) {
    if (item.is_visible === false) continue;
    if (item.title === "Клуб" || item.href === "#/club") continue;
    const link = el("a", {
      class: "nav__link",
      text: item.title,
      attrs: { href: toHash(item.href) },
    });
    list.append(el("li", { class: "nav__item" }, link));
  }
  const drop = document.getElementById("drop-club");
  if (!drop) return;
  drop.replaceChildren();
  for (const page of rowsOf(data && data.pages)) {
    if (page.is_visible === false) continue;
    const href = page.slug === "home" ? "#/" : "#/" + page.slug;
    drop.append(el("a", {
      class: "dropdown__link", text: page.title || page.slug, attrs: { href },
    }));
  }
}

function renderFooter() {
  const settings = (data && data.settings) || FALLBACK;
  const club = document.getElementById("footer-club");
  if (club) {
    club.textContent = "Спортивный клуб «" + (settings.club_name || "Магма") + "»";
  }
  const city = document.getElementById("footer-city");
  if (city) city.textContent = settings.city || FALLBACK.city || "";
  const phone = document.getElementById("footer-phone");
  if (phone) phone.textContent = settings.phone || FALLBACK.phone || "—";
}

function pickPage(slug) {
  const pages = rowsOf(data && data.pages);
  const hit = pages.find((p) => p.slug === slug);
  if (hit) return hit;
  if (!slug || slug === "home") return pages[0] || null;
  return { slug, title: slug, sort_order: 0, is_visible: true };
}

function renderPage(slug, view, side) {
  const page = pickPage(slug);
  const pageId = page ? page.id : null;
  const rows = rowsOf(data && data.blocks)
    .filter((b) => pageId != null && Number(b.page_id) === Number(pageId))
    .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
  const fragMain = document.createDocumentFragment();
  const fragSide = document.createDocumentFragment();
  for (const block of rows) {
    const node = renderBlock(block, (data && data.ctx) || {});
    if (block.slot === "sidebar") fragSide.append(node);
    else fragMain.append(node);
  }
  if (!rows.length) {
    fragMain.append(emptyState({
      title: "Страница «" + (page ? page.title || page.slug : slug) + "» готовится",
      text: "Блоки ещё не добавлены.",
      actionText: "На главную",
      onAction: () => { window.location.hash = "#/"; },
    }));
  }
  view.replaceChildren(fragMain);
  side.replaceChildren(fragSide);
  document.title = (page && page.title ? page.title + " — " : "") + "Магма";
  markActive(slug);
}

function markActive(slug) {
  const href = slug === "home" || !slug ? "#/" : "#/" + slug;
  for (const link of document.querySelectorAll(".nav__link, .dropdown__link")) {
    if (link.getAttribute("href") === href) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function renderAll(slug) {
  renderHeader();
  renderFooter();
  renderPage(slug, document.getElementById("view"), document.getElementById("sidebar"));
}

function sameSnapshot(a, b) {
  if (!a || !b) return false;
  return JSON.stringify(a) === JSON.stringify(b);
}

// Индикатор сети в шапке: один chip, без новых стилей, скрыт при здоровье.
function setNetStatus() {
  const chip = document.getElementById("net-status");
  if (!chip) return false;
  const bad = !net.online || net.failed;
  if (bad) {
    chip.textContent = net.online ? "Нет связи с базой" : "Нет связи с интернетом";
    chip.removeAttribute("hidden");
  } else {
    chip.textContent = "";
    chip.setAttribute("hidden", "");
  }
  return bad;
}

function watchConnection() {
  window.addEventListener("offline", () => {
    net.online = false;
    setNetStatus();
    toast("Нет связи с интернетом.", "warn");
  });
  window.addEventListener("online", () => {
    net.online = true;
    setNetStatus();
    if (!net.failed) toast("Связь восстановлена.", "ok");
  });
}

async function route(slug, silent) {
  const view = document.getElementById("view");
  const side = document.getElementById("sidebar");
  if (!silent && !data) swap(view, skeleton("page"));
  try {
    if (!data) data = await loadAll();
    renderAll(slug);
  } catch (err) {
    swap(view, retryCard("", () => { data = null; void route(slug); }));
  }
  return true;
}

// Загружаем сеть и перерисовываем только при реальной разнице — без прыжков.
async function loadAndPaint(slug, cached) {
  net.failed = false;
  setNetStatus();
  try {
    const fresh = await loadAll();
    if (!cached || !sameSnapshot(cached, fresh)) {
      data = fresh;
      renderAll(slug);
    }
  } catch (err) {
    net.failed = true;
    if (cached) {
      toast("Нет связи с базой: показываем сохранённые данные.", "warn");
    } else {
      swap(document.getElementById("view"),
        retryCard("", () => { data = null; void loadAndPaint(slug, null); }));
    }
  } finally {
    net.loaded = true;
    setNetStatus();
  }
  return net.failed;
}

export async function refreshPage() {
  data = null;
  await route(currentSlug(), true);
}

function currentSlug() {
  const hash = window.location.hash || "";
  if (!hash.startsWith("#/")) return "home";
  return hash.slice(2) || "home";
}

async function refreshAdminButton() {
  const ok = await isAdmin();
  const btnAdmin = document.getElementById("btn-admin");
  if (ok) btnAdmin.removeAttribute("hidden");
  else btnAdmin.setAttribute("hidden", "");
  return ok;
}

async function openAdminFlow() {
  const ok = await refreshAdminButton();
  if (!ok) {
    openLogin();
    return;
  }
  const mod = await import("./admin.js");
  mod.openAdmin({ getData: () => data, refresh: refreshPage });
}

function openLogin() {
  const email = el("input", {
    class: "input",
    attrs: { type: "email", placeholder: "admin@example.com", autocomplete: "username" },
  });
  const pass = el("input", {
    class: "input", attrs: { type: "password", autocomplete: "current-password" },
  });
  const submit = btn("Войти", "primary", async () => {
    submit.disabled = true;
    const res = await signIn(email.value.trim(), pass.value);
    submit.disabled = false;
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    const ok = await isAdmin();
    if (!ok) {
      toast("Нет прав администратора.", "warn");
      return;
    }
    modal.close();
    toast("Добро пожаловать!", "ok");
    const mod = await import("./admin.js");
    mod.openAdmin({ getData: () => data, refresh: refreshPage });
  });
  const forgot = btn("Забыли пароль?", "ghost", () => {
    modal.close();
    openRestore();
  });
  const content = el("div", { class: "stack" },
    field("Электронная почта", email),
    field("Пароль", pass),
    el("div", { class: "row" }, submit, forgot));
  const modal = openModal({ title: "Вход для управления", content });
}

function openRestore() {
  const email = el("input", {
    class: "input", attrs: { type: "email", placeholder: "admin@example.com" },
  });
  const submit = btn("Отправить ссылку", "primary", async () => {
    submit.disabled = true;
    const res = await sendReset(email.value.trim());
    submit.disabled = false;
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    modal.close();
    toast("Письмо для восстановления отправлено.", "ok");
  });
  const content = el("div", { class: "stack" },
    field("Электронная почта", email),
    el("p", { class: "muted", text: "Пришлём ссылку для смены пароля." }),
    el("div", { class: "row" }, submit));
  const modal = openModal({ title: "Восстановление пароля", content });
}

function wireHeader() {
  const burger = document.getElementById("burger");
  const nav = document.getElementById("main-nav");
  burger.addEventListener("click", () => {
    const open = nav.classList.toggle("is-open");
    burger.setAttribute("aria-expanded", String(open));
  });
  const btnClub = document.getElementById("btn-club");
  const drop = document.getElementById("drop-club");
  btnClub.addEventListener("click", () => {
    const open = drop.classList.toggle("is-open");
    btnClub.setAttribute("aria-expanded", String(open));
  });
  document.addEventListener("click", (event) => {
    if (!drop.contains(event.target) && !btnClub.contains(event.target)) {
      drop.classList.remove("is-open");
      btnClub.setAttribute("aria-expanded", "false");
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && drop.classList.contains("is-open")) {
      drop.classList.remove("is-open");
      btnClub.setAttribute("aria-expanded", "false");
      btnClub.focus();
    }
  });
  nav.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      nav.classList.remove("is-open");
      burger.setAttribute("aria-expanded", "false");
      drop.classList.remove("is-open");
      btnClub.setAttribute("aria-expanded", "false");
    }
  });
  document.getElementById("btn-admin").addEventListener("click", openAdminFlow);
}

function onHash() {
  const hash = window.location.hash || "";
  if (hash === ADMIN_PATH) {
    openAdminFlow();
    return;
  }
  if (!hash.startsWith("#/")) return;
  route(currentSlug());
}

async function boot() {
  wireHeader();
  watchConnection();
  window.addEventListener("hashchange", onHash);
  const slug = currentSlug();
  // Шапка и подвал — сразу, без прыжков; страница — из кэша или скелетон.
  renderHeader();
  renderFooter();
  const cached = hydrateLocal();
  if (cached) {
    data = cached;
    renderAll(slug);
  } else {
    swap(document.getElementById("view"), skeleton("page"));
  }
  await loadAndPaint(slug, cached);
  await refreshAdminButton();
  if ((window.location.hash || "") === ADMIN_PATH) await openAdminFlow();
}

boot();
