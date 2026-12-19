// Панель «Страницы»: шаблонные страницы таблицы pages (Клуб, Тренеры, Главная).
// Текст правит визуальный редактор Quill (тема snow), фото — в бакет media.

import {
  fetchPages, upsertPage, deletePage, uploadMedia, publicUrl,
} from "./db.js";
import { status, input, select, label, action, block } from "./admin_form.js";

const SECTIONS = [
  ["Клуб", "Клуб"],
  ["Тренеры", "Тренеры"],
  ["Главная", "Главная"],
];

const view = { rows: [], section: "Клуб" };

function area(html) {
  const node = document.createElement("textarea");
  node.className = "search__input";
  node.name = "content_html";
  node.rows = 10;
  node.value = html || "";
  return node;
}

function editorField(host) {
  const wrap = document.createElement("div");
  wrap.className = "admin__field";
  const caption = document.createElement("span");
  caption.textContent = "Текст страницы";
  wrap.append(caption, host);
  return wrap;
}

function fallbackEditor(host, html) {
  const node = area(html);
  host.append(node);
  return {
    read: () => node.value,
    insertImage: (src) => {
      const tag = `<img src="${src}" alt="">`;
      node.value = `${node.value || ""}${tag}`;
    },
  };
}

function quillEditor(host, html) {
  const mount = document.createElement("div");
  host.append(mount);
  const quill = new globalThis.Quill(mount, {
    theme: "snow",
    placeholder: "Текст страницы",
    modules: {
      toolbar: [
        ["bold", "italic", "underline"],
        [{ header: [2, 3, false] }],
        [{ list: "ordered" }, { list: "bullet" }],
        ["link", "blockquote", "clean"],
      ],
    },
  });
  quill.root.innerHTML = html || "";
  return {
    read: () => quill.root.innerHTML,
    insertImage: (src) => {
      const range = quill.getSelection(true) || { index: quill.getLength() };
      quill.insertEmbed(range.index, "image", src, "user");
      quill.setSelection(range.index + 1);
    },
  };
}

function mountEditor(host, html) {
  if (globalThis.Quill) { return quillEditor(host, html); }
  return fallbackEditor(host, html);
}

function photoButton(editor, note) {
  const file = document.createElement("input");
  file.type = "file";
  file.accept = "image/*";
  file.hidden = true;
  file.addEventListener("change", async () => {
    const picked = file.files && file.files[0];
    if (!picked) { return; }
    try {
      const path = await uploadMedia(picked, "pages");
      editor.insertImage(publicUrl(path));
      note.textContent = "Фото загружено и вставлено в текст.";
    } catch (error) {
      note.textContent = error.message;
    } finally {
      file.value = "";
    }
  });
  const bar = document.createElement("div");
  bar.className = "admin__row";
  bar.append(action("Загрузить фото", () => file.click(), "btn btn-sm btn-ghost"), file);
  return bar;
}

function editorBlock(html, note) {
  const host = document.createElement("div");
  const editor = mountEditor(host, html);
  return {
    field: editorField(host),
    upload: photoButton(editor, note),
    read: () => editor.read(),
  };
}

function fields(row, note) {
  return {
    slug: input("slug", row.slug),
    section: select("section", SECTIONS, row.section || view.section),
    title: input("title", row.title),
    sort_order: input("sort_order", row.sort_order, "number"),
    body: editorBlock(row.content_html, note),
  };
}

async function savePage(row, form, note, refresh) {
  const values = {
    slug: form.slug.value.trim() || row.slug,
    section: form.section.value,
    title: form.title.value.trim() || "Страница",
    sort_order: Number(form.sort_order.value) || 0,
    content_html: form.body.read(),
  };
  try {
    await upsertPage(values);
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
  const form = fields(row, note);
  return block([
    label("Ключ (slug)", form.slug),
    label("Раздел", form.section),
    label("Заголовок", form.title),
    label("Порядок", form.sort_order),
    form.body.field,
    form.body.upload,
    action("Сохранить", () => savePage(row, form, note, refresh)),
    action("Удалить", () => removePage(row, note, refresh), "btn btn--ghost"),
  ]);
}

async function addPage(form, body, note, refresh) {
  const data = form.elements;
  const values = {
    slug: data.slug.value.trim() || `page-${Date.now()}`,
    section: data.section.value,
    title: data.title.value.trim() || "Новая страница",
    sort_order: Number(data.sort_order.value) || 100,
    content_html: body.read() || "<p></p>",
  };
  try {
    await upsertPage(values);
    note.textContent = "Страница добавлена.";
    await refresh();
  } catch (error) {
    note.textContent = error.message;
  }
}

function addForm(note, refresh) {
  const form = document.createElement("form");
  form.className = "admin__form";
  const body = editorBlock("", note);
  form.append(
    label("Ключ (slug)", input("slug", "")),
    label("Раздел", select("section", SECTIONS, view.section)),
    label("Заголовок", input("title", "")),
    label("Порядок", input("sort_order", 100, "number")),
    body.field,
    body.upload,
  );
  const add = document.createElement("button");
  add.type = "submit";
  add.className = "btn";
  add.textContent = "Добавить страницу";
  form.append(add);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    addPage(form, body, note, refresh);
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
  host.append(status(`Страниц: ${count}. Текст правится в визуальном редакторе.`, false));
  visibleRows().forEach((row) => host.append(pageBlock(row, note, refresh)));
  host.append(addForm(note, refresh));
  host.append(note);
}
