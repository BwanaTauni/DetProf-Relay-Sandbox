// Модуль seed.js — автосев контента клуба «Магма»: богатые плейсхолдеры
// (тренеры, достижения/новости, расписание по схеме schedule, блоки главной)
// и генератор SQL-миграции. Пустая база или сбой сети не роняют сайт:
// плейсхолдеры подставляются автоматически, а миграция собирается из тех
// же данных без дублей.

import { getClient, isConfigured } from "./db.js";

export const PLACEHOLDER_TRAINERS = [
  {
    id: "tr-morozov", name: "Алексей Морозов", role: "Старший тренер, каратэ",
    bio: "Мастер спорта, тренирует детей и взрослых. Верит в технику, дисциплину и спокойный прогресс.",
    achievements: ["Чемпион края 2019", "Тренер года клуба"],
  },
  {
    id: "tr-volkova", name: "Марина Волкова", role: "Тренер по растяжке и ОФП",
    bio: "Помогает поставить шпагат и укрепить спину. Ведёт утренние группы и разминки перед соревнованиями.",
    achievements: ["Сертификат FPA", "5 лет в клубе"],
  },
  {
    id: "tr-saveliev", name: "Игорь Савельев", role: "Тренер по функциональному тренингу",
    bio: "Строит программы под цель: выносливость, сила, восстановление после травм.",
    achievements: ["КМС по кроссфиту"],
  },
  {
    id: "tr-kim", name: "Дарья Ким", role: "Тренер по единоборствам",
    bio: "Ведёт спарринги и секцию самообороны. Учит контролю дистанции и работы в паре.",
    achievements: ["Призёр первенства Сибири"],
  },
  {
    id: "tr-panov", name: "Сергей Панов", role: "Тренер по силовой подготовке",
    bio: "Отвечает за силовой зал и технику безопасности при работе с весами.",
    achievements: ["Инструктор по тяжёлой атлетике"],
  },
];

export const PLACEHOLDER_ACHIEVEMENTS = [
  {
    id: "ach-final", date: "2026-11-30",
    title: "Финал городских соревнований",
    text: "Команда «Магмы» вышла в финал и взяла медали в трёх весовых категориях.",
  },
  {
    id: "ach-morning", date: "2026-11-15",
    title: "Запуск утренних групп",
    text: "Будни в 7:30 — ОФП и растяжка для тех, кто тренируется до работы.",
  },
  {
    id: "ach-first-month", date: "2026-10-20",
    title: "Программа «Первый месяц»",
    text: "Для новичков: мягкий вход, контроль техники и бесплатное пробное занятие.",
  },
  {
    id: "ach-records", date: "2026-10-02",
    title: "Личные рекорды сезона",
    text: "Одиннадцать учеников обновили личные результаты в силовых и функциональных нормативах.",
  },
];

// Расписание по реальной схеме: time_range, group_name, trainer_name, gym_id.
// Поле gym — название зала для отрисовки (fallback, без join).
export const PLACEHOLDER_SCHEDULE = [
  { id: "sch-mon", gym_id: "gym-1", day_of_week: 1, time_range: "07:30",
    group_name: "Утренний ОФП", trainer_name: "Марина Волкова", gym: "Зал №1" },
  { id: "sch-mon2", gym_id: "gym-1", day_of_week: 1, time_range: "18:30",
    group_name: "Каратэ, средняя группа", trainer_name: "Алексей Морозов", gym: "Зал №2" },
  { id: "sch-wed", gym_id: "gym-1", day_of_week: 3, time_range: "07:30",
    group_name: "Растяжка", trainer_name: "Марина Волкова", gym: "Зал №1" },
  { id: "sch-wed2", gym_id: "gym-2", day_of_week: 3, time_range: "19:00",
    group_name: "Функциональный тренинг", trainer_name: "Игорь Савельев", gym: "Зал №3" },
  { id: "sch-fri", gym_id: "gym-2", day_of_week: 5, time_range: "18:30",
    group_name: "Единоборства", trainer_name: "Дарья Ким", gym: "Зал №2" },
  { id: "sch-sat", gym_id: "gym-1", day_of_week: 6, time_range: "11:00",
    group_name: "Силовая подготовка", trainer_name: "Сергей Панов", gym: "Зал №1" },
];

// Приводим строку расписания к alias-полям, которые читает визуал
// (time, class_name, trainer, gym) — как в нормализаторе db.js.
function toDisplaySchedule(row) {
  const item = row || {};
  const timeRange = item.time_range || item.time || "";
  const group = item.group_name || item.class_name || "";
  const trainer = item.trainer_name || item.trainer || "";
  const gym = item.gym || item.gym_name || "";
  return {
    ...item,
    time: timeRange, class_name: group,
    trainer: trainer, gym: gym,
  };
}

export const SEED_PAGES = [
  { id: "page-home", slug: "home", title: "Главная", sort_order: 0, is_visible: true },
  { id: "page-club", slug: "club", title: "О клубе", sort_order: 1, is_visible: true },
  { id: "page-schedule", slug: "schedule", title: "Расписание", sort_order: 2, is_visible: true },
  { id: "page-trainers", slug: "trainers", title: "Тренеры", sort_order: 3, is_visible: true },
  { id: "page-articles", slug: "articles", title: "Статьи", sort_order: 4, is_visible: true },
];

