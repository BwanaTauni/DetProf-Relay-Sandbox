// Слой данных клуба «Магма» через Supabase: кэш в памяти (stale-while-revalidate),
// чтение статей, залов, расписания (с join названий залов), страниц и блоков,
// загрузка медиа в бакет. Схема schedule (time_range, group_name, trainer_name,
// gym_name) добирается по умолчанию: база без новых колонок сайт не роняет.

import { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, MEDIA_BUCKET } from "./config.js";

const TTL_MS = 30000;
let client = null;
const cache = new Map();

export function isConfigured() {
  const urlReady = SUPABASE_URL.startsWith("https://")
    && !SUPABASE_URL.includes("your-project");
  const keyReady = Boolean(SUPABASE_PUBLISHABLE_KEY)
    && !SUPABASE_PUBLISHABLE_KEY.includes("заполните");
  return urlReady && keyReady;
}

export function getClient() {
  if (client) { return client; }
  const factory = globalThis.supabase;
  if (!factory || typeof factory.createClient !== "function") {
    throw new Error("Библиотека Supabase не загрузилась с CDN");
  }
  client = factory.createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
  return client;
}

function invalidate() {
  cache.clear();
}

function refresh(key, loader) {
  const prev = cache.get(key);
  const job = loader().then((data) => {
    cache.set(key, { at: Date.now(), data: data });
    return data;
  }, (problem) => {
    if (prev) { cache.set(key, prev); } else { cache.delete(key); }
    throw problem;
  });
  cache.set(key, { at: prev ? prev.at : 0, data: prev ? prev.data : undefined, job: job });
  return job;
}

function remember(key, loader) {
  const hit = cache.get(key);
  if (hit && hit.job) { return hit.job; }
  if (hit) {
    if (Date.now() - hit.at > TTL_MS) { refresh(key, loader).catch(() => {}); }
    return Promise.resolve(hit.data);
  }
  return refresh(key, loader);
}

function selectAll(table, order) {
  return remember(`${table}:${order || ""}`, async () => {
    const query = getClient().from(table).select("*");
    const { data, error } = order ? await query.order(order) : await query;
    if (error) { throw new Error(`Таблица ${table}: ${error.message}`); }
    return data || [];
  });
}

export const fetchMenu = () => selectAll("menu_items", "sort_order");
export const fetchGyms = () => selectAll("gyms", "sort_order");
export const fetchArticles = () => selectAll("articles", "title");

function isMissingTable(error) {
  const text = `${error.code || ""} ${error.message || ""}`.toLowerCase();
  return text.includes("42p01") || text.includes("pgrst205")
    || text.includes("does not exist") || text.includes("schema cache");
}

// Приводим строку расписания к единому виду: к both schema-колонкам
// (time_range, group_name, trainer_name, gym_name) и alias-полям для визуала.
function normalizeSchedule(row) {
  const item = row || {};
  const timeRange = item.time_range || item.time || "";
  const group = item.group_name || item.class_name || "";
  const trainer = item.trainer_name || item.trainer || "";
  const gymName = item.gym_name
    || (item.gyms && item.gyms.name) || item.gym || "";
  return {
    ...item,
    time_range: timeRange, group_name: group,
    trainer_name: trainer, gym_name: gymName,
    time: timeRange, class_name: group, trainer: trainer, gym: gymName,
  };
}

export function fetchSchedule() {
  return remember("schedule:day_of_week", async () => {
    // join названий залов: gym_id -> gyms.name; alias-поля для отрисовки.
    const { data, error } = await getClient().from("schedule")
      .select("*, gyms(name)")
      .order("day_of_week");
    if (error) {
      if (isMissingTable(error)) {
        console.warn("Магма: таблица schedule ещё не создана");
        return [];
      }
      throw new Error(`Расписание: ${error.message}`);
    }
    return (data || []).map(normalizeSchedule);
  });
}

export function fetchSettings() {
  return remember("settings:1", async () => {
    const { data, error } = await getClient().from("site_settings")
      .select("*").eq("id", 1).maybeSingle();
    if (error) { throw new Error(`Настройки клуба: ${error.message}`); }
    return data || {};
  });
}

export function publicUrl(path) {
  if (!path) { return ""; }
  if (path.startsWith("http")) { return path; }
  const bucket = getClient().storage.from(MEDIA_BUCKET);
  return bucket.getPublicUrl(path).data.publicUrl;
}

export async function isAdmin(email) {
  if (!email) { return false; }
  const { data, error } = await getClient().from("admins")
    .select("email").eq("email", email.toLowerCase()).maybeSingle();
  if (error) { return false; }
  return Boolean(data);
}

export async function signInWithGoogle() {
  const redirect = window.location.origin + window.location.pathname;
  const { error } = await getClient().auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: redirect },
  });
  if (error) { throw new Error(`Вход через Google: ${error.message}`); }
}

