/* admin_data.js — вкладка «Залы и расписание»: CRUD и фото в бакет media */
import { el, btn, field, toast, confirmDialog, emptyState } from "./ui.js";
import { insertRow, updateRow, deleteRow, uploadMedia, publicUrl } from "./db.js";
import { DAY_NAMES, avatar } from "./seed.js";

function isDemoSet(rows) {
  return !rows.length || rows[0].__demo === true;
}

function findPhotosHost(opts) {
  return (opts.getData().blocks || []).find((b) => b.module === "gyms_grid") || null;
}

function ensurePhotosHost(opts) {
  const data = opts.getData();
  let host = findPhotosHost(opts);
  if (!host) {
    host = {
      page_id: data.pages[0] ? data.pages[0].id : 1,
      slot: "main",
      module: "gyms_grid",
      title: "Наши залы",
      show_title: true,
      title_color: "",
      bg_tone: "white",
      content_html: "",
      settings: { photos: {} },
      sort_order: 5,
      is_visible: true,
      __demo: true,
    };
    data.blocks.push(host);
  }
  if (!host.settings) host.settings = {};
  if (!host.settings.photos) host.settings.photos = {};
  return host;
}

function gymPhoto(gym, opts) {
  const host = findPhotosHost(opts);
  const path = host && host.settings && host.settings.photos
    ? host.settings.photos[gym.id] : "";
  return path ? publicUrl(path) : "";
}

async function uploadGymPhoto(gym, file, opts) {
  const res = await uploadMedia(file, "gyms");
  if (res.error) {
    toast(res.error, "warn");
    return;
  }
  const host = ensurePhotosHost(opts);
  host.settings.photos[gym.id] = res.data.path;
  if (host.__demo) {
    toast("Фото сохранено: путь в демо-блоке", "ok");
  } else {
    const saved = await updateRow("page_blocks", host.id, { settings: host.settings });
    if (saved.error) {
      toast(saved.error, "warn");
      return;
    }
    toast("Фото зала сохранено", "ok");
  }
  await opts.refresh();
}

async function saveGym(gym, patch, opts) {
  Object.assign(gym, patch);
  if (gym.__demo) {
    toast("Демо-данные: изменение видно в превью", "ok");
    await opts.refresh();
    return;
  }
  const res = await updateRow("gyms", gym.id, patch);
  if (res.error) {
    toast(res.error, "warn");
    return;
  }
  toast("Сохранено", "ok");
  await opts.refresh();
}

async function removeGym(gym, opts) {
  const data = opts.getData();
  if (gym.__demo) {
    data.gyms.splice(data.gyms.indexOf(gym), 1);
    toast("Демо-зал удалён", "ok");
  } else {
    const res = await deleteRow("gyms", gym.id);
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Зал удалён", "ok");
  }
  await opts.refresh();
}

async function addGym(opts, paint) {
  const data = opts.getData();
  const rows = data.gyms || [];
  const draft = {
    name: "Новый зал",
    city: data.settings.city || "",
    address: "",
    sort_order: rows.length + 1,
    __demo: true,
  };
  if (isDemoSet(rows)) {
    data.gyms.push(draft);
    toast("Демо-зал добавлен", "ok");
  } else {
    const res = await insertRow("gyms", {
      name: draft.name, city: draft.city, address: draft.address, sort_order: draft.sort_order,
    });
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Зал добавлен", "ok");
  }
  await opts.refresh();
  paint();
}

function gymCard(gym, opts, paint) {
  const img = el("img", {
    class: "cover",
    attrs: { src: gymPhoto(gym, opts) || avatar(gym.name || "Зал"), alt: gym.name || "Зал" },
  });
  const uploadBtn = btn("Фото зала", "ghost", () => {
    const input = el("input", { attrs: { type: "file", accept: "image/*" } });
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      await uploadGymPhoto(gym, file, opts);
      paint();
    });
    input.click();
  });
  const delBtn = btn("Удалить", "warn", () => {
    confirmDialog("Удалить зал «" + (gym.name || "") + "»?", {
      danger: true, okText: "Удалить", title: "Удаление зала",
    }).then(async (ok) => {
      if (!ok) return;
      await removeGym(gym, opts);
      paint();
    });
  });
  const bind = (key, label) => {
    const input = el("input", { class: "input", attrs: { value: gym[key] || "" } });
    input.addEventListener("change", () => saveGym(gym, { [key]: input.value.trim() }, opts));
    return field(label, input);
  };
  return el("div", { class: "card" }, img,
    el("div", { class: "grid-2" }, bind("name", "Название"), bind("city", "Город")),
    bind("address", "Адрес"),
    el("div", { class: "row" }, uploadBtn, delBtn));
}

function gymsSection(opts) {
  const data = opts.getData();
  const listBox = el("div", { class: "stack" });
  const paint = () => {
    listBox.replaceChildren();
    const rows = [...(data.gyms || [])].sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
    if (!rows.length) {
      listBox.append(emptyState({ title: "Залов пока нет", text: "Добавьте первый зал." }));
    }
    for (const gym of rows) listBox.append(gymCard(gym, opts, paint));
  };
  paint();
  return el("div", { class: "stack" },
    el("div", { class: "row" }, btn("Добавить зал", "primary", () => addGym(opts, paint))),
    listBox);
}

