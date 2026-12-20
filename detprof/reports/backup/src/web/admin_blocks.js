// Вкладка «Блоки» модальной админки: модули-виджеты на страницах и в колонках.
// Добавление любого модуля, порядок, колонка, заголовок, фон и удаление.

import { fetchAllPageBlocks, insertRow, updateRow, removeRow } from "./db.js";
import { widgetCatalog, el } from "./modules/core_widgets.js";

const PAGES = [
  ["page-home", "Главная"],
  ["page-club", "Клуб"],
  ["page-schedule", "Расписание"],
  ["page-trainers", "Тренеры"],
  ["page-articles", "Статьи"],
];

const SLOTS = [["main", "Левая колонка"], ["sidebar", "Правая колонка"]];

const COLUMN_KEYS = ["show_title", "title_color", "bg_tone"];

const view = { page: "page-home", root: null, status: () => {} };

export async function renderBlocksTab(root, setStatus) {
  view.root = root;
  if (setStatus) {
    view.status = setStatus;
  }
  root.textContent = "";
  root.append(pagePicker(), addForm(), el("div", ""));
  await refresh();
}

function pagePicker() {
  const box = el("div", "tabs tabs-boxed");
  PAGES.forEach(([id, label]) => {
    const btn = el("button", id === view.page ? "tab tab-active" : "tab", label);
    btn.type = "button";
    btn.addEventListener("click", () => {
      view.page = id;
      renderBlocksTab(view.root, view.status);
    });
    box.append(btn);
  });
  return box;
}

function field(label, node) {
  const wrap = el("label", "modal__field");
  wrap.append(el("span", "", label), node);
  return wrap;
}

function select(options, value) {
  const node = el("select", "");
  options.forEach(([key, label]) => {
    const opt = el("option", "", label);
    opt.value = key;
    opt.selected = key === value;
    node.append(opt);
  });
  return node;
}

function actionButton(label, onClick, ghost) {
  const btn = el("button", ghost ? "btn btn-ghost btn-sm" : "btn btn-primary btn-sm", label);
  btn.type = "button";
  btn.addEventListener("click", onClick);
  return btn;
}

function addForm() {
  const form = el("form", "");
  const modules = widgetCatalog().map((widget) => [
    widget.name, widget.title || widget.label || widget.name,
  ]);
  const moduleSel = select(modules, modules.length ? modules[0][0] : "");
  const slotSel = select(SLOTS, "main");
  const title = el("input", "");
  title.placeholder = "Заголовок блока";
  const submit = el("button", "btn btn-primary btn-sm", "Добавить блок");
  submit.type = "submit";
  form.append(field("Модуль", moduleSel), field("Колонка", slotSel), field("Заголовок", title), submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    await addBlock(moduleSel.value, slotSel.value, title.value.trim());
    title.value = "";
  });
  return form;
}

async function pageRows() {
  const all = await fetchAllPageBlocks();
  return all
    .filter((block) => block.page_id === view.page)
    .sort((left, right) => left.sort_order - right.sort_order);
}

async function refresh() {
  const list = view.root && view.root.querySelector("div > div:last-child");
  if (!list) {
    return;
  }
  try {
    const rows = await pageRows();
    list.textContent = "";
    if (!rows.length) {
      list.append(el("p", "admin__hint", "На этой странице пока нет блоков."));
      return;
    }
    rows.forEach((block) => list.append(blockCard(block)));
  } catch (error) {
    view.status(`Блоки не загрузились: ${error.message}`);
  }
}

async function addBlock(moduleName, slot, title) {
  if (!moduleName) {
    return;
  }
  try {
    const rows = await pageRows();
    const next = rows.filter((b) => b.slot === slot)
      .reduce((max, b) => Math.max(max, b.sort_order), -1) + 1;
    const suffix = String(Date.now()).slice(-6);
    await insertRow("page_blocks", {
      id: `b-${view.page.replace("page-", "")}-${moduleName}-${suffix}`,
      page_id: view.page, slot: slot, module: moduleName, title: title,
      show_title: true, title_color: "#0284c7", bg_tone: "white",
      content_html: "", settings: {}, sort_order: next, is_visible: true,
    });
    view.status("Блок добавлен.");
    await refresh();
  } catch (error) {
    view.status(`Не удалось добавить блок: ${error.message}`);
  }
}

