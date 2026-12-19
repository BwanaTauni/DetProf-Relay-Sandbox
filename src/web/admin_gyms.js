// Панель «Залы»: название, адрес, описание, порядок и фото в бакете media.

import {
  fetchGyms,
  updateRow,
  insertRow,
  removeRow,
  uploadMedia,
  publicUrl,
} from "./db.js";
import { status, input, label, action, block } from "./admin_form.js";

function fields(gym) {
  return {
    name: input("name", gym.name),
    address: input("address", gym.address),
    description: input("description", gym.description),
    order: input("sort_order", gym.sort_order, "number"),
  };
}

async function saveGym(gym, form, note, refresh) {
  try {
    await updateRow("gyms", gym.id, {
      name: form.name.value.trim(),
      address: form.address.value.trim(),
      description: form.description.value.trim(),
      sort_order: Number(form.order.value) || 0,
    });
    note.textContent = "Зал сохранён.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function uploadPhoto(gym, file, note, refresh) {
  if (!file.files || !file.files.length) {
    note.textContent = "Выберите файл фотографии.";
    return;
  }
  try {
    const path = await uploadMedia(file.files[0], "gyms");
    await updateRow("gyms", gym.id, { photo_url: publicUrl(path) });
    note.textContent = "Фото обновлено.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function dropGym(gym, note, refresh) {
  try {
    await removeRow("gyms", gym.id);
    note.textContent = "Зал удалён.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function gymRow(gym, note, refresh) {
  const form = fields(gym);
  const file = document.createElement("input");
  file.type = "file";
  file.accept = "image/*";
  return block([
    label("Название", form.name),
    label("Адрес", form.address),
    label("Описание", form.description),
    label("Порядок", form.order),
    label("Фотография", file),
    action("Сохранить", () => saveGym(gym, form, note, refresh)),
    action("Загрузить фото", () => uploadPhoto(gym, file, note, refresh)),
    action("Удалить", () => dropGym(gym, note, refresh), "btn btn--ghost"),
  ]);
}

async function addGym(form, note, refresh) {
  const order = form.elements.namedItem("sort_order");
  try {
    await insertRow("gyms", {
      name: form.name.value.trim() || "Новый зал",
      address: form.address.value.trim(),
      description: form.description.value.trim(),
      sort_order: order ? Number(order.value) || 100 : 100,
    });
    note.textContent = "Зал добавлен.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  form.append(label("Название", input("name", "")));
  form.append(label("Адрес", input("address", "")));
  form.append(label("Описание", input("description", "")));
  form.append(label("Порядок", input("sort_order", 100, "number")));
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn";
  add.textContent = "Добавить зал";
  form.append(add);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addGym(form, note, refresh);
  });
  return form;
}

export async function renderGymsAdmin(state, body) {
  body.textContent = "";
  const note = status("", false);
  const refresh = () => renderGymsAdmin(state, body);
  try {
    state.gyms = await fetchGyms();
  } catch (error) {
    body.append(status(`Залы не загрузились: ${error.message}`, true));
    return;
  }
  body.append(status("Фото загружаются в хранилище и видны на сайте сразу.", false));
  state.gyms.forEach((gym) => body.append(gymRow(gym, note, refresh)));
  body.append(addForm(note, refresh));
  body.append(note);
}
