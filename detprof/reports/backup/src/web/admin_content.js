/* admin_content.js — вкладки «Статьи» (Quill) и «Настройки клуба» */
import { el, btn, field, toast, openModal, confirmDialog, emptyState } from "./ui.js";
import { insertRow, updateRow, deleteRow, uploadMedia, getTheme, setTheme } from "./db.js";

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

export function renderArticlesTab(opts) {
  const data = opts.getData();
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
  return el("div", { class: "stack" }, articlesToolbar(opts, state, paint), listBox);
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

const THEMES = [
  { id: "cloud", name: "Cloud", text: "Мягкие голубые карточки, текущий вид" },
  { id: "strict", name: "Strict", text: "Швейцарская сетка, прямые углы, без теней" },
  { id: "slate", name: "Slate", text: "Стальной серый фон и спокойные карточки" },
  { id: "editorial", name: "Editorial", text: "Журнальные линии вместо карточек" },
];

const SWATCH = {
  cloud: { bg: "#f8fafc", brand: "#0284c7", line: "#e2e8f0", radius: "10px" },
  strict: { bg: "#f4f6f8", brand: "#1e40af", line: "#cbd5e1", radius: "0px" },
  slate: { bg: "#f1f5f9", brand: "#3b6998", line: "#e2e8f0", radius: "8px" },
  editorial: { bg: "#fafafa", brand: "#2b547e", line: "#e2e8f0", radius: "2px" },
};

async function applyTheme(id, opts) {
  setTheme(id);
  const res = await saveSettings({ theme: id }, opts);
  if (res.error) toast("Тема показана, но в базу не сохранена: " + res.error, "warn");
  else toast("Тема сохранена: " + id, "ok");
}

function markThemeCard(box, id) {
  for (const card of box.children) {
    const active = card.dataset.themeId === id;
    card.classList.toggle("is-active", active);
    card.setAttribute("aria-pressed", String(active));
    card.style.borderColor = active ? "var(--brand)" : "var(--line)";
    card.style.boxShadow = active ? "0 0 0 2px var(--brand-soft)" : "none";
  }
}

function themeCard(item, opts, box) {
  const tone = SWATCH[item.id];
  const card = el("button", {
    class: "theme-card", attrs: { type: "button", "data-theme-id": item.id },
  },
    el("span", { class: "theme-card__swatch" }),
    el("span", { class: "theme-card__name", text: item.name }),
    el("span", { class: "muted text-sm", text: item.text }));
  card.querySelector(".theme-card__swatch").style.cssText =
    "display:block;width:100%;height:34px;border:1px solid " + tone.line +
    ";border-radius:" + tone.radius +
    ";background:linear-gradient(90deg," + tone.bg + " 60%," + tone.brand + " 60%);";
  card.style.cssText = "cursor:pointer;text-align:left;display:grid;gap:4px;padding:10px;" +
    "background:var(--card);border:1px solid var(--line);border-radius:10px;" +
    "color:var(--ink);font:inherit;";
  card.addEventListener("click", async () => {
    markThemeCard(box, item.id);
    await applyTheme(item.id, opts);
  });
  return card;
}

function themeSelector(settings, opts) {
  const current = settings.theme || getTheme();
  const box = el("div", { class: "grid grid-2" });
  for (const item of THEMES) box.append(themeCard(item, opts, box));
  markThemeCard(box, current);
  return el("div", { class: "stack" },
    el("h3", { text: "Тема оформления" }),
    el("p", { class: "muted text-sm", text: "Применяется мгновенно; выбор сохраняется в настройках клуба." }),
    box);
}

export function renderSettingsTab(opts) {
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
    el("h3", { text: "Настройки клуба" }),
    logoEditor(settings, opts),
    make("club_name", "Название клуба"),
    make("phone", "Телефон"),
    make("city", "Город"),
    themeSelector(settings, opts),
    el("div", { class: "row" }, btn("Обновить превью", "ghost", () => opts.refresh())));
}
