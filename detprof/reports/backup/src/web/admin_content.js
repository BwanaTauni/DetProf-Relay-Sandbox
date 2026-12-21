/* admin_content.js — вкладки «Клуб и меню» и «Тренеры и статьи» (Quill) */
import { el, btn, field, toast, openModal, confirmDialog, emptyState } from "./ui.js";
import { insertRow, updateRow, deleteRow, uploadMedia, loadRows } from "./db.js";

const QUILL_JS = "https://cdn.jsdelivr.net/npm/quill@2.0.3/dist/quill.js";
const QUILL_CSS = "https://cdn.jsdelivr.net/npm/quill@2.0.3/dist/quill.snow.css";

function loadQuill() {
  return new Promise((resolve, reject) => {
    if (window.Quill) {
      resolve(window.Quill);
      return;
    }
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = QUILL_CSS;
    document.head.append(link);
    const script = document.createElement("script");
    script.src = QUILL_JS;
    script.addEventListener("load", () => {
      if (window.Quill) resolve(window.Quill);
      else reject(new Error("редактор не загрузился"));
    });
    script.addEventListener("error", () => reject(new Error("редактор не загрузился")));
    document.head.append(script);
  });
}

function pickImage(quill) {
  const input = el("input", { attrs: { type: "file", accept: "image/*" } });
  input.addEventListener("change", async () => {
    const file = input.files && input.files[0];
    if (!file) return;
    const res = await uploadMedia(file, "articles");
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    const range = quill.getSelection(true);
    quill.insertEmbed(range ? range.index : 0, "image", res.data.url, "user");
    toast("Изображение загружено", "ok");
  });
  input.click();
}

function contentEditor(article) {
  const box = el("div", { class: "preview-frame" });
  const area = el("textarea", { class: "textarea", text: article.content_html || "" });
  box.append(area);
  const state = { quill: null, area };
  loadQuill().then((Quill) => {
    area.remove();
    state.quill = new Quill(box, { theme: "snow", placeholder: "Текст статьи…" });
    state.quill.root.innerHTML = article.content_html || "";
    state.quill.getModule("toolbar").addHandler("image", () => pickImage(state.quill));
  }).catch(() => {
    area.placeholder = "Редактор недоступен — текст сохранится как есть.";
  });
  return {
    node: box,
    read: () => (state.quill ? state.quill.root.innerHTML : area.value),
  };
}

async function saveArticle(article, values, opts) {
  const data = opts.getData();
  if (article.__demo) {
    Object.assign(article, values);
    if (!data.articles.includes(article)) data.articles.push(article);
    await opts.refresh();
    return { data: article };
  }
  const res = article.id
    ? await updateRow("articles", article.id, values)
    : await insertRow("articles", values);
  if (!res.error) await opts.refresh();
  return res;
}

function articleEditor(article, opts, done) {
  const titleInput = el("input", { class: "input", attrs: { value: article.title || "" } });
  const catInput = el("input", { class: "input", attrs: { value: article.category || "" } });
  const sortInput = el("input", {
    class: "input", attrs: { type: "number", value: String(article.sort_order || 1) },
  });
  const editor = contentEditor(article);
  const saveBtn = btn("Сохранить", "primary", async () => {
    const values = {
      title: titleInput.value.trim() || "Без названия",
      category: catInput.value.trim() || "Новости",
      content_html: editor.read(),
      sort_order: Number(sortInput.value) || 1,
    };
    const res = await saveArticle(article, values, opts);
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Статья сохранена", "ok");
    modal.close();
    done();
  });
  const previewBtn = btn("Предпросмотр", "ghost", () => {
    openModal({
      title: titleInput.value.trim() || "Предпросмотр",
      content: el("div", { class: "article-body", html: editor.read() || "<p>Пусто.</p>" }),
    });
  });
  const content = el("div", { class: "stack" },
    field("Заголовок", titleInput),
    el("div", { class: "grid-2" }, field("Рубрика", catInput), field("Порядок", sortInput)),
    editor.node,
    el("div", { class: "row" }, saveBtn, previewBtn));
  const modal = openModal({
    title: article.id ? "Редактирование статьи" : "Новая статья",
    content,
  });
}

function articleRow(article, opts, paint) {
  const editBtn = btn("Изменить", "ghost", () => articleEditor(article, opts, paint));
  const delBtn = btn("Удалить", "warn", () => {
    confirmDialog("Удалить статью «" + article.title + "»?", {
      danger: true, okText: "Удалить", title: "Удаление статьи",
    }).then(async (ok) => {
      if (!ok) return;
      if (article.__demo) {
        const data = opts.getData();
        data.articles.splice(data.articles.indexOf(article), 1);
        toast("Демо-статья удалена", "ok");
      } else {
        const res = await deleteRow("articles", article.id);
        if (res.error) {
          toast(res.error, "warn");
          return;
        }
        toast("Статья удалена", "ok");
      }
      await opts.refresh();
      paint();
    });
  });
  return el("div", { class: "card" },
    el("div", { class: "card__head" },
      el("h3", { class: "card__title", text: article.title }),
      article.category ? el("span", { class: "tag", text: article.category }) : null,
      el("span", { class: "muted text-sm grow", text: "порядок " + (article.sort_order || 0) })),
    el("div", { class: "row" }, editBtn, delBtn));
}

