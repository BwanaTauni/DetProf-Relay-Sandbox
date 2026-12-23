// admin_data.js — модель данных админки: 8 таблиц Supabase Studio + темы.
// Строки: articles/gyms/menu_items/page_blocks/pages/schedule/site_settings,
// admins — только чтение. Таблица gyms соответствует клубам, menu_items
// несёт пункты меню (kind=link) и людей команды (kind=person).
const CONFIG = { accentPresets: ["#2563eb", "#0284c7", "#059669", "#7c3aed", "#dc2626"] };
import { BLOCK_TYPES } from "./blocks.js";
import {
  getDB,
  saveDB,
  resetDB,
  setSetting,
  getDemoCreds,
  verifyAdmin,
  isAdmin,
  setAdmin,
  addBlock,
  removeBlock,
  moveBlock,
  updateBlockProps,
  updateRow,
  getPageBlocks
} from "./db.js";

export const PAGES = [
  { id: "home", title: "Главная" },
  { id: "team", title: "Команда" },
  { id: "clubs", title: "Клубы" },
  { id: "articles", title: "Статьи" }
];

export const TABLES = [
  { name: "articles", icon: "▤", title: "Статьи",
    desc: "лента, рубрики, авторы",
    fallbackCols: ["id", "title", "tag", "date", "author", "body", "lead"] },
  { name: "gyms", icon: "▣", title: "Клубы",
    desc: "залы, адреса, участники",
    fallbackCols: ["id", "name", "schedule", "members", "note"] },
  { name: "schedule", icon: "◷", title: "Расписание",
    desc: "дни, занятия, тренеры",
    fallbackCols: ["id", "day", "lesson", "time", "coach"] },
  { name: "menu_items", icon: "☰", title: "Команда и меню",
    desc: "тренеры, роли, ссылки",
    fallbackCols: ["id", "kind", "name", "role", "label", "href"] },
  { name: "page_blocks", icon: "▦", title: "Конструктор страниц",
    desc: "блоки и их содержимое",
    fallbackCols: ["id", "page", "type", "ord", "props"] },
  { name: "site_settings", icon: "⚙", title: "Настройки и тема",
    desc: "акценты, ссылки, контакты",
    fallbackCols: ["key", "value"] },
  { name: "admins", icon: "◉", title: "Администраторы",
    desc: "доступ к панели",
    fallbackCols: ["id", "email", "created_at"] },
  { name: "pages", icon: "▥", title: "Страницы (служебная)",
    desc: "структура страниц",
    fallbackCols: ["id", "blocks"] }
];

const CORE_PAGES = ["home", "team", "clubs", "articles"];

export function dbStatus() {
  const cfg = window.MAGMA_CONFIG_LOCAL || {};
  const cloud = Boolean(cfg.SUPABASE_URL && cfg.SUPABASE_PUBLISHABLE_KEY);
  return { ok: true,
    label: cloud ? "Supabase: подключено" : "Демо-данные: локально" };
}

export function overviewCounts() {
  let blocks = 0;
  for (const page of CORE_PAGES) blocks += pageBlocks(page).length;
  return { articles: tableRows("articles").length,
    gyms: tableRows("gyms").length, blocks: blocks };
}

export function accentPresets() {
  return (CONFIG.accentPresets || []).slice();
}

export function demoCreds() {
  return getDemoCreds();
}

export function checkAdmin(login, password) {
  return verifyAdmin(login, password);
}

export function adminNow() {
  return isAdmin();
}

export function adminIn() {
  return setAdmin(true);
}

export function adminOut() {
  return setAdmin(false);
}

export function saveAccent(color) {
  return setSetting("accent", color);
}

export function resetDemo() {
  return resetDB();
}

// ——— тема админки по email (контракт themes.css) ———
export function themeGet(email) {
  try {
    return window.localStorage.getItem("magma_theme::" + email) || "dark";
  } catch (e) {
    return "dark";
  }
}

export function themeSet(email, theme) {
  try {
    window.localStorage.setItem("magma_theme::" + email, theme);
  } catch (e) {
    /* нет хранилища — держим тему в памяти сессии */
  }
  return theme;
}

// ——— блоки страниц (конструктор) ———
export function blockCatalog() {
  return Object.keys(BLOCK_TYPES).map((type) => ({
    type: type,
    label: (BLOCK_TYPES[type] || {}).label || type
  }));
}

export function blockFields(type) {
  return ((BLOCK_TYPES[type] || {}).fields || []).slice();
}

export function blockDefaults(type) {
  const src = (BLOCK_TYPES[type] || {}).defaults || {};
  return JSON.parse(JSON.stringify(src));
}

