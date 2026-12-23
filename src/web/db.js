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
let hydratedOk = false;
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

// ——— адаптер legacy-схемы Supabase (supabase_migration_v2) ———
const PAGE_MAP = {
  "page-home": "home",
  "page-club": "team",
  "page-trainers": "team",
  "page-schedule": "clubs",
  "page-articles": "articles"
};
const PAGE_REV = {
  home: "page-home",
  team: "page-club",
  clubs: "page-schedule",
  articles: "page-articles"
};
const MODULE_MAP = {
  hero: "hero",
  articles_reader: "article_list",
  gyms_grid: "club_grid",
  trainers_grid: "team_grid"
};
const MODULE_REV = {
  hero: "hero",
  article_list: "articles_reader",
  club_grid: "gyms_grid",
  team_grid: "trainers_grid"
};
const ARTICLE_KEY = {
  title: "title", name: "title", category: "tag", tag: "tag",
  created_at: "date", date: "date", content_html: "body", body: "body",
  excerpt: "lead", teaser: "lead", lead: "lead", author: "author"
};
const GYM_KEY = {
  name: "name", title: "name", note: "note", description: "note",
  schedule: "schedule", hours: "schedule", link: "link", url: "link",
  members: "members", members_count: "members"
};
const orig = { blocks: {}, articles: {}, gyms: {} };
const legacy = { blocks: false, articles: false, gyms: false };

function stripTags(html) {
  return String(html || "").replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ").trim();
}

function mapBlockRow(r) {
  const props = Object.assign({},
    r.settings && typeof r.settings === "object" ? r.settings : {});
  if (r.title && props.title === undefined) props.title = r.title;
  if (r.content_html && props.body === undefined) props.body = r.content_html;
  if (r.module === "hero") {
    props.kicker = props.kicker || props.badge || "";
    props.lead = props.lead || props.subtitle || "";
  }
  return {
    id: r.id,
    type: MODULE_MAP[r.module] || r.type || r.module || "text",
    props: props
  };
}

function mapArticleRow(r) {
  const html = r.content_html || r.body || "";
  return {
    id: String(r.id),
    title: r.title || r.name || "",
    tag: r.tag || r.category || "",
    date: String(r.date || r.created_at || "").slice(0, 10),
    author: r.author || "",
    body: r.body || r.content_html || "",
    lead: r.lead || r.excerpt || r.teaser || stripTags(html).slice(0, 160)
  };
}

function mapGymRow(r) {
  return {
    id: r.id,
    name: r.name || r.title || "",
    schedule: r.schedule || r.hours || "",
    members: r.members !== undefined ? r.members : (r.members_count || 0),
    note: r.note || r.description || stripTags(r.content_html || "").slice(0, 200),
    link: r.link || r.url || ""
  };
}

function trackArticle(r) {
  if (r.content_html !== undefined || r.category !== undefined) {
    legacy.articles = true;
  }
  orig.articles[r.id] = r;
  return mapArticleRow(r);
}

function trackGym(r) {
  if (r.title !== undefined || r.hours !== undefined) legacy.gyms = true;
  orig.gyms[r.id] = r;
  return mapGymRow(r);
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
  out.pages = out.pages || {};
  if (!Array.isArray(out.pages.home) || !out.pages.home.length) {
    out.pages.home = [{
      id: "b-home-live",
      type: "article_list",
      props: { title: "Статьи", limit: 3, moreHref: "#/articles" },
      virtual: true
    }];
  }
  return out;
}

// Пустое состояние (без SEED): показывается, пока Supabase не ответил.
function emptyDB() {
  return {
    settings: { accent: BLUE },
    rail: { sections: [], tags: [], nav: [] },
    pages: { home: [], team: [], clubs: [], articles: [] },
    articles: [],
    clubs: [],
    team: [],
    schedule: []
  };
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
  let base = stored;
  if (fresh) {
    base = CLOUD && !hydratedOk && !offline ? emptyDB() : fallbackDB();
    writeStorage(base);
  }
  const db = normDB(base);
  if (CLOUD) hydrate();
  return db;
}

export function saveDB(db) {
  const raw = readStorage();
  const prev = raw ? normDB(raw) : null;
  const out = normDB(db || raw || fallbackDB());
  writeStorage(out);
  syncDiff(prev, out);
  return out;
}