async function saveSchedule(row, patch, opts) {
  Object.assign(row, patch);
  if (row.__demo) {
    toast("Демо-данные: изменение видно в превью", "ok");
    await opts.refresh();
    return;
  }
  const res = await updateRow("schedule", row.id, patch);
  if (res.error) {
    toast(res.error, "warn");
    return;
  }
  toast("Сохранено", "ok");
  await opts.refresh();
}

async function removeSchedule(row, opts) {
  const data = opts.getData();
  if (row.__demo) {
    data.schedule.splice(data.schedule.indexOf(row), 1);
    toast("Демо-занятие удалено", "ok");
  } else {
    const res = await deleteRow("schedule", row.id);
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Занятие удалено", "ok");
  }
  await opts.refresh();
}

async function addSchedule(opts, paint, draft) {
  const data = opts.getData();
  const rows = data.schedule || [];
  const base = {
    gym_id: draft.gym_id,
    day_of_week: draft.day_of_week,
    time_range: draft.time_range || "18:00–19:00",
    group_name: draft.group_name || "Новая группа",
    trainer_name: draft.trainer_name || "",
    sort_order: rows.length + 1,
    __demo: true,
  };
  if (isDemoSet(rows)) {
    data.schedule.push(base);
    toast("Демо-занятие добавлено", "ok");
  } else {
    const res = await insertRow("schedule", {
      gym_id: base.gym_id,
      day_of_week: base.day_of_week,
      time_range: base.time_range,
      group_name: base.group_name,
      trainer_name: base.trainer_name,
      sort_order: base.sort_order,
    });
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Занятие добавлено", "ok");
  }
  await opts.refresh();
  paint();
}

function scheduleRow(row, opts, paint) {
  const bind = (key, label) => {
    const input = el("input", { class: "input", attrs: { value: row[key] || "" } });
    input.addEventListener("change", () => saveSchedule(row, { [key]: input.value.trim() }, opts));
    return field(label, input);
  };
  const daySelect = el("select", { class: "select" });
  for (let d = 1; d <= 7; d += 1) {
    daySelect.append(el("option", { text: DAY_NAMES[d], attrs: { value: d } }));
  }
  daySelect.value = String(row.day_of_week || 1);
  daySelect.addEventListener("change", () => {
    saveSchedule(row, { day_of_week: Number(daySelect.value) }, opts);
  });
  const delBtn = btn("Удалить", "warn", () => {
    confirmDialog("Удалить занятие «" + (row.group_name || "") + "»?", {
      danger: true, okText: "Удалить", title: "Удаление занятия",
    }).then(async (ok) => {
      if (!ok) return;
      await removeSchedule(row, opts);
      paint();
    });
  });
  return el("div", { class: "card" },
    el("div", { class: "row" }, field("День", daySelect), bind("time_range", "Время"), delBtn),
    el("div", { class: "grid-2" },
      bind("group_name", "Группа"),
      bind("trainer_name", "Тренер")));
}

function scheduleToolbar(data, state, opts, paint) {
  const gymSelect = el("select", { class: "select" },
    el("option", { text: "Все залы", attrs: { value: "" } }),
    ...(data.gyms || []).map((g) => el("option", { text: g.name, attrs: { value: g.id } })));
  gymSelect.addEventListener("change", () => {
    state.gym = gymSelect.value;
    paint();
  });
  const daySelect = el("select", { class: "select" });
  daySelect.append(el("option", { text: "Все дни", attrs: { value: "" } }));
  for (let d = 1; d <= 7; d += 1) {
    daySelect.append(el("option", { text: DAY_NAMES[d], attrs: { value: d } }));
  }
  daySelect.addEventListener("change", () => {
    state.day = daySelect.value;
    paint();
  });
  const addBtn = btn("Добавить занятие", "primary", () => {
    addSchedule(opts, paint, {
      gym_id: Number(state.gym) || ((data.gyms[0] || {}).id || 1),
      day_of_week: Number(state.day) || 1,
    });
  });
  return el("div", { class: "row" }, gymSelect, daySelect, addBtn);
}

function scheduleSection(opts) {
  const data = opts.getData();
  const state = { gym: "", day: "" };
  const listBox = el("div", { class: "stack" });
  const paint = () => {
    listBox.replaceChildren();
    const rows = (data.schedule || []).filter((row) => {
      if (state.gym && Number(row.gym_id) !== Number(state.gym)) return false;
      if (state.day && Number(row.day_of_week) !== Number(state.day)) return false;
      return true;
    }).sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
    if (!rows.length) {
      listBox.append(el("p", { class: "muted", text: "Занятий по фильтру нет." }));
    }
    for (const row of rows) listBox.append(scheduleRow(row, opts, paint));
  };
  paint();
  return el("div", { class: "stack" }, scheduleToolbar(data, state, opts, paint), listBox);
}

export function renderGymsTab(opts) {
  return el("div", { class: "stack" },
    el("h3", { text: "Залы" }),
    gymsSection(opts),
    el("h3", { text: "Расписание" }),
    scheduleSection(opts));
}
