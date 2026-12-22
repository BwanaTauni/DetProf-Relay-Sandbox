/* seed.js — демонстрационный слой: сайт не показывает пустоту без базы */
import { FALLBACK } from "./db.js";

export const DAY_NAMES = ["", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

function svg(name) {
  const words = String(name || "?").trim().split(/\s+/).filter((w) => /[A-Za-zА-Яа-яЁё]/.test(w));
  const initials = (words.map((w) => w[0]).slice(0, 2).join("") || "?").toUpperCase();
  const parts = [
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 96 96'>",
    "<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>",
    "<stop offset='0' stop-color='#e0f2fe'/><stop offset='1' stop-color='#cbd5e1'/>",
    "</linearGradient></defs>",
    "<rect width='96' height='96' rx='18' fill='url(#g)'/>",
    "<text x='48' y='58' text-anchor='middle' font-family='system-ui,sans-serif'",
    " font-size='34' font-weight='700' fill='#0369a1'>" + initials + "</text>",
    "</svg>",
  ];
  return parts.join("");
}

const avatar = (name) => "data:image/svg+xml;utf8," + encodeURIComponent(svg(name));

export { avatar };

const city = FALLBACK.city || "Красноярск";
const phone = FALLBACK.phone || "";

const settings = {
  id: 1,
  club_name: FALLBACK.club_name || "Магма",
  logo_url: FALLBACK.logo_url || "",
  phone,
  city,
  __demo: true,
};

const contacts = {
  address: city + ", ул. Спортивная, 12",
  hours: "Пн–Пт 07:00–22:00 · Сб–Вс 09:00–20:00",
  phone,
  note: "Запись на первое занятие — по телефону клуба.",
  __demo: true,
};

const GYM_ROWS = [
  [1, "Магма · Центральный", "ул. Спортивная, 12"],
  [2, "Магма · Северный", "ул. Лесная, 40"],
  [3, "Магма · Речной", "наб. Енисейская, 7"],
  [4, "Магма · Южный", "пр. Победы, 55"],
];

const gyms = GYM_ROWS.map((g) => ({
  id: g[0],
  name: g[1],
  city,
  address: g[2],
  sort_order: g[0],
  __demo: true,
}));

const TIME_SLOTS = [
  "08:00–09:00", "10:00–11:00", "12:00–13:00",
  "16:00–17:00", "18:00–19:00", "19:30–20:30",
];

const GROUPS = [
  ["Начальная подготовка", "Ковалёв Алексей"],
  ["Дзюдо 7–10 лет", "Сафина Лилия"],
  ["Единоборства", "Тарасов Игорь"],
  ["Функциональный тренинг", "Морозова Анна"],
  ["Кроссфит", "Гаврилов Павел"],
  ["Гимнастика", "Белова Марина"],
  ["Бокс", "Юрченко Денис"],
  ["Стретчинг", "Романова Елена"],
];

function buildSchedule() {
  const rows = [];
  let order = 1;
  for (let day = 1; day <= 7; day += 1) {
    for (let i = 0; i < 6; i += 1) {
      const pair = GROUPS[(i * 2 + day) % GROUPS.length];
      rows.push({
        id: order,
        gym_id: ((day + i) % 4) + 1,
        day_of_week: day,
        time_range: TIME_SLOTS[i],
        group_name: pair[0],
        trainer_name: pair[1],
        sort_order: order,
        __demo: true,
      });
      order += 1;
    }
  }
  return rows;
}

const schedule = buildSchedule();

const TEAM_ROWS = [
  ["Ковалёв Алексей", "старший тренер · борьба и самбо", 2012,
    "Мастер спорта по самбо", "Тренер года 2021", "Кубок Сибири 2018"],
  ["Сафина Лилия", "тренер · дзюдо для детей", 2015,
    "КМС по дзюдо", "Лучший детский тренер 2022", "Чемпионат края 2020"],
  ["Тарасов Игорь", "тренер · единоборства", 2010,
    "Мастер спорта по ММА", "Золото Кубка России 2016", "Международный сбор 2019"],
  ["Морозова Анна", "тренер · функциональный тренинг", 2017,
    "Сертификат NSCA-CPT", "Финалист чемпионата Сибири 2021", "Марафон «Сила» 2023"],
  ["Гаврилов Павел", "тренер · кроссфит", 2014,
    "CrossFit Level-2", "Призёр Battle of Siberia 2019", "Рекорд клуба 2022"],
  ["Белова Марина", "тренер · гимнастика", 2016,
    "Мастер спорта по гимнастике", "Золото первенства СФО 2015", "Сборная края 2018"],
  ["Юрченко Денис", "тренер · бокс", 2013,
    "КМС по боксу", "Кубок Сибири 2017", "Семинар AIBA 2021"],
  ["Романова Елена", "тренер · стретчинг и восстановление", 2019,
    "Инструктор RYT-200", "Марафон гибкости 2022", "Курс реабилитологии 2023"],
];

const team = TEAM_ROWS.map((row, i) => ({
  id: i + 1,
  name: row[0],
  role: row[1],
  since: row[2],
  regalia: row.slice(3),
  photo: avatar(row[0]),
  __demo: true,
}));

const AWARD_ROWS = [
  [2026, "Сезон открыт", "42 занятия в неделю в четырёх залах клуба."],
  [2025, "Клуб года", "«Магма» — лучший спортивный клуб края по версии федерации."],
  [2025, "Команда сезона", "Восемь тренеров и более 500 занимающихся за год."],
  [2024, "Кубок Сибири", "Восемь медалей на межрегиональных соревнованиях."],
  [2023, "Детская программа", "Запущены группы начальной подготовки для детей от 4 лет."],
  [2022, "Новый зал", "Открыт зал «Речной» с зоной единоборств и гимнастики."],
];

const awards = AWARD_ROWS.map((row, i) => ({
  id: i + 1,
  year: row[0],
  title: row[1],
  text: row[2],
  __demo: true,
}));

const ART_ROWS = [
  ["Стартует новый сезон «Магмы»", "Новости",
    "<p>Открыта запись во все группы: борьба, бокс, гимнастика и функциональный тренинг.</p>" +
    "<p>Расписание уже на сайте — выбирайте удобный зал и время.</p>"],
  ["Четыре зала: выбираем удобный", "Новости",
    "<p>Центральный, Северный, Речной и Южный залы работают ежедневно с 7 утра.</p>"],
  ["Детские группы: с чего начать", "Новости",
    "<p>Первое занятие — бесплатно: тренер оценит уровень и подберёт группу.</p>"],
  ["Итоги года: 500 занимающихся", "Новости",
    "<p>За год клуб принял пятисотого участника и провёл четыре внутренних турнира.</p>"],
  ["Разминка перед тренировкой", "Тренировки",
    "<p>Пять минут суставной гимнастики снижают риск травм и разогревают мышцы.</p>"],
  ["Как ставить цели в спорте", "Тренировки",
    "<p>Работает правило маленьких шагов: недельный план, замер результата, корректировка.</p>"],
  ["Восстановление после нагрузки", "Тренировки",
    "<p>Сон, растяжка и лёгкая кардионагрузка помогают мышцам восстановиться быстрее.</p>"],
  ["Питание перед занятием", "Питание",
    "<p>Лёгкий перекус за полтора часа до тренировки — и энергии хватит на всё занятие.</p>"],
  ["Вода и электролиты", "Питание",
    "<p>Пейте воду маленькими глотками до, во время и после тренировки.</p>"],
  ["Полезный перекус после тренировки", "Питание",
    "<p>Белок и сложные углеводы в течение часа после занятия — идеальное сочетание.</p>"],
  ["Кубок Сибири: расписание стартов", "Афиша",
    "<p>Соревнования пройдут в Центральном зале. Заявки принимаются до конца месяца.</p>"],
  ["День открытых дверей в «Магме»", "Афиша",
    "<p>Бесплатные мастер-классы, экскурсии по залам и знакомство с тренерами.</p>"],
];

const articles = ART_ROWS.map((row, i) => ({
  id: i + 1,
  title: row[0],
  category: row[1],
  content_html: row[2],
  sort_order: i + 1,
  __demo: true,
}));

const pages = [
  { id: 1, slug: "home", title: "Главная", sort_order: 1, is_visible: true, __demo: true },
  { id: 2, slug: "club", title: "О клубе", sort_order: 2, is_visible: true, __demo: true },
  { id: 3, slug: "schedule", title: "Расписание", sort_order: 3, is_visible: true, __demo: true },
  { id: 4, slug: "trainers", title: "Тренеры", sort_order: 4, is_visible: true, __demo: true },
  { id: 5, slug: "articles", title: "Статьи", sort_order: 5, is_visible: true, __demo: true },
];

const menu = [
  { id: 1, title: "Главная", href: "#/", sort_order: 1, is_visible: true, __demo: true },
  { id: 2, title: "Расписание", href: "#/schedule", sort_order: 2, is_visible: true, __demo: true },
  { id: 3, title: "Тренеры", href: "#/trainers", sort_order: 3, is_visible: true, __demo: true },
  { id: 4, title: "Статьи", href: "#/articles", sort_order: 4, is_visible: true, __demo: true },
];

let blockSeq = 0;

function mk(pageId, slot, module, title, order, settings, extra) {
  return Object.assign({
    id: (blockSeq += 1),
    page_id: pageId,
    slot,
    module,
    title,
    show_title: true,
    title_color: "",
    bg_tone: "white",
    content_html: "",
    settings: settings || {},
    sort_order: order,
    is_visible: true,
    __demo: true,
  }, extra || {});
}

const blocks = [
  mk(1, "main", "hero", "Тренируйся сильнее каждый день", 1, {
    badge: "Сезон 2026",
    subtitle: "Клуб «Магма»: четыре зала, сорок два занятия в неделю и тренеры, которые ведут к результату.",
    cta_text: "Смотреть расписание",
    cta_href: "#/schedule",
    bullets: ["4 зала в городе", "42 занятия в неделю", "8 тренеров", "Группы для детей и взрослых"],
  }, { bg_tone: "brand-soft" }),
  mk(1, "main", "stats", "Магма в цифрах", 2, {}),
  mk(1, "main", "gyms_grid", "Наши залы", 3,
    { note: "Четыре зала с современным оборудованием и удобным графиком." }),
  mk(1, "main", "trainers_grid", "Тренерский состав", 4, {}),
  mk(1, "main", "schedule_cards", "Ближайшие занятия", 5, { limit: 6 }),
  mk(1, "main", "articles_reader", "Новости клуба", 6, { limit: 6 }),
  mk(1, "sidebar", "rich_text", "О клубе", 1, { cols: 1 }, {
    content_html: "<p>«Магма» — спортивный клуб для детей и взрослых: " +
      "борьба, бокс, гимнастика и функциональный тренинг.</p>",
  }),
  mk(1, "sidebar", "awards", "Достижения", 2, {}),
  mk(1, "sidebar", "contacts", "Контакты", 3,
    { address: contacts.address, hours: contacts.hours, note: contacts.note }),
  mk(2, "main", "rich_text", "О клубе «Магма»", 1, {}, {
    bg_tone: "slate-50",
    content_html: "<p>Клуб работает с 2014 года и вырос из небольшой секции борьбы " +
      "в четыре зала и восемь тренерских направлений.</p>" +
      "<p>Мы занимаемся с детьми от 4 лет и взрослыми любого уровня подготовки.</p>",
  }),
  mk(2, "main", "stats", "Клуб в цифрах", 2, {}),
  mk(2, "main", "awards", "Достижения клуба", 3, {}),
  mk(2, "main", "rich_text", "Наши принципы", 4, {}, {
    content_html: "<p>Безопасность, регулярность и уважение к спортсмену — " +
      "три принципа, на которых строится каждая тренировка.</p>",
  }),
  mk(2, "sidebar", "contacts", "Связаться с нами", 1,
    { address: contacts.address, hours: contacts.hours, note: contacts.note }),
  mk(2, "sidebar", "schedule_cards", "Ближайшие занятия", 2, { limit: 4 }),
  mk(3, "main", "schedule_table", "Расписание на неделю", 1, {}),
  mk(3, "sidebar", "rich_text", "Как записаться", 1, {}, {
    content_html: "<p>Выберите занятие в расписании и позвоните в клуб — " +
      "администратор подберёт группу и время.</p>",
  }),
  mk(3, "sidebar", "contacts", "Контакты", 2,
    { address: contacts.address, hours: contacts.hours, note: contacts.note }),
  mk(4, "main", "trainers_grid", "Команда тренеров", 1, {}),
  mk(4, "main", "rich_text", "Как мы работаем", 2, {}, {
    content_html: "<p>Каждый тренер ведёт группу по программе клуба и раз в сезон " +
      "обновляет план тренировок.</p>",
  }),
  mk(4, "sidebar", "contacts", "Запись к тренеру", 1,
    { address: contacts.address, hours: contacts.hours, note: contacts.note }),
  mk(5, "main", "articles_reader", "Статьи и новости", 1, { limit: 12 }),
  mk(5, "sidebar", "rich_text", "Рубрики", 1, {}, {
    content_html: "<p>Новости клуба, советы по тренировкам, питание и афиша соревнований.</p>",
  }),
];

const DEMO = {
  settings,
  menu,
  gyms,
  schedule,
  pages,
  blocks,
  articles,
  awards,
  team,
  contacts,
};

export { DEMO };

export function fill(kind, rows) {
  return rows && rows.length ? rows : DEMO[kind];
}
