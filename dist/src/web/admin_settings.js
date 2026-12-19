// Панель «Настройки»: название, город, телефон и логотип клуба (бакет media).

import { fetchSettings, updateSettings, uploadMedia, publicUrl } from "./db.js";

const state = { note: null, host: null };

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

function say(text, isError) {
  if (!state.note) { return; }
  state.note.textContent = text;
  state.note.className = isError ? "admin__error" : "admin__hint";
}

function input(name, value) {
  const node = el("input", "search__input");
  node.name = name;
  node.value = value === undefined || value === null ? "" : String(value);
  return node;
}

function field(caption, node) {
  const wrap = el("label", "admin__field");
  wrap.append(el("span", "", caption), node);
  return wrap;
}

function logoPreview(url) {
  if (!url) { return null; }
  const img = el("img", "admin__logo");
  img.src = url.startsWith("http") ? url : publicUrl(url);
  img.alt = "Логотип клуба";
  return img;
}

async function submit(name, city, phone, file) {
  const patch = {
    club_name: name.value.trim(),
    city: city.value.trim(),
    phone: phone.value.trim(),
  };
  if (file.files && file.files.length) {
    const path = await uploadMedia(file.files[0], "logo");
    patch.logo_url = publicUrl(path);
  }
  await updateSettings(patch);
  await render(state.host);
  say("Настройки сохранены.");
}

function form(settings) {
  const box = el("form", "admin__form");
  const name = input("club_name", settings.club_name);
  const city = input("city", settings.city);
  const phone = input("phone", settings.phone);
  const file = el("input", "search__input");
  file.name = "logo_file";
  file.type = "file";
  file.accept = "image/*";
  box.append(field("Название клуба", name), field("Город", city),
    field("Телефон", phone), field("Новый логотип", file));
  const preview = logoPreview(settings.logo_url);
  if (preview) { box.append(preview); }
  const save = el("button", "btn btn-sm btn-primary", "Сохранить настройки");
  save.type = "submit";
  box.append(save);
  box.addEventListener("submit", (event) => {
    event.preventDefault();
    submit(name, city, phone, file).catch((problem) => say(problem.message, true));
  });
  return box;
}

export async function render(host) {
  state.host = host;
  host.textContent = "";
  state.note = el("p", "admin__hint", "");
  let settings = {};
  try {
    settings = await fetchSettings();
  } catch (error) {
    host.append(el("p", "admin__error", `Настройки не загрузились: ${error.message}`));
    return;
  }
  host.append(form(settings || {}), state.note);
}
