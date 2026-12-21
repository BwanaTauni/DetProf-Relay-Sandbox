/* admin.js — модалка «Управление»: блоки страниц, вкладки, живое превью */
import { el, btn, field, toast, openModal, emptyState, skeleton } from "./ui.js";
import { updateRow, insertRow, deleteRow, signOut } from "./db.js";
import { DAY_NAMES } from "./seed.js";

// Подтверждение с корректным порядком: resolve ПЕРЕД закрытием модалки,
// иначе onClose отменяет ответ (способ, которым ui.confirmDialog ломает OK).
export function confirmAction(message, opts = {}) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (value) => {
      if (done) return;
      done = true;
      resolve(value);
    };
    const okBtn = btn(opts.okText || "Подтвердить", opts.danger ? "warn" : "primary", () => {
      finish(true);
      modal.close();
    });
    const cancelBtn = btn("Отмена", "ghost", () => {
      finish(false);
      modal.close();
    });
    const content = el("div", { class: "stack" },
      el("p", { text: message }),
      el("div", { class: "row" }, okBtn, cancelBtn));
    const modal = openModal({ title: opts.title || "Подтверждение", content,
      onClose: () => finish(false) });
    okBtn.focus();
  });
}

const MODULES = [
  ["hero", "Баннер"],
  ["stats", "Цифры"],
  ["gyms_grid", "Сетка залов"],
  ["trainers_grid", "Сетка тренеров"],
  ["schedule_table", "Таблица расписания"],
  ["schedule_cards", "Карточки расписания"],
  ["articles_reader", "Список статей"],
  ["rich_text", "Текстовый блок"],
  ["awards", "Достижения"],
  ["contacts", "Контакты"],
  ["custom", "Кастомный код"],
];

const PALETTE = ["#c2410c", "#9a3412", "#1c1917", "#57534e", "#047857", "#b45309"];

// Номер активной вкладки: загрузка пишет контент только для текущей вкладки.
let tabSeq = 0;

export function openAdmin(opts) {
  const tabs = [
    ["club", "Клуб и меню"],
    ["blocks", "Блоки страниц"],
    ["data", "Залы и расписание"],
    ["content", "Тренеры и статьи"],
  ];
  const body = el("div", { class: "stack" });
  const tabsBox = el("div", { class: "tabs" });
  const content = el("div", { class: "stack" });
  const buttons = [];
  for (const [key, label] of tabs) {
    const button = btn(label, null, () => switchTab(key, content, opts, buttons));
    button.dataset.tab = key;
    buttons.push(button);
    tabsBox.append(button);
  }
  const refreshBtn = btn("Обновить превью", "ghost", () => refreshPreview(refreshBtn, opts));
  const logoutBtn = btn("Выйти", "ghost", () => signOutFlow(logoutBtn, modal));
  body.append(tabsBox, content, el("div", { class: "row" }, refreshBtn, logoutBtn));
  const modal = openModal({ title: "Управление сайтом", content: body });
  switchTab("club", content, opts, buttons);
}

async function refreshPreview(button, opts) {
  button.disabled = true;
  try {
    await opts.refresh();
    toast("Превью обновлено", "ok");
  } catch (err) {
    toast("Не удалось обновить превью", "warn");
  } finally {
    button.disabled = false;
  }
}

async function signOutFlow(button, modal) {
  button.disabled = true;
  try {
    await signOut();
    toast("Сеанс завершён", "ok");
  } finally {
    button.disabled = false;
  }
  modal.close();
}

function switchTab(name, content, opts, buttons) {
  for (const button of buttons) {
    button.classList.toggle("is-active", button.dataset.tab === name);
  }
  const seq = tabSeq + 1;
  tabSeq = seq;
  content.replaceChildren(skeleton("page"));
  if (name === "blocks") {
    renderBlocksTab(content, opts);
    return;
  }
  loadTabModule(name, content, opts, seq);
}

async function loadTabModule(name, content, opts, seq) {
  try {
    const mod = await import(name === "data" ? "./admin_data.js" : "./admin_content.js");
    const fn = name === "data" ? mod.renderGymsTab
      : (name === "content" ? mod.renderTeamArticlesTab : mod.renderClubTab);
    const node = await fn(opts);
    if (seq !== tabSeq) return;
    content.replaceChildren(node || emptyState({ title: "Вкладка пуста" }));
  } catch (err) {
    if (seq !== tabSeq) return;
    content.replaceChildren(errorState(err, () => loadTabModule(name, content, opts, seq)));
  }
}

