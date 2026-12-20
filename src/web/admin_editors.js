// Редакторы админки «Магма»: статьи (Quill), залы и расписание, настройки клуба.
// Фото уходит в бакет media через uploadMedia; текст статей правится в Quill.
// Общие UI-хелперы экспортируются для вкладки «Блоки» (admin_blocks.js).

import {
  fetchArticles, fetchGyms, fetchSchedule, fetchSettings,
  insertRow, updateRow, removeRow, updateSettings, uploadMedia,
} from "./db.js";

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) { node.className = className; }
  if (text !== undefined) { node.textContent = text; }
  return node;
}

export function field(label, node) {
  const wrap = el("label", "modal__field");
  wrap.append(el("span", "", label), node);
  return wrap;
}

export function hint(text) {
  return el("p", "admin__hint", text);
}

export function actionButton(label, onClick, ghost) {
  const btn = el("button", ghost ? "btn btn-ghost btn-sm" : "btn btn-primary btn-sm", label);
  btn.type = "button";
  btn.addEventListener("click", onClick);
  return btn;
}

export function select(options, value) {
  const node = el("select", "");
  options.forEach((opt) => {
    const o = el("option", "", opt[1]);
    o.value = opt[0];
    o.selected = opt[0] === value;
    node.append(o);
  });
  return node;
}

const HIDDEN_KEYS = ["id", "created_at", "updated_at"];
const PHOTO_KEYS = ["cover_url", "photo_url", "image_url", "logo_url", "photo", "cover", "logo"];
const LABELS = {
  title: "Заголовок", category: "Категория", content_html: "Текст статьи",
  cover_url: "Обложка", photo_url: "Фото", image_url: "Фото", logo_url: "Логотип",
  name: "Название", address: "Адрес", phone: "Телефон", day_of_week: "День недели (1-7)",
  time: "Время", class_name: "Занятие", trainer: "Тренер", gym: "Зал",
  sort_order: "Порядок", club_name: "Название клуба", city: "Город",
};
const DEFAULTS = {
  articles: { title: "", category: "", content_html: "" },
  gyms: { name: "", address: "", phone: "", sort_order: 0 },
  schedule: { day_of_week: 1, time: "18:30", class_name: "", trainer: "", gym: "" },
  settings: { club_name: "", city: "", phone: "", logo_url: "" },
};

function valueOf(row, key) {
  const value = row[key];
  return value === null || value === undefined ? "" : String(value);
}

function keysOf(row, table) {
  const keys = Object.keys(row)
    .filter((key) => !HIDDEN_KEYS.includes(key) && key.charAt(0) !== "_");
  return keys.length ? keys : Object.keys(DEFAULTS[table] || {});
}

function photoField(draft, key, prefix) {
  const wrap = el("div", "");
  const note = hint(draft[key] ? `Файл: ${draft[key]}` : "Файл не выбран");
  const node = el("input", "");
  node.type = "file";
  node.accept = "image/*";
  node.addEventListener("change", async () => {
    const file = node.files && node.files[0];
    if (!file) { return; }
    try {
      const path = await uploadMedia(file, prefix);
      draft[key] = path;
      note.textContent = `Загружено: ${path}`;
    } catch (error) {
      note.textContent = `Ошибка загрузки: ${error.message}`;
    }
  });
  wrap.append(field(LABELS[key] || key, note), node);
  return wrap;
}

function fieldInput(draft, key, prefix) {
  if (PHOTO_KEYS.includes(key)) {
    return photoField(draft, key, prefix);
  }
  const node = el("input", "");
  node.value = valueOf(draft, key);
  node.addEventListener("change", () => {
    draft[key] = /^\d+$/.test(node.value) ? Number(node.value) : node.value.trim();
  });
  return field(LABELS[key] || key, node);
}

let quillLoader = null;

function loadQuill() {
  if (window.Quill) { return Promise.resolve(window.Quill); }
  if (!quillLoader) {
    quillLoader = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://cdn.jsdelivr.net/npm/quill@2.0.3/dist/quill.min.js";
      script.onload = () => resolve(window.Quill || null);
      script.onerror = () => reject(new Error("Quill не загрузился с CDN"));
      document.head.append(script);
    });
  }
  return quillLoader;
}

async function mountEditor(host, html, attach) {
  const area = el("textarea", "");
  area.value = html || "";
  area.rows = 12;
  host.append(area);
  attach(() => area.value);
  try {
    const Quill = await loadQuill();
    if (!Quill) { throw new Error("Quill недоступен"); }
    host.textContent = "";
    const holder = el("div", "");
    host.append(holder);
    const editor = new Quill(holder, { theme: "snow", placeholder: "Текст статьи" });
    editor.root.innerHTML = html || "";
    attach(() => editor.root.innerHTML);
  } catch (error) {
    host.prepend(hint(`Запасное поле вместо Quill: ${error.message}`));
  }
}

