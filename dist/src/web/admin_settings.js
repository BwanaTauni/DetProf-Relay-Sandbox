// Настройки клуба: название, телефон, город и логотип в бакете media.

import { fetchSettings, updateSettings, uploadMedia, publicUrl } from "./db.js";

const FIELDS = [
  ["club_name", "Название клуба"],
  ["phone", "Телефон"],
  ["city", "Город"],
];

function field(key, label, value) {
  const wrap = document.createElement("label");
  wrap.className = "admin__field";
  const caption = document.createElement("span");
  caption.textContent = label;
  const input = document.createElement("input");
  input.className = "search__input";
  input.name = key;
  input.value = value || "";
  wrap.append(caption, input);
  return wrap;
}

function status(text, isError) {
  const node = document.createElement("p");
  node.className = isError ? "admin__error" : "admin__hint";
  node.textContent = text;
  return node;
}

function settingsForm(state, settings, note) {
  const form = document.createElement("form");
  form.className = "admin__form";
  FIELDS.forEach(([key, label]) => form.append(field(key, label, settings[key])));
  const save = document.createElement("button");
  save.type = "submit";
  save.className = "btn";
  save.textContent = "Сохранить настройки";
  form.append(save, note);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const patch = {};
    FIELDS.forEach(([key]) => {
      const input = form.elements.namedItem(key);
      patch[key] = input ? input.value.trim() : "";
    });
    try {
      await updateSettings(patch);
      state.settings = Object.assign({}, settings, patch);
      note.textContent = "Сохранено.";
    } catch (error) {
      note.textContent = error.message;
    }
  });
  return form;
}

async function saveLogo(file, preview, note, state, settings) {
  if (!file.files || !file.files.length) {
    note.textContent = "Выберите файл изображения.";
    return;
  }
  try {
    const path = await uploadMedia(file.files[0], "logo");
    const url = publicUrl(path);
    await updateSettings({ logo_url: url });
    settings.logo_url = url;
    preview.src = url;
    preview.hidden = false;
    state.settings = Object.assign({}, settings);
    note.textContent = "Логотип обновлён.";
  } catch (error) {
    note.textContent = error.message;
  }
}

function logoBlock(state, settings) {
  const box = document.createElement("div");
  box.className = "admin__block";
  const title = document.createElement("h3");
  title.textContent = "Логотип клуба";
  const preview = document.createElement("img");
  preview.className = "admin__logo";
  preview.alt = "Текущий логотип";
  preview.hidden = !settings.logo_url;
  if (settings.logo_url) {
    preview.src = publicUrl(settings.logo_url);
  }
  const file = document.createElement("input");
  file.type = "file";
  file.accept = "image/*";
  const note = status("", false);
  const upload = document.createElement("button");
  upload.type = "button";
  upload.className = "btn";
  upload.textContent = "Загрузить логотип";
  upload.addEventListener("click", () => saveLogo(file, preview, note, state, settings));
  box.append(title, preview, file, upload, note);
  return box;
}

export async function renderSettings(state, body) {
  let settings = state.settings || {};
  try {
    settings = await fetchSettings();
    state.settings = settings;
  } catch (error) {
    body.append(status(`Настройки не загрузились: ${error.message}`, true));
    return;
  }
  body.append(settingsForm(state, settings, status("", false)));
  body.append(logoBlock(state, settings));
}
