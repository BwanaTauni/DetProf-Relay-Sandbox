// Панель «Страницы»: шаблонные страницы таблицы pages (Клуб, Тренеры, Главная).

import { fetchPages, upsertPage, deletePage } from "./db.js";
import { status, input, select, label, action, block } from "./admin_form.js";

const SECTIONS = [
  ["Клуб", "Клуб"],
  ["Тренеры", "Тренеры"],
  ["Главная", "Главная"],
];

const view = { rows: [], section: "Клуб" };

function area(name, value) {
  const node = document.createElement("textarea");
  node.className = "search__input";
  node.name = name;
  node.rows = 8;
  node.value = value || "";
  return node;
}

function fields(row) {
  return {
    slug: input("slug", row.slug),
    section: select("section", SECTIONS, row.section || view.section),
    title: input("title", row.title),
    order: input("sort_order", row.sort_order, "number"),
    content: area("content_html", row.content_html),
  };
}

async function savePage(row, form, note, refresh) {
  try {
    await upsertPage({
      slug: form.slug.value.trim() || row.slug,
      section: form.section.value,
      title: form.title.value.trim(),
      sort_order: Number(form.order.value) || 0,
      content_html: form.content.value,
    });
    note.textContent = "Страница сохранена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

async function removePage(row, note, refresh) {
  try {
    await deletePage(row.slug);
    note.textContent = "Страница удалена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function pageBlock(row, note, refresh) {
  const form = fields(row);
  return block([
    label("Ключ (slug)", form.slug),
    label("Раздел", form.section),
    label("Заголовок", form.title),
    label("Порядок", form.order),
    label("Текст (HTML)", form.content),
    action("Сохранить", () => savePage(row, form, note, refresh)),
    action("Удалить", () => removePage(row, note, refresh), "btn btn--ghost"),
  ]);
}

async function addPage(form, note, refresh) {
  try {
    await upsertPage({
      slug: form.slug.value.trim() || `page-${Date.now()}`,
      section: form.section.value,
      title: form.title.value.trim() || "Новая страница",
      sort_order: Number(form.sort_order.value) || 100,
      content_html: form.content.value || "<p></p>",
    });
    note.textContent = "Страница добавлена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  form.append(label("Ключ (slug)", input("slug", "")));
  form.append(label("Раздел", select("section", SECTIONS, view.section)));
  form.append(label("Заголовок", input("title", "")));
  form.append(label("Порядок", input("sort_order", 100, "number")));
  form.append(label("Текст (HTML)", area("content_html", "")));
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn";
  add.textContent = "Добавить страницу";
  form.append(add);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addPage(form, note, refresh);
  });
  return form;
}

function visibleRows() {
  if (view.section === "all") {
    return view.rows;
  }
  return view.rows.filter((row) => row.section === view.section);
}

function sectionChips(host) {
  const box = document.createElement("div");
  box.className = "chips";
  const options = [["all", "Все"]].concat(SECTIONS);
  options.forEach(([value, caption]) => {
    const active = view.section === value ? "chip chip--active" : "chip";
    box.append(action(caption, () => {
      view.section = value;
      renderPages({}, host);
    }, active));
  });
  return box;
}

export async function renderPages(state, host) {
  host.textContent = "";
  const note = status("", false);
  const refresh = () => renderPages(state, host);
  try {
    view.rows = await fetchPages();
    state.pages = view.rows;
  } catch (error) {
    host.append(status(`Страницы не загрузились: ${error.message}`, true));
    return;
  }
  host.append(sectionChips(host));
  const count = visibleRows().length;
  host.append(status(`Страниц: ${count}. Текст можно писать с HTML-тегами.`, false));
  visibleRows().forEach((row) => host.append(pageBlock(row, note, refresh)));
  host.append(addForm(note, refresh));
  host.append(note);
}
