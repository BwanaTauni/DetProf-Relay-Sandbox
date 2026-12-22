// db.js — доступ к данным Magma.
// Живой режим: Supabase (8 таблиц) через клиент с CDN jsdelivr.net.
// Резерв: SEED + localStorage, когда URL/ключ — заглушки или сеть недоступна.
import * as cfgModule from "./config.js";
import { SEED } from "./seed.js";

const cfg = cfgModule.CONFIG && typeof cfgModule.CONFIG === "object"
  ? cfgModule.CONFIG
  : cfgModule;

const localCfg = (typeof window !== "undefined" &&
  (window.__LOCAL_CONFIG__ || window.MAGMA_CONFIG_LOCAL)) || {};
const clubFallback = typeof cfgModule.CLUB_FALLBACK === "object" &&
  cfgModule.CLUB_FALLBACK ? cfgModule.CLUB_FALLBACK : {};

const STUDIO_URL = "https://acuhsleqfashspjpgxsh.supabase.co";
const BLUE = "#2563eb";
const ACCENT_SWAP = {
  "#e8590c": "#2563eb",
  "#b02a37": "#3b82f6",
  "#dc3545": "#2563eb",
  "#f08c00": "#3b82f6",
  "#b03060": "#3b82f6"
};

function pick() {
  for (const v of arguments) {
    if (typeof v === "string" && v.trim()) return v.trim();
  }
  return "";
}

const SUPABASE_URL = pick(
  localCfg.SUPABASE_URL,
  cfgModule.SUPABASE_URL,
  cfg.SUPABASE_URL,
  clubFallback.SUPABASE_URL,
  clubFallback.url,
  STUDIO_URL
);
const SUPABASE_PUBLISHABLE_KEY = pick(
  localCfg.SUPABASE_PUBLISHABLE_KEY,
  cfgModule.SUPABASE_PUBLISHABLE_KEY,
  cfg.SUPABASE_PUBLISHABLE_KEY,
  clubFallback.SUPABASE_PUBLISHABLE_KEY,
  clubFallback.key,
  ""
);

function isRealUrl(value) {
  return /^https:\/\//.test(value) && !/placeholder|your-|xxxx|example/i.test(value);
}

function isRealKey(value) {
  return typeof value === "string" && value.length > 20 &&
    !/placeholder|your-|xxxx|example/i.test(value);
}

const CLOUD = isRealUrl(SUPABASE_URL) && isRealKey(SUPABASE_PUBLISHABLE_KEY);
let offline = false;
let client = null;
let hydrateStarted = false;

