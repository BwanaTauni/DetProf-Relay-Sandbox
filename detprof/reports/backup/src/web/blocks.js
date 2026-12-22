/* blocks.js — реестр рендеров модулей страниц и общий каркас карточек.
   Минимальный стиль: каркас — только линия, без скруглений и ховеров.
   Любой модуль может держать кастомный HTML (custom_html) и кастомный CSS
   (custom_css) — при наличии HTML модуль рендерится из него целиком. */
import { el, demoChip, openModal } from "./ui.js";
import { publicUrl } from "./db.js";
import { DAY_NAMES, avatar } from "./seed.js";

const TONES = { white: "", "slate-50": "#f2f2f2", "brand-soft": "#f2f2f2" };

let cssSeq = 0;

function applyTone(node, tone) {
  const color = TONES[tone];
  if (color) node.style.background = color;
}

// Кастомный CSS блока: стиль в scoped-элементе, выборкой по data-css-id.
function injectBlockCss(node, block) {
  const css = block.custom_css;
  if (!css) return;
  const id = "blk" + (block.id || ++cssSeq);
  node.setAttribute("data-css-id", id);
  const style = document.createElement("style");
  style.textContent = "[data-css-id=\"" + id + "\"] {" + css + "}";
  node.prepend(style);
}

// Кастомный HTML блока: если задан — модуль рендерится из него.
function customBody(block) {
  const wrap = el("div", { class: "block-custom" });
  wrap.innerHTML = block.custom_html || "";
  return wrap;
}

function withCustom(block, build) {
  return block.custom_html ? customBody(block) : build();
}

function shell(block, inner, cls) {
  const card = el("div", { class: cls || "card" });
  applyTone(card, block.bg_tone);
  injectBlockCss(card, block);
  const kids = [];
  if (block.title && block.show_title !== false) {
    const head = el("h2", { class: "card__title", text: block.title });
    if (block.title_color) head.style.color = block.title_color;
    kids.push(head);
  }
  if (block.__demo) {
    kids.push(demoChip());
  }
  if (kids.length) card.append(el("div", { class: "card__head" }, ...kids));
  card.append(inner);
  return card;
}

function trainerNames(rows) {
  const out = [];
  for (const row of rows) {
    const name = row && row.trainer_name;
    if (name && !out.includes(name)) out.push(name);
  }
  return out;
}

function gymMap(ctx) {
  const map = new Map();
  for (const gym of ctx.gyms || []) {
    if (gym.id == null || !gym.name) continue;
    map.set(gym.id, gym.name);
    map.set(Number(gym.id), gym.name);
    map.set(String(gym.id), gym.name);
  }
  return map;
}

function gymLabel(names, row) {
  const hit = names.get(row.gym_id) || names.get(Number(row.gym_id));
  if (hit) return hit;
  if (row.gym_name) return row.gym_name;
  if (row.gym_id != null && row.gym_id !== "") return "Зал №" + row.gym_id;
  return "";
}

function scheduleRows(block, ctx) {
  const s = block.settings || {};
  const days = Array.isArray(s.days) && s.days.length ? s.days : null;
  return (ctx.schedule || []).filter((row) => {
    if (s.gymFilter && Number(row.gym_id) !== Number(s.gymFilter)) return false;
    if (days) {
      const dow = Number(row.day_of_week);
      if (!days.some((d) => d === row.day_of_week || d === dow)) return false;
    }
    return true;
  });
}

function excerpt(html) {
  return String(html || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 160);
}

function hero(block) {
  const s = block.settings || {};
  const inner = withCustom(block, () => {
    const wrap = el("div", { class: "hero__inner" });
    if (s.badge) wrap.append(el("span", { class: "hero__badge", text: s.badge }));
    if (block.title && block.show_title !== false) {
      wrap.append(el("h1", { class: "hero__title", text: block.title }));
    }
    if (s.subtitle) wrap.append(el("p", { class: "hero__sub", text: s.subtitle }));
    if (Array.isArray(s.bullets) && s.bullets.length) {
      const list = el("ul", { class: "hero__bullets" }, ...s.bullets.map((b) => el("li", { text: b })));
      wrap.append(list);
    }
    if (s.cta_text) {
      wrap.append(el("div", { class: "hero__actions" },
        el("a", {
          class: "btn btn--primary", text: s.cta_text, attrs: { href: s.cta_href || "#/" },
        })));
    }
    return wrap;
  });
  const wrap = el("section", { class: "hero" });
  applyTone(wrap, block.bg_tone);
  injectBlockCss(wrap, block);
  if (block.__demo) wrap.append(el("span", { class: "hero__demo" }, demoChip()));
  wrap.append(inner);
  return wrap;
}

