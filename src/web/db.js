// Доступ к данным клуба через Supabase.
// Чтение открыто всем, запись разрешают только политики безопасности базы.

import { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, MEDIA_BUCKET } from "./config.js";

let client = null;

export function isConfigured() {
  const urlReady = SUPABASE_URL.startsWith("https://")
    && !SUPABASE_URL.includes("your-project");
  const keyReady = Boolean(SUPABASE_PUBLISHABLE_KEY)
    && !SUPABASE_PUBLISHABLE_KEY.includes("заполните");
  return urlReady && keyReady;
}

export function getClient() {
  if (client) {
    return client;
  }
  const factory = globalThis.supabase;
  if (!factory || typeof factory.createClient !== "function") {
    throw new Error("Библиотека Supabase не загрузилась с CDN");
  }
  client = factory.createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY);
  return client;
}

async function selectAll(table, order) {
  const query = getClient().from(table).select("*");
  const { data, error } = order ? await query.order(order) : await query;
  if (error) {
    throw new Error(`Таблица ${table}: ${error.message}`);
  }
  return data || [];
}

export function fetchMenu() {
  return selectAll("menu_items", "sort_order");
}

export function fetchGyms() {
  return selectAll("gyms", "sort_order");
}

export function fetchSchedule() {
  return selectAll("schedule", "day_of_week");
}

export function fetchArticles() {
  return selectAll("articles", "title");
}

export async function fetchSettings() {
  const { data, error } = await getClient()
    .from("site_settings")
    .select("*")
    .eq("id", 1)
    .maybeSingle();
  if (error) {
    throw new Error(`Настройки клуба: ${error.message}`);
  }
  return data || {};
}

export function publicUrl(path) {
  if (!path) {
    return "";
  }
  if (path.startsWith("http")) {
    return path;
  }
  const bucket = getClient().storage.from(MEDIA_BUCKET);
  return bucket.getPublicUrl(path).data.publicUrl;
}

export async function isAdmin(email) {
  if (!email) {
    return false;
  }
  const { data, error } = await getClient()
    .from("admins")
    .select("email")
    .eq("email", email.toLowerCase())
    .maybeSingle();
  if (error) {
    return false;
  }
  return Boolean(data);
}

export async function signInWithGoogle() {
  const redirect = window.location.origin + window.location.pathname;
  const { error } = await getClient().auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: redirect },
  });
  if (error) {
    throw new Error(`Вход через Google: ${error.message}`);
  }
}

export async function signInWithPassword(email, password) {
  const { error } = await getClient()
    .auth
    .signInWithPassword({ email: email, password: password });
  if (error) {
    throw new Error(`Вход по паролю: ${error.message}`);
  }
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
  const { error } = await bucket.upload(path, file, {
    upsert: true,
    cacheControl: "3600",
  });
  if (error) {
    throw new Error(`Загрузка файла: ${error.message}`);
  }
  return path;
}

async function runWrite(query, action) {
  const { error } = await query;
  if (error) {
    throw new Error(`${action}: ${error.message}`);
  }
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
  const { data, error } = await getClient()
    .from(table)
    .insert(values)
    .select()
    .maybeSingle();
  if (error) {
    throw new Error(`Добавление ${table}: ${error.message}`);
  }
  return data;
}

export function updateSettings(patch) {
  return updateRow("site_settings", 1, patch);
}

export async function fetchPages(section) {
  const base = getClient().from("pages").select("*").order("sort_order");
  const query = section ? base.eq("section", section) : base;
  const { data, error } = await query;
  if (error) {
    throw new Error(`Страницы: ${error.message}`);
  }
  return data || [];
}

export async function fetchPage(slug) {
  const { data, error } = await getClient()
    .from("pages")
    .select("*")
    .eq("slug", slug)
    .maybeSingle();
  if (error) {
    throw new Error(`Страница ${slug}: ${error.message}`);
  }
  return data || null;
}

export async function upsertPage(values) {
  const { data, error } = await getClient()
    .from("pages")
    .upsert(values, { onConflict: "slug" })
    .select()
    .maybeSingle();
  if (error) {
    throw new Error(`Сохранение страницы: ${error.message}`);
  }
  return data;
}

export function deletePage(slug) {
  const query = getClient().from("pages").delete().eq("slug", slug);
  return runWrite(query, "Удаление страницы");
}