function errorState(err, onRetry) {
  return emptyState({
    title: "Вкладку не удалось загрузить",
    text: String((err && err.message) || err || "Проверьте соединение и попробуйте ещё раз."),
    actionText: "Повторить",
    onAction: onRetry,
  });
}

async function save(block, patch, opts) {
  Object.assign(block, patch);
  if (block.__demo) {
    toast("Демо-данные: изменение видно в превью", "ok");
    await opts.refresh();
    return;
  }
  try {
    const res = await updateRow("page_blocks", block.id, patch);
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Сохранено", "ok");
    await opts.refresh();
  } catch (err) {
    toast("Не удалось сохранить: проверьте соединение", "warn");
  }
}

function saveSetting(block, key, value, opts) {
  const settings = Object.assign({}, block.settings || {});
  settings[key] = value;
  save(block, { settings }, opts);
}

async function moveBlock(block, dir, opts) {
  const data = opts.getData();
  const all = data.blocks || [];
  const slots = [];
  for (let i = 0; i < all.length; i += 1) {
    if (Number(all[i].page_id) === Number(block.page_id)) slots.push(i);
  }
  const from = slots.indexOf(all.indexOf(block));
  const to = from + dir;
  if (from < 0 || to < 0 || to >= slots.length) return;
  const first = slots[from];
  const second = slots[to];
  const tmp = all[first];
  all[first] = all[second];
  all[second] = tmp;
  for (let k = 0; k < slots.length; k += 1) {
    const item = all[slots[k]];
    item.sort_order = (k + 1) * 10;
    if (!item.__demo && item.id) {
      const res = await updateRow("page_blocks", item.id, { sort_order: item.sort_order });
      if (res.error) toast(res.error, "warn");
    }
  }
  toast("Порядок обновлён", "ok");
  opts.refresh();
  opts.repaint();
}

function removeBlock(block, opts) {
  confirmAction("Удалить блок «" + (block.title || block.module) + "»?", {
    danger: true, okText: "Удалить", title: "Удаление блока",
  }).then(async (ok) => {
    if (!ok) return;
    if (block.__demo) {
      const data = opts.getData();
      const at = data.blocks.indexOf(block);
      if (at >= 0) data.blocks.splice(at, 1);
      toast("Демо-блок удалён", "ok");
    } else {
      const res = await deleteRow("page_blocks", block.id);
      if (res.error) {
        toast(res.error, "warn");
        return;
      }
      toast("Блок удалён", "ok");
    }
    await opts.refresh();
    opts.repaint();
  });
}

function colorEditor(block, opts) {
  const wrap = el("div", { class: "swatches" });
  for (const color of PALETTE) {
    const swatch = el("button", {
      class: "swatch" + (block.title_color === color ? " is-active" : ""),
      attrs: { type: "button", "aria-label": "Цвет заголовка " + color },
    });
    swatch.style.background = color;
    swatch.addEventListener("click", () => save(block, { title_color: color }, opts));
    wrap.append(swatch);
  }
  const input = el("input", {
    class: "color-input",
    attrs: { type: "color", value: block.title_color || PALETTE[0], "aria-label": "Свой цвет" },
  });
  input.addEventListener("change", () => save(block, { title_color: input.value }, opts));
  wrap.append(input);
  return wrap;
}

function textEditor(value, onChange) {
  const input = el("input", { class: "input", attrs: { value: value || "" } });
  input.addEventListener("change", () => onChange(input.value.trim()));
  return input;
}

function areaEditor(value, onChange) {
  const area = el("textarea", { class: "textarea", text: value || "" });
  area.addEventListener("change", () => onChange(area.value.trim()));
  return area;
}

function statsItemsEditor(block, opts) {
  const items = (block.settings && block.settings.items) || [];
  return areaEditor(items.map((i) => i.value + " | " + i.label).join("\n"), (v) => {
    const items = v.split("\n").filter(Boolean).map((line) => {
      const parts = line.split("|");
      return { value: (parts[0] || "").trim(), label: (parts[1] || "").trim() };
    });
    saveSetting(block, "items", items, opts);
  });
}