function stats(block, ctx) {
  const s = block.settings || {};
  const inner = withCustom(block, () => {
    let items = Array.isArray(s.items) ? s.items : [];
    if (!items.length) {
      items = [
        { value: (ctx.gyms || []).length, label: "залов" },
        { value: (ctx.schedule || []).length, label: "занятий в неделю" },
        { value: (ctx.articles || []).length, label: "статей" },
        { value: (ctx.team || []).length, label: "тренеров" },
      ];
    }
    const grid = el("div", { class: "grid" });
    for (const item of items) {
      grid.append(el("div", { class: "card" },
        el("div", { class: "stat__value", text: String(item.value) }),
        el("div", { class: "stat__label", text: item.label })));
    }
    return grid;
  });
  return shell(block, inner);
}

function gymsGrid(block, ctx) {
  const s = block.settings || {};
  const photos = s.photos || {};
  const inner = withCustom(block, () => {
    const grid = el("div", { class: "grid" });
    for (const gym of ctx.gyms || []) {
      const path = photos[gym.id];
      const src = path ? publicUrl(path) : "";
      const img = el("img", {
        class: "cover",
        attrs: { src: src || avatar(gym.name), alt: gym.name, loading: "lazy", decoding: "async" },
      });
      img.addEventListener("error", () => {
        if (img.dataset.fallback === "1") return;
        img.dataset.fallback = "1";
        img.src = avatar(gym.name);
      });
      const meta = [gym.city, gym.address].filter(Boolean).join(", ");
      grid.append(el("div", { class: "card" }, img,
        el("h3", { class: "card__title", text: gym.name }),
        el("p", { class: "muted", text: meta })));
    }
    const kids = [grid];
    if (s.note) kids.push(el("p", { class: "muted", text: s.note }));
    return el("div", { class: "stack" }, ...kids);
  });
  return shell(block, inner);
}

function trainerCard(person) {
  const photo = person.photo || avatar(person.name);
  const role = person.role || "тренер";
  const head = el("div", { class: "trainer-head" },
    el("img", { class: "avatar", attrs: { src: photo, alt: person.name } }),
    el("div", { class: "grow" },
      el("div", { class: "card__title", text: person.name, attrs: { title: person.name } }),
      el("div", { class: "muted text-sm trainer-role", text: role, attrs: { title: role } })));
  const kids = [head];
  const regalia = Array.isArray(person.regalia) ? person.regalia : [];
  if (regalia.length) {
    kids.push(el("div", { class: "chips" },
      ...regalia.map((r) => el("span", { class: "tag", text: r }))));
  }
  if (person.since) {
    kids.push(el("p", { class: "muted text-sm", text: "В клубе с " + person.since + " года" }));
  }
  return el("div", { class: "card trainer-card" }, ...kids);
}

function trainersGrid(block, ctx) {
  const s = block.settings || {};
  const inner = withCustom(block, () => {
    const people = [...(Array.isArray(s.team) ? s.team : []), ...(ctx.team || [])];
    const seen = new Set();
    const list = [];
    for (const person of people) {
      const name = person && person.name;
      if (!name || seen.has(name)) continue;
      seen.add(name);
      list.push(person);
    }
    for (const name of trainerNames(ctx.schedule || [])) {
      if (!seen.has(name)) {
        seen.add(name);
        list.push({ name, role: "тренер", regalia: [], photo: avatar(name) });
      }
    }
    const grid = el("div", { class: "grid" });
    for (const person of list) grid.append(trainerCard(person));
    return grid;
  });
  return shell(block, inner);
}

function scheduleTable(block, ctx) {
  const inner = withCustom(block, () => {
    const rows = scheduleRows(block, ctx);
    const names = gymMap(ctx);
    const table = el("table", { class: "table table--stack" });
    const head = el("tr", {},
      ...[["День", "День"], ["Время", "Время"], ["Группа", "Группа"], ["Тренер", "Тренер"], ["Зал", "Зал"]]
        .map((t) => el("th", { text: t[1] })));
    const body = el("tbody", {});
    table.append(el("thead", {}, head), body);
    for (const row of rows) {
      const cells = [
        ["День", DAY_NAMES[row.day_of_week] || String(row.day_of_week)],
        ["Время", row.time_range || ""],
        ["Группа", row.group_name || ""],
        ["Тренер", row.trainer_name || ""],
        ["Зал", gymLabel(names, row) || "—"],
      ];
      body.append(el("tr", {}, ...cells.map(([label, text]) =>
        el("td", { attrs: { "data-label": label }, text }))));
    }
    if (!rows.length) return el("p", { class: "muted", text: "Расписание пока не заполнено." });
    return table;
  });
  return shell(block, inner);
}

function scheduleCards(block, ctx) {
  const inner = withCustom(block, () => {
    const rows = scheduleRows(block, ctx);
    const limit = Number((block.settings || {}).limit) || 8;
    const names = gymMap(ctx);
    const stack = el("div", { class: "stack" });
    for (const row of rows.slice(0, limit)) {
      const meta = [row.trainer_name, gymLabel(names, row)].filter(Boolean).join(" · ");
      stack.append(el("div", { class: "card" },
        el("div", { class: "row" },
          el("span", { class: "chip", text: DAY_NAMES[row.day_of_week] || "" }),
          el("strong", { text: row.time_range || "" }),
          el("span", { class: "grow", text: row.group_name || "" })),
        el("p", { class: "muted text-sm", text: meta })));
    }
    if (!rows.length) stack.append(el("p", { class: "muted", text: "Занятия скоро появятся." }));
    return stack;
  });
  return shell(block, inner);
}

