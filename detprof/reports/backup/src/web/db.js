/* db.js — Supabase-клиент, кэш с TTL, загрузчики таблиц, CRUD, вход и медиа */
import {
  SUPABASE_URL,
  SUPABASE_PUBLISHABLE_KEY,
  MEDIA_BUCKET,
  ADMIN_HASH,
  CLUB_FALLBACK,
} from "./config.js";

export const ADMIN_PATH = ADMIN_HASH;
export const FALLBACK = CLUB_FALLBACK;
export const BUCKET = MEDIA_BUCKET;

const TTL = 30000;
const cache = new Map();
let client = null;
let bootFailed = false;

export function initClient() {
  if (client) return client;
  if (bootFailed) return null;
  try {
    const make = window.supabase && window.supabase.createClient;
    if (typeof make !== "function") throw new Error("библиотека supabase-js не загрузилась");
    client = make(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
  } catch (err) {
    bootFailed = true;
    client = null;
  }
  return client;
}

export function dbUp() {
  return Boolean(initClient());
}

export function invalidate(prefix) {
  for (const key of [...cache.keys()]) {
    if (!prefix || key.startsWith(prefix)) cache.delete(key);
  }
}

function friendly(err) {
  const msg = String((err && err.message) || err || "");
  if (/rls|row level|permission|policy/i.test(msg)) {
    return "Недостаточно прав: изменять данные может только администратор.";
  }
  if (/fetch|network|failed to/i.test(msg)) return "Нет связи с базой. Попробуйте позже.";
  return msg ? "Ошибка: " + msg : "Неизвестная ошибка.";
}

async function fetchRows(table, opts) {
  const sb = initClient();
  if (!sb) return null;
  try {
    let q = sb.from(table).select(opts.select || "*");
    if (opts.visible) q = q.eq("is_visible", true);
    if (opts.filters) {
      for (const [col, val] of Object.entries(opts.filters)) q = q.eq(col, val);
    }
    if (opts.order !== false) {
      q = q.order(opts.order || "sort_order", { ascending: true }).order("id", { ascending: true });
    }
    const { data, error } = await q;
    if (error) return null;
    return data || [];
  } catch (err) {
    return null;
  }
}

export async function loadRows(table, opts = {}) {
  const order = opts.order === false ? "-" : (opts.order || "sort_order");
  const key = [table, opts.select || "*", order, opts.visible ? "v" : "",
    JSON.stringify(opts.filters || {})].join("|");
  const hit = cache.get(key);
  const sb = initClient();
  if (hit && Date.now() - hit.at < TTL) return hit.rows;
  if (hit && !sb) return hit.rows;
  if (!sb) return [];
  if (hit) {
    fetchRows(table, opts).then((rows) => {
      if (rows) cache.set(key, { rows, at: Date.now() });
    });
    return hit.rows;
  }
  const rows = await fetchRows(table, opts);
  if (rows) {
    cache.set(key, { rows, at: Date.now() });
    return rows;
  }
  return [];
}

export function loadSettings() {
  return loadRows("site_settings", { select: "id, club_name, logo_url, phone, city", order: "id" });
}

export function loadMenu() {
  return loadRows("menu_items", { select: "id, title, href, sort_order, is_visible", visible: true });
}

export function loadGyms() {
  return loadRows("gyms", { select: "id, name, city, address, sort_order" });
}

export function loadSchedule() {
  return loadRows("schedule", {
    select: "id, gym_id, day_of_week, time_range, group_name, trainer_name, sort_order",
  });
}

export function loadArticles() {
  return loadRows("articles", { select: "id, title, category, content_html, sort_order" });
}

export function loadPages(visible = true) {
  return loadRows("pages", {
    select: "id, slug, title, sort_order, is_visible",
    visible: Boolean(visible),
  });
}

export function loadBlocks(visible = true) {
  return loadRows("page_blocks", {
    select: "id, page_id, slot, module, title, show_title, title_color, bg_tone," +
      " content_html, settings, sort_order, is_visible",
    visible: Boolean(visible),
  });
}

export async function updateRow(table, id, patch) {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const { error } = await sb.from(table).update(patch).eq("id", id);
    if (error) return { error: friendly(error) };
    invalidate(table);
    return { data: true };
  } catch (err) {
    return { error: friendly(err) };
  }
}

export async function insertRow(table, row) {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const { data, error } = await sb.from(table).insert(row).select();
    if (error) return { error: friendly(error) };
    invalidate(table);
    return { data: (data || [])[0] || null };
  } catch (err) {
    return { error: friendly(err) };
  }
}

export async function deleteRow(table, id) {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const { error } = await sb.from(table).delete().eq("id", id);
    if (error) return { error: friendly(error) };
    invalidate(table);
    return { data: true };
  } catch (err) {
    return { error: friendly(err) };
  }
}

export async function isAdmin() {
  const sb = initClient();
  if (!sb) return false;
  try {
    const { data } = await sb.auth.getSession();
    if (!data || !data.session) return false;
    const res = await sb.rpc("is_admin");
    return !res.error && res.data === true;
  } catch (err) {
    return false;
  }
}

export async function signIn(email, password) {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const { data, error } = await sb.auth.signInWithPassword({ email, password });
    if (error) return { error: friendly(error) };
    invalidate("");
    return { data };
  } catch (err) {
    return { error: friendly(err) };
  }
}

export async function signOut() {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const { error } = await sb.auth.signOut();
    if (error) return { error: friendly(error) };
    invalidate("");
    return { data: true };
  } catch (err) {
    return { error: friendly(err) };
  }
}

export async function sendReset(email) {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const { error } = await sb.auth.resetPasswordForEmail(email);
    if (error) return { error: friendly(error) };
    return { data: true };
  } catch (err) {
    return { error: friendly(err) };
  }
}

export function publicUrl(path) {
  const sb = initClient();
  if (!sb || !path) return "";
  try {
    const { data } = sb.storage.from(BUCKET).getPublicUrl(path);
    return (data && data.publicUrl) || "";
  } catch (err) {
    return "";
  }
}

export async function uploadMedia(file, folder) {
  const sb = initClient();
  if (!sb) return { error: "База недоступна: нет подключения к сайту." };
  try {
    const safe = String(file.name || "file").replace(/[^\w.-]+/g, "_");
    const path = (folder || "uploads") + "/" + Date.now() + "-" + safe;
    const { error } = await sb.storage.from(BUCKET).upload(path, file, { upsert: true });
    if (error) return { error: friendly(error) };
    const { data } = sb.storage.from(BUCKET).getPublicUrl(path);
    return { data: { path, url: (data && data.publicUrl) || "" } };
  } catch (err) {
    return { error: friendly(err) };
  }
}