function scheduleSettings(block, opts, add) {
  const s = block.settings || {};
  const data = opts.getData();
  const gymSelect = el("select", { class: "select" },
    el("option", { text: "Все залы", attrs: { value: "" } }),
    ...(data.gyms || []).map((g) => el("option", { text: g.name, attrs: { value: g.id } })));
  gymSelect.value = String(s.gymFilter || "");
  gymSelect.addEventListener("change", () => saveSetting(block, "gymFilter", gymSelect.value, opts));
  add("Фильтр по залу", gymSelect);
  const daysBox = el("div", { class: "chips" });
  const chosen = Array.isArray(s.days) ? s.days.map(Number) : [];
  for (let d = 1; d <= 7; d += 1) {
    const check = el("input", { attrs: { type: "checkbox" } });
    check.checked = !chosen.length || chosen.includes(d);
    check.addEventListener("change", () => {
      const picked = [...daysBox.querySelectorAll("input")]
        .map((box, i) => (box.checked ? i + 1 : 0))
        .filter(Boolean);
      saveSetting(block, "days", picked, opts);
    });
    daysBox.append(el("label", { class: "check" }, check, DAY_NAMES[d]));
  }
  add("Дни недели", daysBox);
}

function settingsFields(block, opts) {
  const s = block.settings || {};
  const fields = [];
  const add = (label, node) => fields.push([label, node]);
  const text = (key, label) => add(label, textEditor(s[key], (v) => saveSetting(block, key, v, opts)));
  const lines = (key, label) => add(label, areaEditor((s[key] || []).join("\n"), (v) => {
    const list = v ? v.split("\n").map((x) => x.trim()).filter(Boolean) : [];
    saveSetting(block, key, list, opts);
  }));
  if (block.module === "hero") {
    text("badge", "Бейдж");
    text("subtitle", "Подзаголовок");
    text("cta_text", "Текст кнопки");
    text("cta_href", "Ссылка кнопки");
    lines("bullets", "Преимущества (по одному в строке)");
  }
  if (block.module === "stats") add("Показатели «значение | подпись»", statsItemsEditor(block, opts));
  if (block.module === "gyms_grid") text("note", "Подпись под залами");
  if (block.module === "schedule_table") scheduleSettings(block, opts, add);
  if (block.module === "schedule_cards") text("limit", "Максимум карточек");
  if (block.module === "articles_reader") {
    lines("categories", "Рубрики (по одной в строке)");
    text("limit", "Максимум статей");
  }
  if (block.module === "rich_text") text("cols", "Колонки текста");
  if (block.module === "contacts") {
    text("address", "Адрес");
    text("hours", "Часы работы");
    text("note", "Примечание");
  }
  return fields;
}

function toggleField(label, checked, onChange) {
  const box = el("input", { attrs: { type: "checkbox" } });
  box.checked = Boolean(checked);
  box.addEventListener("change", () => onChange(box.checked));
  return field(label, box);
}

function blockCard(block, opts) {
  const card = el("div", {
    class: "block-card" + (block.is_visible === false ? " is-hidden" : ""),
  });
  const moduleLabel = MODULES.find((m) => m[0] === block.module);
  const up = el("button", { class: "icon-btn", text: "↑", attrs: { "aria-label": "Выше" } });
  const down = el("button", { class: "icon-btn", text: "↓", attrs: { "aria-label": "Ниже" } });
  up.addEventListener("click", () => moveBlock(block, -1, opts));
  down.addEventListener("click", () => moveBlock(block, 1, opts));
  const del = btn("Удалить", "warn", () => removeBlock(block, opts));
  card.append(el("div", { class: "row" }, up, down,
    el("strong", { class: "grow", text: (moduleLabel ? moduleLabel[1] : block.module) }),
    del));
  card.append(field("Заголовок", textEditor(block.title, (v) => save(block, { title: v }, opts))));
  card.append(toggleField("Показывать заголовок", block.show_title !== false,
    (v) => save(block, { show_title: v }, opts)));
  card.append(toggleField("Блок виден", block.is_visible !== false,
    (v) => save(block, { is_visible: v }, opts)));
  card.append(field("Цвет заголовка", colorEditor(block, opts)));
  const tone = el("select", { class: "select" },
    el("option", { text: "Белый", attrs: { value: "white" } }),
    el("option", { text: "Светло-серый", attrs: { value: "slate-50" } }),
    el("option", { text: "Мягкий синий", attrs: { value: "brand-soft" } }));
  tone.value = block.bg_tone || "white";
  tone.addEventListener("change", () => save(block, { bg_tone: tone.value }, opts));
  card.append(field("Фон блока", tone));
  if (block.module === "rich_text") {
    card.append(field("HTML-текст",
      areaEditor(block.content_html, (v) => save(block, { content_html: v }, opts))));
  }
  card.append(field("HTML блока (кастомный код)",
    areaEditor(block.custom_html, (v) => save(block, { custom_html: v }, opts))));
  card.append(field("CSS блока",
    areaEditor(block.custom_css, (v) => save(block, { custom_css: v }, opts))));
  for (const [label, node] of settingsFields(block, opts)) card.append(field(label, node));
  return card;
}

