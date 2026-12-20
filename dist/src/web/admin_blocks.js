// Вкладка «Блоки» админки «Магма»: модули-виджеты на страницах и в колонках.
// Добавление любого модуля в левую/правую колонку любой страницы, перекраска
// заголовка, включение/отключение заголовка, смена порядка и удаление.

import { fetchAllPageBlocks, insertRow, updateRow, removeRow } from "./db.js";
import { widgetCatalog } from "./widgets.js";
import { el, field, hint, actionButton, select } from "./admin_editors.js";

const PAGES = [
  ["page-home", "Главная"],
  ["page-club", "Клуб"],
  ["page-schedule", "Расписание"],
  ["page-trainers", "Тренеры"],
  ["page-articles", "Статии"],
];

const SLOTS = [["main", "Левая колонка"], ["sidebar", "Правая колонка"]];

const COMMON = [
  { key: "show_title", kind: "toggle", label: "Показывать заголовок" },
  { key: "title_color", kind: "color", label: "Цвет заголовка" },
  { key: "bg_tone", kind: "choice", label: "Фон блока", options: ["white", "slate-50"] },
];

const view = { page: "page-home", root: null, status: () => {} };

export async function renderBlocksTab(root, setStatus) {
  view.root = root;
  if (setStatus) { view.status = setStatus; }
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

function moduleOptions() {
  return widgetCatalog().map((widget) => [widget.name, widget.label || widget.name]);
}

function addForm() {
  const form = el("form", "");
  const modules = moduleOptions();
  const moduleSel = select(modules, modules.length ? modules[0][0] : "");
  const slotSel = select(SLOTS, "main");
  const title = el("input", "");
  title.placeholder = "Заголовок блока";
  const submit = el("button", "btn btn-primary btn-sm", "Добавить блок");
  submit.type = "submit";
  form.append(field("Модуль", moduleSel), field("Колонка", slotSel),
    field("Заголовок", title), submit);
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
  if (!list) { return; }
  try {
    const rows = await pageRows();
    list.textContent = "";
    if (!rows.length) {
      list.append(hint("На этой странице пока нет блоков."));
      return;
    }
    rows.forEach((block) => list.append(blockCard(block)));
  } catch (error) {
    view.status(`Блоки не загрузились: ${error.message}`);
  }
}

async function addBlock(moduleName, slot, title) {
  if (!moduleName) { return; }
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
  const card = el("div", "modal__field");
  card.append(cardHead(block));
  card.append(cardSettings(block));
  card.append(cardActions(block));
  return card;
}

function cardHead(block) {
  const row = el("div", "");
  row.append(el("span", "badge", block.module));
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
  row.append(field("Заголовок", title), field("Колонка", slot), field("Видимость", visible));
  return row;
}

function cardSettings(block) {
  const row = el("div", "");
  COMMON.forEach((def) => row.append(field(def.label, settingNode(block, def))));
  return row;
}

function settingNode(block, def) {
  const current = block[def.key];
  if (def.kind === "toggle") {
    const node = el("input", "checkbox");
    node.type = "checkbox";
    node.checked = current !== false;
    node.addEventListener("change", () => patch(block, { [def.key]: node.checked }));
    return node;
  }
  if (def.kind === "color") {
    const node = el("input", "");
    node.type = "color";
    node.value = /^#[0-9a-fA-F]{6}$/.test(current) ? current : "#0284c7";
    node.addEventListener("change", () => patch(block, { [def.key]: node.value }));
    return node;
  }
  const node = select((def.options || []).map((v) => [v, v]), current);
  node.addEventListener("change", () => patch(block, { [def.key]: node.value }));
  return node;
}

function cardActions(block) {
  const row = el("div", "");
  row.append(actionButton("↑ Выше", () => move(block, -1), true));
  row.append(actionButton("↓ Ниже", () => move(block, 1), true));
  row.append(actionButton("Удалить", () => removeBlock(block), true));
  return row;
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

async function move(block, step) {
  try {
    const rows = await pageRows();
    const sameSlot = rows.filter((item) => item.slot === block.slot);
    const index = sameSlot.findIndex((item) => item.id === block.id);
    const target = sameSlot[index + step];
    if (!target) { return; }
    await updateRow("page_blocks", block.id, { sort_order: target.sort_order });
    await updateRow("page_blocks", target.id, { sort_order: block.sort_order });
    await refresh();
  } catch (error) {
    view.status(`Порядок не изменился: ${error.message}`);
  }
}

async function removeBlock(block) {
  const label = block.title || block.module;
  if (!window.confirm(`Удалить блок «${label}»?`)) { return; }
  try {
    await removeRow("page_blocks", block.id);
    view.status("Блок удалён.");
    await refresh();
  } catch (error) {
    view.status(`Не удалось удалить: ${error.message}`);
  }
}