function openArticle(article) {
  openModal({
    title: article.title,
    content: el("div", {
      class: "article-body",
      html: article.content_html || "<p>Текст готовится.</p>",
    }),
  });
}

function articleCard(article) {
  const meta = el("div", { class: "card__head" },
    el("h3", { class: "card__title", text: article.title }),
    article.category ? el("span", { class: "tag", text: article.category }) : null);
  return el("article", { class: "card article-card" }, meta,
    el("p", { class: "muted", text: excerpt(article.content_html) || "Текст готовится." }),
    el("button", { class: "btn btn--sm", text: "Читать", on: { click: () => openArticle(article) } }));
}

function articlesReader(block, ctx) {
  const s = block.settings || {};
  const inner = withCustom(block, () => {
    const limit = Number(s.limit) || 12;
    const allowed = Array.isArray(s.categories) && s.categories.length ? s.categories : null;
    const source = (ctx.articles || []).filter((a) => !allowed || allowed.includes(a.category));
    const chipsBox = el("div", { class: "chips" });
    const listBox = el("div", { class: "articles" });
    const cats = ["Все", ...new Set(source.map((a) => a.category).filter(Boolean))];
    let active = "Все";
    const paint = () => {
      listBox.replaceChildren();
      const rows = source.filter((a) => active === "Все" || a.category === active).slice(0, limit);
      if (!rows.length) listBox.append(el("p", { class: "muted", text: "Статей в этой рубрике пока нет." }));
      for (const article of rows) listBox.append(articleCard(article));
      for (const btn of chipsBox.children) {
        btn.classList.toggle("is-active", btn.textContent === active);
      }
    };
    for (const cat of cats) {
      chipsBox.append(el("button", {
        class: "chip", text: cat, on: { click: () => { active = cat; paint(); } },
      }));
    }
    paint();
    return el("div", { class: "stack" }, chipsBox, listBox);
  });
  return shell(block, inner);
}

function richText(block) {
  const s = block.settings || {};
  const inner = withCustom(block, () => el("div", {
    class: s.cols ? "article-body article-body--cols" : "article-body",
    html: block.content_html || "<p>Текст раздела готовится.</p>",
  }));
  return shell(block, inner);
}

function awards(block, ctx) {
  const inner = withCustom(block, () => {
    const s = block.settings || {};
    const items = Array.isArray(s.items) && s.items.length ? s.items : (ctx.awards || []);
    const stack = el("div", { class: "stack" });
    for (const item of items) {
      stack.append(el("div", { class: "row" },
        el("span", { class: "chip", text: String(item.year || "") }),
        el("div", { class: "grow" },
          el("strong", { text: item.title || "" }),
          el("div", { class: "muted text-sm", text: item.text || "" }))));
    }
    if (!items.length) stack.append(el("p", { class: "muted", text: "Достижения появятся в этом сезоне." }));
    return stack;
  });
  return shell(block, inner);
}

function contacts(block, ctx) {
  const inner = withCustom(block, () => {
    const s = block.settings || {};
    const site = ctx.settings || {};
    const rows = [
      ["Адрес", s.address || ""],
      ["Часы работы", s.hours || ""],
      ["Телефон", site.phone || ""],
      ["Город", site.city || ""],
      ["Примечание", s.note || ""],
    ];
    const stack = el("div", { class: "stack" });
    for (const [label, text] of rows) {
      if (!text) continue;
      stack.append(el("div", {},
        el("div", { class: "muted text-sm", text: label }),
        el("div", { text })));
    }
    return stack;
  });
  return shell(block, inner);
}

function custom(block) {
  const inner = customBody(block);
  if (!block.custom_html) inner.append(el("p", { class: "muted", text: "Кастомный код пока не задан." }));
  return shell(block, inner);
}

export const RENDER = {
  hero,
  stats,
  gyms_grid: gymsGrid,
  trainers_grid: trainersGrid,
  schedule_table: scheduleTable,
  schedule_cards: scheduleCards,
  articles_reader: articlesReader,
  rich_text: richText,
  awards,
  contacts,
  custom,
};

export function renderBlock(block, ctx) {
  /* Тема одна — «editorial»: атрибут ставится принудительно поверх любых
     сохранённых настроек и localStorage при отрисовке каждого блока. */
  document.documentElement.dataset.theme = "editorial";
  const render = RENDER[block && block.module] || richText;
  try {
    return render(block || {}, ctx || {});
  } catch (err) {
    return shell(block || {}, el("p", { class: "muted", text: "Раздел временно недоступен." }));
  }
}