export function resetDB() {
  const fresh = fallbackDB();
  writeStorage(fresh);
  const mem = store();
  if (mem) mem.removeItem(cfg.sessionKey || "magma_demo_admin");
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

function cloudBlock(page, b, i) {
  const raw = orig.blocks[b.id] || {};
  const props = b.props || {};
  const base = {};
  const skip = ["module", "settings", "title", "content_html", "page_id",
    "sort_order", "type", "props", "ord", "page"];
  for (const k of Object.keys(raw)) {
    if (skip.indexOf(k) < 0) base[k] = raw[k];
  }
  base.id = b.id;
  if (legacy.blocks) {
    base.page_id = raw.page_id || PAGE_REV[page] || "page-home";
    base.module = MODULE_REV[b.type] || raw.module || b.type;
    base.title = props.title !== undefined ? props.title : (raw.title || "");
    base.content_html = props.body !== undefined
      ? props.body
      : (raw.content_html || "");
    base.settings = props;
    base.sort_order = i;
  } else {
    base.page = page;
    base.type = b.type;
    base.props = props;
    base.ord = i;
  }
  return base;
}

function blockRows(db) {
  const out = [];
  const pages = db.pages || {};
  for (const page of Object.keys(pages)) {
    (pages[page] || []).forEach((b, i) => {
      if (b.virtual) return;
      out.push(cloudBlock(page, b, i));
    });
  }
  return out;
}

function cloudArticle(row) {
  const raw = orig.articles[row.id];
  if (!raw) {
    return legacy.articles
      ? {
          id: row.id, title: row.title, category: row.tag,
          created_at: row.date, content_html: row.body
        }
      : Object.assign({}, row);
  }
  const base = Object.assign({}, raw);
  for (const k of Object.keys(raw)) {
    const field = ARTICLE_KEY[k];
    if (field && row[field] !== undefined) base[k] = row[field];
  }
  return base;
}

function cloudGym(row) {
  const raw = orig.gyms[row.id];
  if (!raw) {
    return legacy.gyms
      ? { id: row.id, title: row.name, description: row.note }
      : Object.assign({}, row);
  }
  const base = Object.assign({}, raw);
  for (const k of Object.keys(raw)) {
    const field = GYM_KEY[k];
    if (field && row[field] !== undefined) base[k] = row[field];
  }
  return base;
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
    articles: (db.articles || []).map(cloudArticle),
    gyms: (db.clubs || []).map(cloudGym),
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
  db.articles = (bag.articles || []).map(trackArticle);
  db.clubs = (bag.gyms || []).map(trackGym);
  db.team = (bag.menu_items || []).filter((r) => r.kind === "person")
    .map(cleanRow);
  db.schedule = (bag.schedule || []).map(cleanRow);
  const nav = (bag.menu_items || []).filter((r) => r.kind === "link")
    .map(cleanRow);
  if (nav.length) db.rail.nav = nav;
  db.pages = {};
  const byPage = {};
  for (const b of bag.page_blocks || []) {
    if (b.module !== undefined || b.page_id !== undefined) legacy.blocks = true;
    orig.blocks[b.id] = b;
    const page = PAGE_MAP[b.page_id] || b.page || "home";
    if (!byPage[page]) byPage[page] = [];
    byPage[page].push(b);
  }
  for (const page of Object.keys(byPage)) {
    byPage[page].sort((a, b) => {
      const oa = a.ord !== undefined ? a.ord : (a.sort_order || 0);
      const ob = b.ord !== undefined ? b.ord : (b.sort_order || 0);
      return oa - ob;
    });
    db.pages[page] = byPage[page].map(mapBlockRow);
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
    hydratedOk = true;
    writeStorage(db);
    notifyReady();
  }).catch(() => {
    offline = true;
    notifyReady();
  });
}

// ——— точечные записи в Supabase: без вычистки таблиц (400/409 устранены) ———
const CLOUD_TABLE = { clubs: "gyms", team: "menu_items", menu: "menu_items" };
const PK = { site_settings: "key" };
const WRITE_MAP = {
  articles: { body: "content_html", tag: "category", date: "created_at" },
  clubs: { note: "description", schedule: "hours" },
  team: { name: "title", photo: "avatar_url", role: "section" },
  page_blocks: { type: "module", props: "settings" }
};