export async function signInWithPassword(email, password) {
  const { error } = await getClient().auth
    .signInWithPassword({ email: email, password: password });
  if (error) { throw new Error(`Вход по паролю: ${error.message}`); }
}

export async function signOut() {
  await getClient().auth.signOut();
}

export async function currentSession() {
  const { data } = await getClient().auth.getSession();
  return data ? data.session : null;
}

export function onAuthChange(handler) {
  return getClient().auth.onAuthStateChange((_event, session) => handler(session));
}

export async function uploadMedia(file, prefix) {
  const parts = file.name.split(".");
  const ext = (parts.length > 1 ? parts.pop() : "png").toLowerCase();
  const path = `${prefix}/${Date.now()}.${ext}`;
  const bucket = getClient().storage.from(MEDIA_BUCKET);
  const { error } = await bucket.upload(path, file, { upsert: true, cacheControl: "3600" });
  if (error) { throw new Error(`Загрузка файла: ${error.message}`); }
  return path;
}

async function runWrite(query, action) {
  const { error } = await query;
  if (error) { throw new Error(`${action}: ${error.message}`); }
  invalidate();
}

export function updateRow(table, id, patch) {
  const query = getClient().from(table).update(patch).eq("id", id);
  return runWrite(query, `Сохранение ${table}`);
}

export function removeRow(table, id) {
  const query = getClient().from(table).delete().eq("id", id);
  return runWrite(query, `Удаление ${table}`);
}

export async function insertRow(table, values) {
  const { data, error } = await getClient().from(table)
    .insert(values).select().maybeSingle();
  if (error) { throw new Error(`Добавление ${table}: ${error.message}`); }
  invalidate();
  return data;
}

export function updateSettings(patch) {
  return updateRow("site_settings", 1, patch);
}

function parseSettings(value) {
  if (!value) { return {}; }
  if (typeof value === "object") { return value; }
  try {
    return JSON.parse(value);
  } catch (_problem) {
    return {};
  }
}

function normalizePage(row) {
  const page = row || {};
  return {
    ...page,
    id: page.id || page.slug || "",
    slug: page.slug || "",
    title: page.title || "",
    section: page.section || "",
    sort_order: Number.isFinite(page.sort_order) ? page.sort_order : 0,
    is_visible: page.is_visible !== false,
  };
}

function normalizeBlock(row) {
  const block = row || {};
  return {
    ...block,
    id: block.id || "",
    route: block.route || "",
    page_id: block.page_id || "",
    slot: block.slot || "main",
    module: block.module || "rich_text",
    title: block.title || "",
    show_title: block.show_title !== false,
    title_color: block.title_color || "#0284c7",
    bg_tone: block.bg_tone || "white",
    content_html: block.content_html || "",
    settings: parseSettings(block.settings),
    sort_order: Number.isFinite(block.sort_order) ? block.sort_order : 0,
    is_visible: block.is_visible !== false,
  };
}

export function fetchPages(section) {
  return remember(`pages:${section || "all"}`, async () => {
    const { data, error } = await getClient().from("pages")
      .select("*").order("sort_order");
    if (error) { throw new Error(`Страницы: ${error.message}`); }
    const pages = (data || []).map(normalizePage);
    if (!section) { return pages; }
    return pages.filter((page) => !page.section || page.section === section);
  });
}

export function fetchPage(slug) {
  return remember(`page:${slug}`, async () => {
    const { data, error } = await getClient().from("pages")
      .select("*").eq("slug", slug).maybeSingle();
    if (error) { throw new Error(`Страница ${slug}: ${error.message}`); }
    return data ? normalizePage(data) : null;
  });
}

export async function upsertPage(values) {
  const { data, error } = await getClient().from("pages")
    .upsert(values, { onConflict: "slug" }).select().maybeSingle();
  if (error) { throw new Error(`Сохранение страницы: ${error.message}`); }
  invalidate();
  return data;
}

export function deletePage(slug) {
  const query = getClient().from("pages").delete().eq("slug", slug);
  return runWrite(query, "Удаление страницы");
}

export function fetchPageBlocks(route, all) {
  return remember(`blocks:${route || ""}:${all ? "all" : "public"}`, async () => {
    const { data, error } = await getClient().from("page_blocks")
      .select("*").order("sort_order");
    if (error) {
      if (isMissingTable(error)) {
        console.warn("Магма: таблица page_blocks ещё не создана");
        return [];
      }
      throw new Error(`Блоки страницы: ${error.message}`);
    }
    const blocks = (data || []).map(normalizeBlock);
    if (all || !route) { return blocks; }
    const short = route.replace(/^page-/, "");
    return blocks.filter((block) => block.route === route
      || block.page_id === route || block.page_id === `page-${short}`);
  });
}

export function fetchAllPageBlocks() {
  return fetchPageBlocks("", true);
}