function articlesToolbar(opts, state, paint) {
  const data = opts.getData();
  const search = el("input", {
    class: "input", attrs: { type: "search", placeholder: "Поиск по названию" },
  });
  search.addEventListener("input", () => {
    state.query = search.value.trim().toLowerCase();
    paint();
  });
  const cats = [...new Set((data.articles || []).map((a) => a.category).filter(Boolean))];
  const catSelect = el("select", { class: "select" },
    el("option", { text: "Все рубрики", attrs: { value: "" } }),
    ...cats.map((c) => el("option", { text: c, attrs: { value: c } })));
  catSelect.addEventListener("change", () => {
    state.category = catSelect.value;
    paint();
  });
  const addBtn = btn("Новая статья", "primary", () => {
    const max = Math.max(0, ...(data.articles || []).map((a) => Number(a.sort_order) || 0));
    const demo = Boolean(data.articles[0] && data.articles[0].__demo);
    articleEditor({
      title: "", category: "Новости", content_html: "", sort_order: max + 10, __demo: demo,
    }, opts, paint);
  });
  return el("div", { class: "row" }, search, catSelect, addBtn);
}

function trainersSection(team) {
  const box = el("div", { class: "grid" });
  for (const row of team || []) {
    const card = el("div", { class: "block-card" },
      el("strong", { text: row.name || "Тренер" }));
    if (row.role) card.append(el("p", { class: "muted text-sm", text: row.role }));
    box.append(card);
  }
  if (!box.children.length) {
    box.append(el("p", { class: "muted", text: "Список тренеров пока пуст." }));
  }
  return el("div", { class: "stack" },
    el("h3", { text: "Тренеры" }),
    el("span", { class: "muted text-sm", text: "Состав тренеров виден на странице «Тренеры»." }),
    box);
}

export async function renderTeamArticlesTab(opts) {
  const data = opts.getData();
  const team = (data.ctx && data.ctx.team) || [];
  const state = { query: "", category: "" };
  const listBox = el("div", { class: "stack" });
  const paint = () => {
    listBox.replaceChildren();
    const rows = (data.articles || []).filter((a) => {
      if (state.category && a.category !== state.category) return false;
      if (state.query && !String(a.title || "").toLowerCase().includes(state.query)) return false;
      return true;
    });
    if (!rows.length) {
      listBox.append(emptyState({
        title: "Статей не найдено",
        text: "Измените фильтр или создайте новую статью.",
      }));
    }
    for (const article of rows) listBox.append(articleRow(article, opts, paint));
  };
  paint();
  return el("div", { class: "stack" },
    trainersSection(team),
    el("h3", { text: "Статьи" }),
    articlesToolbar(opts, state, paint),
    listBox);
}

async function saveSettings(patch, opts) {
  const data = opts.getData();
  if (data.settings && data.settings.__demo) {
    Object.assign(data.settings, patch);
    await opts.refresh();
    return { data: data.settings };
  }
  const res = await updateRow("site_settings", 1, patch);
  if (!res.error) await opts.refresh();
  return res;
}

function logoEditor(settings, opts) {
  const logoImg = el("img", { class: "avatar", attrs: { src: settings.logo_url || "", alt: "Логотип" } });
  if (!settings.logo_url) logoImg.setAttribute("hidden", "");
  const logoBtn = btn("Загрузить логотип", "ghost", () => {
    const input = el("input", { attrs: { type: "file", accept: "image/*" } });
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const res = await uploadMedia(file, "brand");
      if (res.error) {
        toast(res.error, "warn");
        return;
      }
      const saved = await saveSettings({ logo_url: res.data.url }, opts);
      if (saved.error) {
        toast(saved.error, "warn");
        return;
      }
      logoImg.src = res.data.url;
      logoImg.removeAttribute("hidden");
      toast("Логотип обновлён", "ok");
    });
    input.click();
  });
  return el("div", { class: "row" }, logoImg, logoBtn);
}

function textInput(value, onChange) {
  const input = el("input", { class: "input", attrs: { value: value || "" } });
  input.addEventListener("change", () => onChange(input.value.trim()));
  return input;
}

async function saveMenuItem(item, patch, opts) {
  Object.assign(item, patch);
  if (item.__demo) {
    toast("Демо-данные: изменение видно в превью", "ok");
    await opts.refresh();
    return;
  }
  const res = await updateRow("menu_items", item.id, patch);
  if (res.error) {
    toast(res.error, "warn");
    return;
  }
  toast("Сохранено", "ok");
  await opts.refresh();
}