async function saveRow(table, draft, isNew, note, setStatus) {
  try {
    const payload = { ...draft };
    if (table === "settings") {
      delete payload.id;
      await updateSettings(payload);
    } else if (isNew) {
      payload.id = payload.id || `${table}-${Date.now().toString(36)}`;
      await insertRow(table, payload);
    } else {
      await updateRow(table, draft.id, payload);
    }
    note.textContent = "Сохранено.";
    setStatus("Сохранено.");
  } catch (error) {
    note.textContent = `Ошибка сохранения: ${error.message}`;
  }
}

async function deleteRow(table, row, render, root, setStatus) {
  if (!window.confirm("Удалить запись?")) { return; }
  try {
    await removeRow(table, row.id);
    setStatus("Запись удалена.");
    render(root, setStatus);
  } catch (error) {
    setStatus(`Не удалось удалить: ${error.message}`);
  }
}

function buildEditor(root, setStatus, spec, row) {
  const draft = { ...row };
  let getHtml = () => draft.content_html || "";
  const wrap = el("div", "");
  wrap.append(actionButton("Назад к списку", () => spec.render(root, setStatus), true));
  keysOf(draft, spec.table).forEach((key) => {
    if (key === "content_html") {
      const host = el("div", "");
      wrap.append(field(LABELS[key] || key, host));
      mountEditor(host, draft.content_html, (get) => { getHtml = get; });
      return;
    }
    wrap.append(fieldInput(draft, key, spec.table));
  });
  const note = hint("");
  wrap.append(actionButton(spec.saveLabel || "Сохранить", async () => {
    if ("content_html" in draft) { draft.content_html = getHtml(); }
    await saveRow(spec.table, draft, spec.isNew, note, setStatus);
    if (note.textContent.indexOf("Ошибка") !== 0) { spec.render(root, setStatus); }
  }));
  if (!spec.isNew && spec.canDelete !== false) {
    wrap.append(actionButton("Удалить",
      () => deleteRow(spec.table, draft, spec.render, root, setStatus), true));
  }
  wrap.append(note);
  root.textContent = "";
  root.append(wrap);
}

async function renderPicker(root, setStatus, spec, fetchRows, onNew) {
  root.textContent = "";
  root.append(actionButton("Добавить", () => onNew()));
  const list = el("div", "");
  root.append(list);
  try {
    const rows = await fetchRows();
    if (!rows.length) { list.append(hint(spec.empty)); }
    rows.forEach((row) => {
      list.append(actionButton(spec.label(row),
        () => buildEditor(root, setStatus, spec, row), true));
    });
  } catch (error) {
    setStatus(`Список не загрузился: ${error.message}`);
  }
}

async function tableSection(root, table, fetchRows, setStatus, render) {
  const wrap = el("div", "");
  const spec = {
    table: table, render: render, isNew: false,
    label: (row) => row.name || row.class_name || row.title || `запись ${row.id}`,
    empty: "Записей пока нет.",
  };
  wrap.append(actionButton("Добавить запись", () => {
    buildEditor(root, setStatus, { ...spec, isNew: true }, { ...DEFAULTS[table] });
  }));
  try {
    const rows = await fetchRows();
    if (!rows.length) { wrap.append(hint(spec.empty)); }
    rows.forEach((row) => {
      wrap.append(actionButton(spec.label(row),
        () => buildEditor(root, setStatus, spec, row), true));
    });
  } catch (error) {
    wrap.append(hint(`Список не загрузился: ${error.message}`));
  }
  return wrap;
}

export async function renderArticlesTab(root, setStatus) {
  const spec = {
    table: "articles", render: renderArticlesTab, isNew: false,
    label: (row) => row.title || "статья без названия",
    empty: "Статей пока нет.",
  };
  await renderPicker(root, setStatus, spec, fetchArticles, () => {
    buildEditor(root, setStatus, { ...spec, isNew: true }, { ...DEFAULTS.articles });
  });
}

export async function renderGymsScheduleTab(root, setStatus) {
  root.textContent = "";
  root.append(el("h3", "", "Залы"));
  root.append(await tableSection(root, "gyms", fetchGyms, setStatus, renderGymsScheduleTab));
  root.append(el("h3", "", "Расписание"));
  root.append(await tableSection(root, "schedule", fetchSchedule, setStatus, renderGymsScheduleTab));
}

export async function renderSettingsTab(root, setStatus) {
  let data = {};
  try {
    data = (await fetchSettings()) || {};
  } catch (error) {
    setStatus(`Настройки не загрузились: ${error.message}`);
  }
  const spec = {
    table: "settings", render: renderSettingsTab, isNew: false,
    canDelete: false, saveLabel: "Сохранить настройки",
    label: () => "настройки клуба", empty: "Настроек пока нет.",
  };
  buildEditor(root, setStatus, spec, { ...DEFAULTS.settings, ...data });
}