export function pageBlocks(pageId) {
  return getPageBlocks(pageId);
}

export function addPageBlock(pageId, type, index) {
  const block = addBlock(pageId, type, index);
  if (block) updateBlockProps(pageId, block.id, blockDefaults(type));
  return block;
}

export function dropPageBlock(pageId, blockId) {
  return removeBlock(pageId, blockId);
}

export function movePageBlock(pageId, from, to) {
  return moveBlock(pageId, from, to);
}

export function saveBlockProps(pageId, blockId, props) {
  return updateBlockProps(pageId, blockId, props);
}

// ——— строки таблиц Studio ———
function adminRows() {
  const cred = getDemoCreds();
  return [{
    id: "adm1",
    email: String(cred.login || "admin"),
    created_at: "демо-вход (локальный)"
  }];
}

function navList(db, create) {
  if (!db.rail) db.rail = {};
  if (!Array.isArray(db.rail.nav)) {
    if (!create) return [];
    db.rail.nav = [];
  }
  return db.rail.nav;
}

function menuRows(db) {
  const out = [];
  for (const t of db.team || []) {
    out.push(Object.assign({}, t, { kind: "person" }));
  }
  for (const n of navList(db, false)) {
    out.push(Object.assign({}, n, { kind: "link" }));
  }
  return out;
}

function blockGridRows(db) {
  const out = [];
  for (const page of Object.keys(db.pages || {})) {
    (db.pages[page] || []).forEach((b, i) => {
      const props = b.props || {};
      out.push({
        id: b.id,
        page: page,
        type: b.type,
        ord: i,
        title: props.title || "",
        text: props.text || props.body || props.lead || ""
      });
    });
  }
  return out;
}

function pageGridRows(db) {
  return Object.keys(db.pages || {}).map((id) => {
    return { id: id, blocks: (db.pages[id] || []).length };
  });
}

function settingsRows(db) {
  const s = db.settings || {};
  return Object.keys(s).map((key) => {
    const v = s[key];
    return {
      id: key,
      key: key,
      value: typeof v === "string" ? v : JSON.stringify(v)
    };
  });
}

export function tableRows(name) {
  const db = getDB();
  if (name === "admins") return adminRows();
  if (name === "articles") return (db.articles || []).map((r) =>
    Object.assign({ title: "", tag: "", date: "", author: "",
      body: "", lead: "" }, r));
  if (name === "gyms") return (db.clubs || []).map((r) =>
    Object.assign({ name: "", schedule: "", members: 0, note: "" }, r));
  if (name === "menu_items") return menuRows(db);
  if (name === "page_blocks") return blockGridRows(db);
  if (name === "pages") return pageGridRows(db);
  if (name === "schedule") return (db.schedule || []).slice();
  if (name === "site_settings") return settingsRows(db);
  return [];
}

export function tableCols(name) {
  const seen = ["id"];
  for (const r of tableRows(name)) {
    for (const k of Object.keys(r)) {
      if (seen.indexOf(k) < 0) seen.push(k);
    }
  }
  const def = TABLES.find((t) => t.name === name) || {};
  return seen.length > 1 ? seen : (def.fallbackCols || ["id"]).slice();
}

function genId(prefix, ids) {
  let max = 0;
  const re = new RegExp("^" + prefix + "(\\d+)$");
  for (const id of ids || []) {
    const m = re.exec(id || "");
    if (m) max = Math.max(max, Number(m[1]));
  }
  return prefix + (max + 1);
}

function setMenuCell(id, key, value) {
  if (key === "kind") return false;
  const db = getDB();
  const person = (db.team || []).find((r) => r.id === id);
  if (person) {
    person[key] = value;
    saveDB(db);
    return true;
  }
  const link = navList(db, true).find((r) => r.id === id);
  if (link) {
    link[key] = value;
    saveDB(db);
    return true;
  }
  return false;
}

function setBlockCell(id, key, value) {
  const db = getDB();
  for (const page of Object.keys(db.pages || {})) {
    const list = db.pages[page] || [];
    const b = list.find((x) => x.id === id);
    if (!b) continue;
    if (key === "type") b.type = value;
    else if (key === "page") return false;
    else if (key === "ord") {
      const at = Math.max(0, Math.min(Number(value), list.length - 1));
      list.splice(list.indexOf(b), 1);
      list.splice(at, 0, b);
    } else if (key === "title") {
      b.props = b.props || {};
      b.props.title = value;
    } else if (key === "text") {
      b.props = b.props || {};
      if (b.props.text !== undefined) b.props.text = value;
      else if (b.props.body !== undefined) b.props.body = value;
      else if (b.props.lead !== undefined) b.props.lead = value;
      else b.props.text = value;
    } else if (key === "props") {
      try {
        b.props = JSON.parse(value);
      } catch (e) {
        return false;
      }
    } else return false;
    saveDB(db);
    return true;
  }
  return false;
}