function moveMenuItem(item, dir, items, opts) {
  const index = items.indexOf(item);
  const target = index + dir;
  if (index < 0 || target < 0 || target >= items.length) return;
  const other = items[target];
  items[target] = item;
  items[index] = other;
  items.forEach((row, i) => {
    row.sort_order = (i + 1) * 10;
    if (!row.__demo) updateRow("menu_items", row.id, { sort_order: row.sort_order });
  });
  toast("Порядок обновлён", "ok");
  opts.refresh();
}

function removeMenuItem(item, items, opts, repaint) {
  confirmDialog("Удалить пункт меню «" + (item.title || "без названия") + "»?", {
    danger: true, okText: "Удалить", title: "Удаление пункта меню",
  }).then(async (ok) => {
    if (!ok) return;
    if (item.__demo) {
      items.splice(items.indexOf(item), 1);
      toast("Демо-пункт удалён", "ok");
    } else {
      const res = await deleteRow("menu_items", item.id);
      if (res.error) {
        toast(res.error, "warn");
        return;
      }
      toast("Пункт удалён", "ok");
    }
    await opts.refresh();
    repaint();
  });
}

function visibleToggle(item, opts) {
  const box = el("input", { attrs: { type: "checkbox" } });
  box.checked = item.is_visible !== false;
  box.addEventListener("change", () => saveMenuItem(item, { is_visible: box.checked }, opts));
  return box;
}

async function addMenuItem(items, opts, repaint) {
  const demo = items.some((row) => row.__demo);
  const order = items.length ? (items[items.length - 1].sort_order || 0) + 10 : 10;
  if (demo) {
    items.push({ title: "", href: "#/", sort_order: order, is_visible: true, __demo: true });
    toast("Демо-пункт добавлен", "ok");
  } else {
    const res = await insertRow("menu_items", {
      title: "", href: "#/", sort_order: order, is_visible: true,
    });
    if (res.error) {
      toast(res.error, "warn");
      return;
    }
    toast("Пункт меню добавлен", "ok");
  }
  await opts.refresh();
  repaint();
}

async function menuRows(opts) {
  const items = opts.getData().menu || [];
  if (items.some((row) => row.__demo)) return items;
  const rows = await loadRows("menu_items", {
    select: "id, title, href, sort_order, is_visible",
  });
  return rows.length ? rows : items;
}

function menuRow(item, items, opts, repaint) {
  const card = el("div", { class: "block-card" });
  const up = el("button", { class: "icon-btn", text: "↑", attrs: { "aria-label": "Выше" } });
  const down = el("button", { class: "icon-btn", text: "↓", attrs: { "aria-label": "Ниже" } });
  up.addEventListener("click", () => {
    moveMenuItem(item, -1, items, opts);
    repaint();
  });
  down.addEventListener("click", () => {
    moveMenuItem(item, 1, items, opts);
    repaint();
  });
  const del = btn("Удалить", "warn", () => removeMenuItem(item, items, opts, repaint));
  card.append(el("div", { class: "row" }, up, down,
    el("strong", { class: "grow", text: item.title || "Пункт меню" }), del));
  const href = textInput(item.href, (v) => saveMenuItem(item, { href: v }, opts));
  card.append(el("div", { class: "grid-2" },
    field("Название", textInput(item.title, (v) => saveMenuItem(item, { title: v }, opts))),
    field("Адрес (например #/schedule)", href)));
  card.append(field("Показывать в меню", visibleToggle(item, opts)));
  return card;
}

async function renderMenuSection(opts) {
  const items = [...(await menuRows(opts))].sort((a, b) => (a.sort_order || 0) - (b.sort_order || 0));
  const box = el("div", { class: "block-list" });
  const paint = () => {
    box.replaceChildren();
    for (const row of items) box.append(menuRow(row, items, opts, paint));
    if (!items.length) {
      box.append(el("p", { class: "muted", text: "Пунктов меню пока нет." }));
    }
  };
  paint();
  const addBtn = btn("Добавить пункт", "primary", () => addMenuItem(items, opts, paint));
  return el("div", { class: "stack" },
    el("h3", { text: "Меню навигации" }),
    el("div", { class: "row" },
      el("span", { class: "muted text-sm grow",
        text: "Порядок и видимость применяются к меню в шапке сайта." }),
      addBtn),
    box);
}

export async function renderClubTab(opts) {
  const data = opts.getData();
  const settings = data.settings || {};
  const make = (key, label) => {
    const input = el("input", { class: "input", attrs: { value: settings[key] || "" } });
    input.addEventListener("change", async () => {
      const res = await saveSettings({ [key]: input.value.trim() }, opts);
      if (res.error) toast(res.error, "warn");
      else toast("Сохранено", "ok");
    });
    return field(label, input);
  };
  return el("div", { class: "stack" },
    el("h3", { text: "Клуб" }),
    logoEditor(settings, opts),
    el("div", { class: "grid-2" },
      make("club_name", "Название клуба"),
      make("phone", "Телефон")),
    make("city", "Город"),
    await renderMenuSection(opts),
    el("div", { class: "row" }, btn("Обновить превью", "ghost", () => opts.refresh())));
}
