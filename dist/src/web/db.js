// Демо-база Magma (Sandbox Demo DB mode).
// Данные живут в localStorage, старт — из seed.js, сброс — из админки.
import { CONFIG } from "./config.js";
import { SEED } from "./seed.js";

const TABLES = ["articles", "clubs", "team"];

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function readStorage() {
  try {
    const raw = window.localStorage.getItem(CONFIG.storageKey);
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

function writeStorage(db) {
  window.localStorage.setItem(CONFIG.storageKey, JSON.stringify(db));
}

export function getDB() {
  const stored = readStorage();
  if (stored && stored.pages) return stored;
  const fresh = clone(SEED);
  writeStorage(fresh);
  return fresh;
}

export function saveDB(db) {
  writeStorage(db);
  return db;
}

export function resetDB() {
  const fresh = clone(SEED);
  writeStorage(fresh);
  window.localStorage.removeItem(CONFIG.sessionKey);
  return fresh;
}

export function getSettings() {
  return clone(getDB().settings || {});
}

export function setSetting(key, value) {
  const db = getDB();
  db.settings = db.settings || {};
  db.settings[key] = value;
  saveDB(db);
  return clone(db.settings);
}

// Строковое хранилище (совместимо с прежним inline_edit.js):
// loadRows("articles"), updateRow("clubs", "c1", {...}).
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

export function listArticles() {
  return loadRows("articles");
}

export function listClubs() {
  return loadRows("clubs");
}

export function listTeam() {
  return loadRows("team");
}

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

// Демо-вход админа: сверка с CONFIG.demoAdmin, сессия — флаг в localStorage.
export function verifyAdmin(login, password) {
  const cred = CONFIG.demoAdmin || {};
  return String(login) === String(cred.login) &&
    String(password) === String(cred.password);
}

export function isAdmin() {
  return window.localStorage.getItem(CONFIG.sessionKey) === "1";
}

export function setAdmin(flag) {
  if (flag) window.localStorage.setItem(CONFIG.sessionKey, "1");
  else window.localStorage.removeItem(CONFIG.sessionKey);
  return Boolean(flag);
}

export function getDemoCreds() {
  return clone(CONFIG.demoAdmin || {});
}