export const SEED_BLOCKS = [
  {
    id: "b-home-hero", page_id: "page-home", slot: "main", module: "hero",
    title: "", show_title: false, title_color: "#0369a1", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true,
    settings: {
      badge: "MAGMA",
      subtitle: "Современный спортивный клуб: залы, тренеры и расписание для каждого",
      cta_text: "Записаться",
      cta_href: "#contacts",
    },
  },
  {
    id: "b-home-stats", page_id: "page-home", slot: "main", module: "stats",
    title: "Клуб в цифрах", show_title: true, title_color: "#0284c7", bg_tone: "slate-50",
    content_html: "", sort_order: 1, is_visible: true,
    settings: {
      items: [
        { value: "4", label: "зала в городе" },
        { value: "25+", label: "тренеров" },
        { value: "41", label: "статья в базе" },
        { value: "12", label: "лет клубу" },
      ],
    },
  },
  {
    id: "b-home-gyms", page_id: "page-home", slot: "main", module: "gyms_grid",
    title: "Наши залы", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 2, is_visible: true, settings: {},
  },
  {
    id: "b-home-news", page_id: "page-home", slot: "main", module: "rich_text",
    title: "Новости и достижения", show_title: true, title_color: "#0369a1",
    bg_tone: "slate-50", sort_order: 3, is_visible: true, settings: {},
    content_html:
      "<h3>Сезон подведён</h3>" +
      "<p>Команда «Магмы» завершила сезон: новые личные рекорды, выход в финал " +
      "городских соревнований и запуск утренних групп.</p>" +
      "<ul><li><strong>Открыт набор</strong> в группу функционального тренинга по будням.</li>" +
      "<li>Наши воспитанники взяли медали на первенстве города.</li>" +
      "<li>Стартовала программа «Первый месяц» для новичков.</li></ul>",
  },
  {
    id: "b-home-contacts", page_id: "page-home", slot: "main", module: "rich_text",
    title: "Контакты", show_title: true, title_color: "#0284c7", bg_tone: "white",
    sort_order: 4, is_visible: true, settings: {},
    content_html:
      "<p>Ждём вас ежедневно с 7:00 до 23:00.</p>" +
      "<p><strong>Адрес:</strong> ул. Спортивная, 12, Москва<br>" +
      "<strong>Телефон:</strong> +7 (495) 000-00-00<br>" +
      "<strong>Почта:</strong> info@magma-club.ru</p>" +
      "<p>Записаться на пробное занятие можно по телефону или через форму на сайте.</p>",
  },
  {
    id: "b-club-about", page_id: "page-club", slot: "main", module: "rich_text",
    title: "О клубе", show_title: true, title_color: "#0369a1", bg_tone: "white",
    sort_order: 0, is_visible: true, settings: {},
    content_html:
      "<p>Клуб «Магма» — это современные залы, внимательные тренеры и атмосфера, " +
      "в которую хочется возвращаться.</p>" +
      "<h3>Наши принципы</h3><ul><li>Безопасная техника важнее рекордов.</li>" +
      "<li>Программа подбирается под человека, а не наоборот.</li>" +
      "<li>Прогресс виден и измерим — от первой тренировки до соревнований.</li></ul>",
  },
  {
    id: "b-club-team", page_id: "page-club", slot: "main", module: "trainers_grid",
    title: "Наша команда", show_title: true, title_color: "#0284c7", bg_tone: "slate-50",
    content_html: "", sort_order: 1, is_visible: true, settings: {},
  },
  {
    id: "b-schedule-table", page_id: "page-schedule", slot: "main", module: "schedule_table",
    title: "Расписание занятий", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true, settings: {},
  },
  {
    id: "b-schedule-cards", page_id: "page-schedule", slot: "sidebar", module: "schedule_cards",
    title: "Ближайшие занятия", show_title: true, title_color: "#0369a1", bg_tone: "slate-50",
    content_html: "", sort_order: 0, is_visible: true, settings: {},
  },
  {
    id: "b-trainers-grid", page_id: "page-trainers", slot: "main", module: "trainers_grid",
    title: "Тренерский состав", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true, settings: {},
  },
  {
    id: "b-trainers-note", page_id: "page-trainers", slot: "sidebar", module: "rich_text",
    title: "Как выбрать тренера", show_title: true, title_color: "#0369a1",
    bg_tone: "slate-50", sort_order: 0, is_visible: true, settings: {},
    content_html:
      "<p>Выберите направление: силовые, функциональные, единоборства или растяжка.</p>" +
      "<p>На первой встрече тренер проведёт диагностику и предложит план на первый месяц.</p>",
  },
  {
    id: "b-articles-reader", page_id: "page-articles", slot: "main", module: "articles_reader",
    title: "Статьи и материалы", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true, settings: {},
  },
  {
    id: "b-articles-about", page_id: "page-articles", slot: "sidebar", module: "rich_text",
    title: "О разделе", show_title: true, title_color: "#0369a1", bg_tone: "slate-50",
    sort_order: 0, is_visible: true, settings: {},
    content_html:
      "<p>Здесь собраны материалы клуба: разборы техники, советы по восстановлению, " +
      "питанию и режиму.</p>",
  },
];