function blockCard(block) {
  const widget = widgetCatalog().find((item) => item.name === block.module);
  const card = el("div", "modal__field");
  card.append(cardHead(block));
  card.append(cardSettings(block, widget));
  card.append(cardActions(block));
  return card;
}

function cardHead(block) {
  const row = el("div", "");
  const badge = el("span", "badge", block.module);
  const title = el("input", "");
  title.value = block.title;
  title.placeholder = "Заголовок";
  title.addEventListener("change", () => patch(block, { title: title.value.trim() }));
  const slot = select(SLOTS, block.slot);
  slot.addEventListener("change", () => patch(block, { slot: slot.value }));
  const visible = el("input", "checkbox");
  visible.type = "checkbox";
  visible.checked = block.is_visible !== false;
  visible.addEventListener("change", () => patch(block, { is_visible: visible.checked }));
  row.append(badge, field("Заголовок", title), field("Колонка", slot), field("Видимость", visible));
  return row;
}

function schemaOf(widget) {
  return (widget && widget.schema) || [
    { key: "show_title", kind: "toggle", label: "Показывать заголовок" },
    { key: "title_color", kind: "color", label: "Цвет заголовка" },
    { key: "bg_tone", kind: "choice", label: "Фон блока", options: ["white", "slate-50"] },
  ];
}

function currentValue(block, key) {
  return COLUMN_KEYS.includes(key) ? block[key] : (block.settings ? block.settings[key] : "");
}

function cardSettings(block, widget) {
  const row = el("div", "");
  schemaOf(widget).forEach((def) => {
    const node = settingNode(block, def);
    if (node) {
      row.append(field(def.label, node));
    }
  });
  return row;
}

function settingNode(block, def) {
  const current = currentValue(block, def.key);
  let node = null;
  if (def.kind === "toggle") {
    node = el("input", "checkbox");
    node.type = "checkbox";
    node.checked = current !== false;
    node.addEventListener("change", () => patchSetting(block, def.key, node.checked));
  } else if (def.kind === "color") {
    node = el("input", "");
    node.type = "color";
    node.value = /^#[0-9a-fA-F]{6}$/.test(current) ? current : "#0284c7";
    node.addEventListener("change", () => patchSetting(block, def.key, node.value));
  } else if (def.kind === "choice") {
    node = select((def.options || []).map((value) => [value, value]), current);
    node.addEventListener("change", () => patchSetting(block, def.key, node.value));
  } else if (def.kind === "text") {
    node = el("input", "");
    node.value = typeof current === "string" ? current : "";
    node.addEventListener("change", () => patchSetting(block, def.key, node.value.trim()));
  }
  return node;
}

function patchSetting(block, key, value) {
  if (COLUMN_KEYS.includes(key)) {
    return patch(block, { [key]: value });
  }
  return patch(block, { settings: { ...(block.settings || {}), [key]: value } });
}

async function patch(block, data) {
  try {
    await updateRow("page_blocks", block.id, data);
    view.status("Сохранено.");
    await refresh();
  } catch (error) {
    view.status(`Не сохранилось: ${error.message}`);
  }
}

function cardActions(block) {
  const row = el("div", "");
  row.append(actionButton("↑ Выше", () => move(block, -1), true));
  row.append(actionButton("↓ Ниже", () => move(block, 1), true));
  row.append(actionButton("Удалить", () => removeBlock(block), true));
  return row;
}

async function move(block, step) {
  try {
    const rows = await pageRows();
    const sameSlot = rows.filter((item) => item.slot === block.slot);
    const index = sameSlot.findIndex((item) => item.id === block.id);
    const target = sameSlot[index + step];
    if (!target) {
      return;
    }
    await updateRow("page_blocks", block.id, { sort_order: target.sort_order });
    await updateRow("page_blocks", target.id, { sort_order: block.sort_order });
    await refresh();
  } catch (error) {
    view.status(`Порядок не изменился: ${error.message}`);
  }
}

async function removeBlock(block) {
  const label = block.title || block.module;
  if (!window.confirm(`Удалить блок «${label}»?`)) {
    return;
  }
  try {
    await removeRow("page_blocks", block.id);
    view.status("Блок удалён.");
    await refresh();
  } catch (error) {
    view.status(`Не удалось удалить: ${error.message}`);
  }
}