const UI_TABLE = { gyms: "clubs" };

export function setCell(name, id, key, value) {
  if (key === "id" || name === "admins" || name === "pages") {
    return Promise.resolve(false);
  }
  if (name === "menu_items") {
    return Promise.resolve(setMenuCell(id, key, value));
  }
  if (name === "page_blocks") {
    return Promise.resolve(setBlockCell(id, key, value));
  }
  if (name === "site_settings") {
    if (key !== "value") return Promise.resolve(false);
    setSetting(id, value);
    return Promise.resolve(true);
  }
  const table = UI_TABLE[name] || name;
  const rows = getDB()[name] || [];
  const rec = rows.find((r) => String(r.id) === String(id));
  if (!rec) return Promise.resolve(false);
  return updateRow(table, rec.id, { [key]: value }).then((row) => Boolean(row));
}

export function insertTableRow(name, extra) {
  const db = getDB();
  if (name === "articles") {
    const row = {
      id: genId("a", (db.articles || []).map((r) => r.id)),
      title: "Новая статья", tag: "", date: "", author: "",
      body: "", lead: ""
    };
    db.articles = db.articles || [];
    db.articles.push(row);
    saveDB(db);
    return row;
  }
  if (name === "gyms") {
    const row = {
      id: genId("c", (db.clubs || []).map((r) => r.id)),
      name: "Новый клуб", schedule: "", members: 0, note: ""
    };
    db.clubs = db.clubs || [];
    db.clubs.push(row);
    saveDB(db);
    return row;
  }
  if (name === "schedule") {
    const row = {
      id: genId("s", (db.schedule || []).map((r) => r.id)),
      day: "", lesson: "", time: "", coach: ""
    };
    db.schedule = db.schedule || [];
    db.schedule.push(row);
    saveDB(db);
    return row;
  }
  return insertSpecial(name, extra, db);
}

function insertSpecial(name, extra, db) {
  if (name === "menu_items") {
    const nav = navList(db, true);
    const row = {
      id: genId("m", nav.map((r) => r.id)),
      kind: "link", label: "Новый пункт", href: "#home"
    };
    nav.push(row);
    saveDB(db);
    return row;
  }
  if (name === "page_blocks") {
    return addPageBlock(extra || "home", "text", 999);
  }
  if (name === "pages") {
    const id = genId("page", Object.keys(db.pages || {}));
    db.pages = db.pages || {};
    db.pages[id] = [];
    saveDB(db);
    return { id: id, blocks: 0 };
  }
  if (name === "site_settings") {
    const key = genId("set", Object.keys(db.settings || {}));
    setSetting(key, "");
    return { id: key, key: key, value: "" };
  }
  return null;
}

function deleteSpecial(name, id, db) {
  if (name === "pages") {
    if (CORE_PAGES.indexOf(id) >= 0 || !db.pages || !db.pages[id]) {
      return false;
    }
    delete db.pages[id];
    saveDB(db);
    return true;
  }
  if (name === "menu_items") {
    if ((db.team || []).some((r) => r.id === id)) {
      db.team = db.team.filter((r) => r.id !== id);
      saveDB(db);
      return true;
    }
    const nav = navList(db, true);
    const at = nav.findIndex((r) => r.id === id);
    if (at < 0) return false;
    nav.splice(at, 1);
    saveDB(db);
    return true;
  }
  if (name === "page_blocks") {
    for (const page of Object.keys(db.pages || {})) {
      if ((db.pages[page] || []).some((b) => b.id === id)) {
        removeBlock(page, id);
        return true;
      }
    }
    return false;
  }
  if (name === "site_settings") {
    if (id === "accent" || !db.settings || !(id in db.settings)) return false;
    delete db.settings[id];
    saveDB(db);
    return true;
  }
  return false;
}

function deleteOne(name, id) {
  const db = getDB();
  if (name === "admins") return false;
  if (name === "pages" || name === "menu_items" ||
    name === "page_blocks" || name === "site_settings") {
    return deleteSpecial(name, id, db);
  }
  const arr = name === "gyms" ? db.clubs : db[name];
  const at = (arr || []).findIndex((r) => r.id === id);
  if (at < 0) return false;
  arr.splice(at, 1);
  saveDB(db);
  return true;
}

export function deleteTableRows(name, ids) {
  let n = 0;
  for (const id of ids || []) {
    if (deleteOne(name, id)) n++;
  }
  return n;
}
