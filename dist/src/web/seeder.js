// Автосев контента страниц «Магма»: таблицы pages и page_blocks.
// Если таблицы пусты или база недоступна — богатые заглушки подставляются
// автоматически: сначала пробуем записать в базу, при отказе работаем из памяти.

import { getClient, isConfigured } from "./db.js";

export const SEED_PAGES = [
  { id: "page-home", slug: "home", title: "Главная", sort_order: 0, is_visible: true },
  { id: "page-club", slug: "club", title: "О клубе", sort_order: 1, is_visible: true },
  { id: "page-schedule", slug: "schedule", title: "Расписание", sort_order: 2, is_visible: true },
  { id: "page-trainers", slug: "trainers", title: "Тренеры", sort_order: 3, is_visible: true },
  { id: "page-articles", slug: "articles", title: "Статьи", sort_order: 4, is_visible: true }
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
      cta_href: "#contacts"
    }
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
        { value: "12", label: "лет клубу" }
      ]
    }
  },
  {
    id: "b-home-gyms", page_id: "page-home", slot: "main", module: "gyms_grid",
    title: "Наши залы", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 2, is_visible: true, settings: {}
  },
  {
    id: "b-home-news", page_id: "page-home", slot: "main", module: "rich_text",
    title: "Новости и достижения", show_title: true, title_color: "#0369a1", bg_tone: "slate-50",
    sort_order: 3, is_visible: true, settings: {},
    content_html:
      "<h3>Сезон подведён</h3>" +
      "<p>Команда «Магмы» завершила сезон: новые личные рекорды, выход в финал " +
      "городских соревнований и запуск утренних групп.</p>" +
      "<ul><li><strong>Открыт набор</strong> в группу функционального тренинга по будням.</li>" +
      "<li>Наши воспитанники взяли медали на первенстве города.</li>" +
      "<li>Стартовала программа «Первый месяц» для новичков.</li></ul>"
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
      "<p>Записаться на пробное занятие можно по телефону или через форму на сайте.</p>"
  },
  {
    id: "b-club-about", page_id: "page-club", slot: "main", module: "rich_text",
    title: "О клубе", show_title: true, title_color: "#0369a1", bg_tone: "white",
    sort_order: 0, is_visible: true, settings: {},
    content_html:
      "<p>Клуб «Магма» — это современные залы, внимательные тренеры и атмосфера, " +
      "в которую хочется возвращаться.</p>" +
      "<p>Мы верим, что регулярные тренировки меняют жизнь: укрепляют здоровье, " +
      "добавляют уверенности и дисциплины.</p>" +
      "<h3>Наши принципы</h3><ul><li>Безопасная техника важнее рекордов.</li>" +
      "<li>Программа подбирается под человека, а не наоборот.</li>" +
      "<li>Прогресс виден и измерим — от первой тренировки до соревнований.</li></ul>" +
      "<p>Приходите знакомиться: первое пробное занятие бесплатно.</p>"
  },
  {
    id: "b-club-team", page_id: "page-club", slot: "main", module: "trainers_grid",
    title: "Наша команда", show_title: true, title_color: "#0284c7", bg_tone: "slate-50",
    content_html: "", sort_order: 1, is_visible: true, settings: {}
  },
  {
    id: "b-schedule-table", page_id: "page-schedule", slot: "main", module: "schedule_table",
    title: "Расписание занятий", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true, settings: {}
  },
  {
    id: "b-schedule-cards", page_id: "page-schedule", slot: "sidebar", module: "schedule_cards",
    title: "Ближайшие занятия", show_title: true, title_color: "#0369a1", bg_tone: "slate-50",
    content_html: "", sort_order: 0, is_visible: true, settings: {}
  },
  {
    id: "b-trainers-grid", page_id: "page-trainers", slot: "main", module: "trainers_grid",
    title: "Тренерский состав", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true, settings: {}
  },
  {
    id: "b-trainers-note", page_id: "page-trainers", slot: "sidebar", module: "rich_text",
    title: "Как выбрать тренера", show_title: true, title_color: "#0369a1", bg_tone: "slate-50",
    sort_order: 0, is_visible: true, settings: {},
    content_html:
      "<p>Выберите направление: силовые, функциональные, единоборства или растяжка.</p>" +
      "<p>На первой встрече тренер проведёт диагностику и предложит план на первый месяц.</p>"
  },
  {
    id: "b-articles-reader", page_id: "page-articles", slot: "main", module: "articles_reader",
    title: "Статьи и материалы", show_title: true, title_color: "#0284c7", bg_tone: "white",
    content_html: "", sort_order: 0, is_visible: true, settings: {}
  },
  {
    id: "b-articles-about", page_id: "page-articles", slot: "sidebar", module: "rich_text",
    title: "О разделе", show_title: true, title_color: "#0369a1", bg_tone: "slate-50",
    sort_order: 0, is_visible: true, settings: {},
    content_html:
      "<p>Здесь собраны материалы клуба: разборы техники, советы по восстановлению, " +
      "питанию и режиму.</p>" +
      "<p>Все статьи пишут наши тренеры и приглашённые специалисты.</p>"
  }
];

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