function mapWrite(table, row) {
  const map = WRITE_MAP[table] || {};
  const out = {};
  for (const k of Object.keys(row || {})) out[map[k] || k] = row[k];
  if (table === "page_blocks" && out.page_id) {
    out.page_id = PAGE_REV[out.page_id] || out.page_id;
  }
  if (table === "team" || table === "menu") {
    out.kind = out.kind || (table === "team" ? "person" : "link");
  }
  return out;
}

function cloudTable(table) { return CLOUD_TABLE[table] || table; }
function rowPk(table) { return PK[table] || "id"; }

async function syncRun(fn) {
  const c = cloud();
  if (!c || !hydratedOk) return true;
  const res = await fn(c);
  return !(res && res.error);
}

const syncUpdate = (t, id, p) => syncRun((c) => c.from(cloudTable(t))
  .update(mapWrite(t, p)).eq(rowPk(t), id));
const syncInsert = (t, row) => syncRun((c) => c.from(cloudTable(t))
  .insert(mapWrite(t, row)));
const syncDelete = (t, ids) => syncRun((c) => c.from(cloudTable(t))
  .delete().in(rowPk(t), ids));

function diffRows(prevArr, nextArr, pk) {
  const was = new Map((prevArr || []).map((r) => [String(r[pk]), JSON.stringify(r)]));
  const d = { upd: [], ins: [], del: [] };
  for (const r of nextArr || []) {
    const key = String(r[pk]);
    if (!was.has(key)) d.ins.push(r);
    else {
      if (was.get(key) !== JSON.stringify(r)) d.upd.push(r);
      was.delete(key);
    }
  }
  for (const key of was.keys()) d.del.push(key);
  return d;
}

function flatBlocks(db) {
  const out = [];
  const pages = (db && db.pages) || {};
  for (const pid of Object.keys(pages)) {
    (pages[pid] || []).forEach((b, i) => out.push(
      Object.assign({}, b, { page_id: pid, sort_order: i })));
  }
  return out;
}

function syncDiff(prev, next) {
  const lists = [
    ["articles", (prev || {}).articles, next.articles],
    ["clubs", (prev || {}).clubs, next.clubs],
    ["team", (prev || {}).team, next.team],
    ["menu", (prev || {}).menu, next.menu],
    ["schedule", (prev || {}).schedule, next.schedule],
    ["page_blocks", flatBlocks(prev), flatBlocks(next)]
  ];
  for (const [t, a, b] of lists) {
    const d = diffRows(a, b, "id");
    for (const r of d.upd) syncUpdate(t, r.id, r);
    for (const r of d.ins) syncInsert(t, r);
    if (d.del.length) syncDelete(t, d.del);
  }
  const ps = (prev || {}).settings || {}; const ns = next.settings || {};
  const keys = new Set(Object.keys(ps).concat(Object.keys(ns)));
  for (const key of keys) {
    if (JSON.stringify(ps[key]) === JSON.stringify(ns[key])) continue;
    const row = { key: key, value: ns[key] === undefined ? "" : ns[key] };
    if (ps[key] === undefined) syncInsert("site_settings", row);
    else syncUpdate("site_settings", key, row);
  }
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
  if (TABLES.indexOf(table) < 0) return Promise.resolve(null);
  const db = getDB();
  const rows = db[table] || [];
  const row = rows.find((r) => r.id === id);
  if (!row) return Promise.resolve(null);
  Object.assign(row, patch);
  writeStorage(db);
  return syncUpdate(table, id, patch).then(() => clone(row));
}

export function insertRow(table, row) {
  if (TABLES.indexOf(table) < 0) return Promise.resolve(null);
  const db = getDB();
  const rec = Object.assign({}, row);
  if (!rec.id) rec.id = table.slice(0, 1) + Date.now().toString(36);
  (db[table] = db[table] || []).push(rec);
  writeStorage(db);
  return syncInsert(table, rec).then(() => clone(rec));
}

export function deleteRows(table, ids) {
  if (TABLES.indexOf(table) < 0) return Promise.resolve(false);
  const db = getDB();
  const list = ids || [];
  db[table] = (db[table] || []).filter((r) => list.indexOf(r.id) < 0);
  writeStorage(db);
  return syncDelete(table, list).then(() => db[table].length);
}

export function deleteRow(table, id) {
  return deleteRows(table, [id]).then(() => true); }

export function listArticles() {
  return loadRows("articles");
}

export function getArticle(id) {
  return listArticles().find((a) => String(a.id) === String(id)) || null;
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