function cloud() {
  if (!CLOUD || offline) return null;
  if (client) return client;
  const api = typeof window !== "undefined" ? window.supabase : null;
  if (!api || typeof api.createClient !== "function") return null;
  try {
    client = api.createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
  } catch (e) {
    client = null;
    offline = true;
  }
  return client;
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

// Резервная база: SEED, обогащённый объектом CLUB_FALLBACK из конфига.
function fallbackDB() {
  const base = clone(SEED);
  const keys = ["settings", "rail", "pages", "articles", "clubs", "team",
    "schedule"];
  for (const key of keys) {
    const extra = clubFallback[key];
    if (!extra || typeof extra !== "object") continue;
    if (Array.isArray(base[key]) && Array.isArray(extra)) {
      base[key] = clone(extra);
    } else if (!Array.isArray(base[key])) {
      base[key] = Object.assign({}, base[key] || {}, clone(extra));
    }
  }
  return base;
}

function normAccent(value) {
  return ACCENT_SWAP[value] || value || BLUE;
}

// Красные образцы акцента приводим к синим (#2563eb/#3b82f6).
function normDB(db) {
  const out = db && typeof db === "object" ? db : fallbackDB();
  out.settings = out.settings || {};
  out.settings.accent = normAccent(out.settings.accent);
  if (out.rail && Array.isArray(out.rail.accents)) {
    const list = [];
    for (const hex of out.rail.accents) {
      const next = normAccent(hex);
      if (list.indexOf(next) < 0) list.push(next);
    }
    if (list.indexOf(BLUE) < 0) list.unshift(BLUE);
    out.rail.accents = list;
  }
  return out;
}

function store() {
  return typeof window !== "undefined" && window.localStorage
    ? window.localStorage
    : null;
}

function readStorage() {
  const mem = store();
  if (!mem) return null;
  try {
    const raw = mem.getItem(cfg.storageKey || "magma_demo_db_v1");
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

function writeStorage(db) {
  const mem = store();
  if (!mem) return;
  try {
    mem.setItem(cfg.storageKey || "magma_demo_db_v1", JSON.stringify(db));
  } catch (e) {
    /* приватный режим: держим данные в памяти */
  }
}

export function getDB() {
  const stored = readStorage();
  const fresh = !stored || !stored.pages;
  const db = normDB(fresh ? fallbackDB() : stored);
  if (fresh) writeStorage(db);
  if (CLOUD) hydrate();
  return db;
}

export function saveDB(db) {
  const out = normDB(db || readStorage() || fallbackDB());
  writeStorage(out);
  pushAll(out);
  return out;
}

export function resetDB() {
  const fresh = fallbackDB();
  writeStorage(fresh);
  const mem = store();
  if (mem) mem.removeItem(cfg.sessionKey || "magma_demo_admin");
  pushAll(fresh);
  return fresh;
}

// ——— живой слой: 8 таблиц Supabase (по скриншотам Studio) ———
// articles->articles, клубы->gyms, команда->menu_items(kind=person),
// расписание->schedule, страницы->pages, блоки->page_blocks,
// настройки/рубрики->site_settings, меню->menu_items(kind=link),
// админы->admins (только чтение).
function jsonText(value) {
  return typeof value === "string" ? value : JSON.stringify(value);
}

function jsonVal(value) {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value);
  } catch (e) {
    return value;
  }
}

function blockRows(db) {
  const out = [];
  const pages = db.pages || {};
  for (const page of Object.keys(pages)) {
    (pages[page] || []).forEach((b, i) => {
      out.push({
        id: b.id, page: page, type: b.type, props: b.props || {}, ord: i
      });
    });
  }
  return out;
}

function settingsRows(db) {
  const rows = [];
  const s = db.settings || {};
  for (const key of Object.keys(s)) {
    rows.push({ key: key, value: jsonText(s[key]) });
  }
  const rail = db.rail || {};
  rows.push({
    key: "rail",
    value: jsonText({
      rubrics: rail.rubrics || [],
      accents: rail.accents || []
    })
  });
  return rows;
}

function cloudRows(db) {
  const menu = [];
  for (const t of db.team || []) {
    menu.push(Object.assign({}, t, { kind: "person" }));
  }
  for (const n of (db.rail && db.rail.nav) || []) {
    menu.push(Object.assign({}, n, { kind: "link" }));
  }
  return {
    articles: db.articles || [],
    gyms: db.clubs || [],
    menu_items: menu,
    schedule: db.schedule || [],
    pages: Object.keys(db.pages || {}).map((id) => {
      return { id: id, title: id, kind: "page" };
    }),
    page_blocks: blockRows(db),
    site_settings: settingsRows(db)
  };
}

function cleanRow(row) {
  const out = Object.assign({}, row);
  delete out.ord;
  delete out.kind;
  delete out.page;
  delete out.created_at;
  return out;
}

function unpackCloud(bag) {
  const db = fallbackDB();
  db.articles = (bag.articles || []).map(cleanRow);
  db.clubs = (bag.gyms || []).map(cleanRow);
  db.team = (bag.menu_items || []).filter((r) => r.kind === "person")
    .map(cleanRow);
  db.schedule = (bag.schedule || []).map(cleanRow);
  const nav = (bag.menu_items || []).filter((r) => r.kind === "link")
    .map(cleanRow);
  if (nav.length) db.rail.nav = nav;
  db.pages = {};
  const byPage = {};
  for (const b of bag.page_blocks || []) {
    const page = b.page;
    if (!byPage[page]) byPage[page] = [];
    byPage[page].push(b);
  }
  for (const page of Object.keys(byPage)) {
    byPage[page].sort((a, b) => (a.ord || 0) - (b.ord || 0));
    db.pages[page] = byPage[page].map((b) => {
      return { id: b.id, type: b.type, props: cleanRow(b.props || {}) };
    });
  }
  const settings = {};
  let rail = null;
  for (const row of bag.site_settings || []) {
    const val = jsonVal(row.value);
    if (row.key === "rail" && val && typeof val === "object") rail = val;
    else if (row.key) settings[row.key] = val;
  }
  db.settings = Object.assign({}, db.settings, settings);
  if (rail) db.rail = Object.assign({}, db.rail, rail);
  return normDB(db);
}

async function pullTable(c, name) {
  const res = await c.from(name).select("*");
  if (res.error) throw new Error(res.error.message);
  return res.data || [];
}

async function pullAll(c) {
  const names = ["articles", "gyms", "menu_items", "schedule",
    "pages", "page_blocks", "site_settings", "admins"];
  const got = await Promise.all(names.map((n) => pullTable(c, n)));
  const bag = {};
  names.forEach((n, i) => {
    bag[n] = got[i];
  });
  return unpackCloud(bag);
}

function notifyReady() {
  if (typeof window === "undefined" || !window.dispatchEvent) return;
  try {
    window.dispatchEvent(new CustomEvent("db-ready"));
    window.dispatchEvent(new Event("hashchange"));
  } catch (e) {
    /* вне браузера событий нет */
  }
}

function hydrate() {
  if (hydrateStarted || offline) return;
  hydrateStarted = true;
  const c = cloud();
  if (!c) return;
  pullAll(c).then((db) => {
    writeStorage(db);
    notifyReady();
  }).catch(() => {
    offline = true;
  });
}

async function replaceRows(c, name, rows, keyField) {
  const field = keyField || "id";
  await c.from(name).delete().neq(field, "");
  const clean = rows.map((r) => Object.assign({}, r));
  if (clean.length) await c.from(name).insert(clean);
}

async function syncAll(c, db) {
  const bag = cloudRows(db);
  for (const name of ["articles", "gyms", "menu_items", "schedule",
    "pages", "page_blocks"]) {
    await replaceRows(c, name, bag[name]);
  }
  await replaceRows(c, "site_settings", bag.site_settings, "key");
}

function pushAll(db) {
  const c = cloud();
  if (!c) return;
  syncAll(c, db).catch(() => {
    offline = true;
  });
}

// ——— настройки и строки ———
export function getSettings() {
  return clone(getDB().settings || {});
}

export function setSetting(key, value) {
  const db = getDB();
  db.settings = db.settings || {};
  db.settings[key] = key === "accent" ? normAccent(value) : value;
  saveDB(db);
  return clone(db.settings);
}

const TABLES = ["articles", "clubs", "team", "schedule"];

export function loadRows(table) {
  if (TABLES.indexOf(table) < 0) return [];
  return clone(getDB()[table] || []);
}

export function updateRow(table, id, patch) {
  if (TABLES.indexOf(table) < 0) return null;
  const db = getDB();
  const rows = db[table] || [];
  const row = rows.find((r) => r.id === id);
  if (!row) return null;
  Object.assign(row, patch);
  saveDB(db);
  return clone(row);
}

export function insertRow(table, row) {
  if (TABLES.indexOf(table) < 0) return null;
  const db = getDB();
  const rec = Object.assign({}, row);
  if (!rec.id) rec.id = table.slice(0, 1) + Date.now().toString(36);
  (db[table] = db[table] || []).push(rec);
  saveDB(db);
  return clone(rec);
}

export function deleteRow(table, id) {
  if (TABLES.indexOf(table) < 0) return false;
  const db = getDB();
  const rows = db[table] || [];
  const at = rows.findIndex((r) => r.id === id);
  if (at < 0) return false;
  rows.splice(at, 1);
  saveDB(db);
  return true;
}

export function listArticles() {
  return loadRows("articles");
}

export function listClubs() {
  return loadRows("clubs");
}

export function listTeam() {
  return loadRows("team");
}

// ——— блоки страниц (совместимо с inline_edit.js) ———
export function getPageBlocks(pageId) {
  const db = getDB();
  return clone((db.pages && db.pages[pageId]) || []);
}

export function savePageBlocks(pageId, blocks) {
  const db = getDB();
  db.pages = db.pages || {};
  db.pages[pageId] = clone(blocks);
  saveDB(db);
  return clone(db.pages[pageId]);
}

export function updateBlockProps(pageId, blockId, props) {
  const blocks = getPageBlocks(pageId);
  const block = blocks.find((b) => b.id === blockId);
  if (!block) return null;
  block.props = Object.assign({}, block.props, props);
  savePageBlocks(pageId, blocks);
  return block;
}

function nextBlockId(db) {
  let max = 0;
  const pages = db.pages || {};
  for (const key of Object.keys(pages)) {
    for (const b of pages[key] || []) {
      const m = /^b(\d+)$/.exec(b.id || "");
      if (m) max = Math.max(max, Number(m[1]));
    }
  }
  return "b" + (max + 1);
}

export function addBlock(pageId, type, index) {
  const db = getDB();
  const blocks = (db.pages && db.pages[pageId]) || [];
  const block = { id: nextBlockId(db), type: type, props: {} };
  let at = index === undefined ? blocks.length : Number(index);
  if (!(at >= 0) || at > blocks.length) at = blocks.length;
  blocks.splice(at, 0, block);
  savePageBlocks(pageId, blocks);
  return clone(block);
}

export function removeBlock(pageId, blockId) {
  const blocks = getPageBlocks(pageId).filter((b) => b.id !== blockId);
  savePageBlocks(pageId, blocks);
  return blocks.length;
}

export function moveBlock(pageId, fromIndex, toIndex) {
  const blocks = getPageBlocks(pageId);
  const from = Math.max(0, Math.min(Number(fromIndex), blocks.length - 1));
  let to = Math.max(0, Math.min(Number(toIndex), blocks.length));
  const moved = blocks.splice(from, 1)[0];
  if (to > from) to = to - 1;
  blocks.splice(to, 0, moved);
  savePageBlocks(pageId, blocks);
  return clone(blocks);
}

// ——— вход администратора ———
export function getDemoCreds() {
  return clone(cfg.demoAdmin || {});
}

export function isAdmin() {
  const mem = store();
  return Boolean(mem) && mem.getItem(cfg.sessionKey || "magma_demo_admin") === "1";
}

export function setAdmin(flag) {
  const mem = store();
  if (!mem) return Boolean(flag);
  if (flag) mem.setItem(cfg.sessionKey || "magma_demo_admin", "1");
  else mem.removeItem(cfg.sessionKey || "magma_demo_admin");
  return Boolean(flag);
}

// Живой вход: supabase.auth.signInWithPassword + rpc('is_admin').
export async function signIn(login, password) {
  const c = cloud();
  const demo = getDemoCreds();
  if (!c) {
    const ok = String(login) === String(demo.login) &&
      String(password) === String(demo.password);
    setAdmin(ok);
    return { ok: ok, mode: "seed" };
  }
  const res = await c.auth.signInWithPassword({
    email: String(login),
    password: String(password)
  });
  if (res.error || !res.data || !res.data.session) {
    setAdmin(false);
    return {
      ok: false,
      mode: "cloud",
      error: res.error ? res.error.message : "нет сессии"
    };
  }
  const flag = await c.rpc("is_admin");
  const ok = !flag.error && Boolean(flag.data);
  setAdmin(ok);
  return { ok: ok, mode: "cloud" };
}

// Синхронная совместимость с admin.js: демо-вход сразу,
// живой вход завершается асинхронно (см. signIn).
export function verifyAdmin(login, password) {
  const cred = cfg.demoAdmin || {};
  const demoOk = String(login) === String(cred.login) &&
    String(password) === String(cred.password);
  if (demoOk) {
    setAdmin(true);
    return true;
  }
  if (cloud()) {
    signIn(login, password);
    return Boolean(login && password);
  }
  return false;
}
