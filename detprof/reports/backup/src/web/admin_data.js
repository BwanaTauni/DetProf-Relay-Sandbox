// Данные панели администратора Magma: вкладки, поля, операции с контентом.
import { CONFIG } from "./config.js";
import { BLOCK_TYPES } from "./blocks.js";
import {
  getDB,
  saveDB,
  resetDB,
  loadRows,
  updateRow,
  setSetting,
  getDemoCreds,
  verifyAdmin,
  isAdmin,
  setAdmin,
  addBlock,
  removeBlock,
  moveBlock,
  updateBlockProps,
  getPageBlocks
} from "./db.js";

export const PAGES = [
  { id: "home", title: "Главная" },
  { id: "team", title: "Команда" },
  { id: "clubs", title: "Клубы" },
  { id: "articles", title: "Статьи" }
];

export const TABS = [
  { id: "builder", label: "Конструктор" },
  { id: "articles", label: "Статьи" },
  { id: "clubs", label: "Клубы" },
  { id: "team", label: "Команда" },
  { id: "look", label: "Оформление" }
];

export const CONTENT = {
  articles: {
    fields: [
      { key: "title", label: "Заголовок" },
      { key: "date", label: "Дата (ГГГГ-ММ-ДД)" },
      { key: "tag", label: "Рубрика" },
      { key: "lead", label: "Лид" },
      { key: "body", label: "Текст" }
    ]
  },
  clubs: {
    fields: [
      { key: "name", label: "Название" },
      { key: "schedule", label: "Расписание" },
      { key: "members", label: "Участников" },
      { key: "note", label: "Заметка" }
    ]
  },
  team: {
    fields: [
      { key: "name", label: "Имя" },
      { key: "role", label: "Роль" },
      { key: "initials", label: "Инициалы" }
    ]
  }
};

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

export function listRows(table) {
  return loadRows(table);
}

export function saveRow(table, id, patch) {
  return updateRow(table, id, patch);
}

function nextRowId(db, table, prefix) {
  let max = 0;
  const re = new RegExp("^" + prefix + "(\\d+)$");
  for (const row of db[table] || []) {
    const m = re.exec(row.id || "");
    if (m) max = Math.max(max, Number(m[1]));
  }
  return prefix + (max + 1);
}

export function addRow(table) {
  const conf = CONTENT[table];
  if (!conf) return null;
  const db = getDB();
  db[table] = db[table] || [];
  const prefix = { articles: "a", clubs: "c", team: "t" }[table] || "r";
  const row = { id: nextRowId(db, table, prefix) };
  for (const f of conf.fields) row[f.key] = "";
  if (table === "clubs") row.members = 0;
  db[table].push(row);
  saveDB(db);
  return row;
}

export function dropRow(table, id) {
  const db = getDB();
  db[table] = (db[table] || []).filter((r) => r.id !== id);
  saveDB(db);
  return (db[table] || []).length;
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