function pagePicker(pages, state, paint) {
  const pageSelect = el("select", { class: "select" });
  for (const page of pages) {
    pageSelect.append(el("option", {
      text: (page.title || page.slug) + (page.__demo ? " · демо" : ""),
      attrs: { value: page.id },
    }));
  }
  pageSelect.addEventListener("change", () => {
    state.pageId = Number(pageSelect.value);
    paint();
  });
  return pageSelect;
}

function addControls(state, opts) {
  const modSelect = el("select", { class: "select" });
  for (const [key, label] of MODULES) {
    modSelect.append(el("option", { text: label, attrs: { value: key } }));
  }
  const slotSelect = el("select", { class: "select" },
    el("option", { text: "Основная колонка", attrs: { value: "main" } }),
    el("option", { text: "Боковая колонка", attrs: { value: "sidebar" } }));
  const addBtn = btn("Добавить модуль", "primary", () => {
    addBlock(state.pageId, slotSelect.value, modSelect.value, opts);
  });
  return el("div", { class: "row" }, modSelect, slotSelect, addBtn);
}

function renderBlocksTab(content, opts) {
  const data = opts.getData();
  const pages = data.pages || [];
  const state = { pageId: pages[0] ? pages[0].id : null };
  const lists = el("div", { class: "stack" });
  const paint = () => {
    lists.replaceChildren();
    for (const slot of ["main", "sidebar"]) {
      const rows = (data.blocks || [])
        .filter((b) => Number(b.page_id) === Number(state.pageId) && b.slot === slot)
        .sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
      const box = el("div", { class: "block-list" });
      for (const block of rows) box.append(blockCard(block, opts));
      if (!rows.length) {
        box.append(el("p", { class: "muted", text: "В этой колонке пока нет блоков." }));
      }
      lists.append(el("div", { class: "stack" },
        el("h3", { text: slot === "main" ? "Основная колонка" : "Боковая колонка" }), box));
    }
  };
  opts.repaint = paint;
  paint();
  content.replaceChildren(
    el("div", { class: "row" }, field("Страница", pagePicker(pages, state, paint))),
    addControls(state, opts),
    lists,
  );
}

async function addBlock(pageId, slot, module, opts) {
  if (!pageId) {
    toast("Сначала выберите страницу", "warn");
    return;
  }
  const data = opts.getData();
  const rows = (data.blocks || [])
    .filter((b) => Number(b.page_id) === Number(pageId) && b.slot === slot);
  const order = rows.length ? (rows[rows.length - 1].sort_order || 0) + 10 : 10;
  const draft = {
    page_id: pageId,
    slot,
    module,
    title: "",
    show_title: true,
    title_color: "",
    bg_tone: "white",
    content_html: "",
    custom_html: "",
    custom_css: "",
    settings: {},
    sort_order: order,
    is_visible: true,
    __demo: true,
  };
  const page = (data.pages || []).find((p) => Number(p.id) === Number(pageId));
  if (page && !page.__demo) {
    const res = await insertRow("page_blocks", draft);
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Модуль добавлен", "ok");
  } else {
    data.blocks.push(draft);
    toast("Демо-модуль добавлен", "ok");
  }
  await opts.refresh();
  opts.repaint();
}