const PLACEHOLDERS = {
  trainers: PLACEHOLDER_TRAINERS,
  achievements: PLACEHOLDER_ACHIEVEMENTS,
  schedule: PLACEHOLDER_SCHEDULE,
};

export function withFallback(kind, rows) {
  const list = Array.isArray(rows) ? rows : [];
  if (list.length) { return list; }
  const picked = PLACEHOLDERS[kind] || [];
  return kind === "schedule" ? picked.map(toDisplaySchedule) : picked;
}

let memory = null;

export function getSeed() {
  return memory;
}

function useMemory() {
  memory = { pages: SEED_PAGES, blocks: SEED_BLOCKS, source: "memory" };
  return memory;
}

async function fetchTable(table, order) {
  const { data, error } = await getClient().from(table).select("*").order(order);
  if (error) { throw new Error(error.message); }
  return data || [];
}

async function fillIfEmpty(table, rows, order) {
  const found = await fetchTable(table, order);
  if (found.length) { return found; }
  const opts = { onConflict: "id", ignoreDuplicates: true };
  const { error } = await getClient().from(table).upsert(rows, opts);
  if (error) { throw new Error(error.message); }
  return rows;
}

export async function seedIfEmpty() {
  try {
    if (!isConfigured()) { return useMemory(); }
    const pages = await fillIfEmpty("pages", SEED_PAGES, "sort_order");
    const blocks = await fillIfEmpty("page_blocks", SEED_BLOCKS, "sort_order");
    memory = { pages, blocks, source: "db" };
    return memory;
  } catch (problem) {
    console.warn("Автосев из базы не удался, берём заглушки:", problem);
    return useMemory();
  }
}

function sqlQuote(value) {
  return `'${String(value ?? "").split("'").join("''")}'`;
}

function sqlPagesDdl() {
  return [
    "create table if not exists pages (",
    "  id text primary key,",
    "  slug text not null unique,",
    "  title text not null default '',",
    "  sort_order integer not null default 0,",
    "  is_visible boolean not null default true,",
    "  created_at timestamptz not null default now(),",
    "  updated_at timestamptz not null default now()",
    ");",
  ].join("\n");
}

function sqlBlocksDdl() {
  return [
    "create table if not exists page_blocks (",
    "  id text primary key,",
    "  page_id text not null references pages (id) on delete cascade,",
    "  slot text not null default 'main' check (slot in ('main', 'sidebar')),",
    "  module text not null,",
    "  title text not null default '',",
    "  show_title boolean not null default true,",
    "  title_color text not null default '#0284c7',",
    "  bg_tone text not null default 'white',",
    "  content_html text not null default '',",
    "  settings jsonb not null default '{}'::jsonb,",
    "  sort_order integer not null default 0,",
    "  is_visible boolean not null default true,",
    "  created_at timestamptz not null default now(),",
    "  updated_at timestamptz not null default now()",
    ");",
    "create index if not exists page_blocks_page_slot_idx",
    "  on page_blocks (page_id, slot, sort_order);",
  ].join("\n");
}

function sqlInsertPages(pages) {
  const rows = pages.map((page) =>
    `  (${sqlQuote(page.id)}, ${sqlQuote(page.slug)}, ${sqlQuote(page.title)},`
    + ` ${Number(page.sort_order) || 0})`);
  return ["insert into pages (id, slug, title, sort_order) values",
    rows.join(",\n"), "on conflict (id) do nothing;"].join("\n");
}

function sqlInsertBlocks(blocks) {
  const head = ["insert into page_blocks (",
    "  id, page_id, slot, module, title, show_title,",
    "  title_color, bg_tone, content_html, settings, sort_order",
    ") values"].join("\n");
  const rows = blocks.map((block) => [
    `  (${sqlQuote(block.id)}, ${sqlQuote(block.page_id)}, ${sqlQuote(block.slot)},`,
    `   ${sqlQuote(block.module)}, ${sqlQuote(block.title)},`
      + ` ${block.show_title ? "true" : "false"},`,
    `   ${sqlQuote(block.title_color)}, ${sqlQuote(block.bg_tone)},`
      + ` ${sqlQuote(block.content_html)},`,
    `   ${sqlQuote(JSON.stringify(block.settings || {}))}::jsonb,`
      + ` ${Number(block.sort_order) || 0})`,
  ].join("\n"));
  return [head, rows.join(",\n"), "on conflict (id) do nothing;"].join("\n");
}

export function buildMigrationSql() {
  return [
    "-- Миграция «Магма» (генератор seed.js): страницы и блоки страниц.",
    "-- Идемпотентно: повторный запуск ничего не дублирует и не ломает данные.",
    "",
    sqlPagesDdl(),
    "",
    sqlBlocksDdl(),
    "",
    sqlInsertPages(SEED_PAGES),
    "",
    sqlInsertBlocks(SEED_BLOCKS),
    "",
  ].join("\n");
}
