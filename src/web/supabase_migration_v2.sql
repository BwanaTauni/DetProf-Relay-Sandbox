-- Миграция «Магма» v2: расширение page_blocks и демо-данные.
-- Идемпотентно: повторный запуск ничего не дублирует и не ломает данные.
-- Запуск: psql "$SUPABASE_DB" -f supabase_migration_v2.sql

create table if not exists pages (
  id text primary key,
  slug text not null unique,
  title text not null default '',
  sort_order integer not null default 0,
  is_visible boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists page_blocks (
  id text primary key,
  page_id text not null references pages (id) on delete cascade,
  slot text not null default 'main' check (slot in ('main', 'sidebar')),
  module text not null,
  title text not null default '',
  show_title boolean not null default true,
  title_color text not null default '#0284c7',
  bg_tone text not null default 'white',
  content_html text not null default '',
  settings jsonb not null default '{}'::jsonb,
  sort_order integer not null default 0,
  is_visible boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists page_blocks_page_slot_idx
  on page_blocks (page_id, slot, sort_order);

-- Расширение page_blocks для старых баз: колонки настроек виджетов.
alter table page_blocks add column if not exists show_title boolean not null default true;
alter table page_blocks add column if not exists title_color text not null default '#0284c7';
alter table page_blocks add column if not exists settings jsonb not null default '{}'::jsonb;
alter table page_blocks add column if not exists slot text not null default 'main';

do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'page_blocks_slot_check'
  ) then
    alter table page_blocks
      add constraint page_blocks_slot_check check (slot in ('main', 'sidebar'));
  end if;
end
$$;

insert into pages (id, slug, title, sort_order) values
  ('page-home', 'home', 'Главная', 0),
  ('page-club', 'club', 'О клубе', 1),
  ('page-schedule', 'schedule', 'Расписание', 2),
  ('page-trainers', 'trainers', 'Тренеры', 3),
  ('page-articles', 'articles', 'Статьи', 4)
on conflict (id) do nothing;

insert into page_blocks (
  id, page_id, slot, module, title, show_title, title_color, bg_tone,
  content_html, settings, sort_order
) values
  (
    'b-home-hero', 'page-home', 'main', 'hero', '', false, '#0369a1', 'white',
    '',
    '{\"badge\":\"MAGMA\",\"subtitle\":\"Современный спортивный клуб: залы, тренеры и '
    'расписание для каждого\",\"cta_text\":\"Записаться\",\"cta_href\":\"#contacts\"}',
    0
  ),
  (
    'b-home-stats', 'page-home', 'main', 'stats', 'Клуб в цифрах', true, '#0284c7', 'slate-50',
    '',
    '{\"items\":[{\"value\":\"4\",\"label\":\"зала в городе\"},'
    '{\"value\":\"25+\",\"label\":\"тренеров\"},{\"value\":\"41\",\"label\":\"статья в базе\"},'
    '{\"value\":\"12\",\"label\":\"лет клубу\"}]}',
    1
  ),
  (
    'b-home-gyms', 'page-home', 'main', 'gyms_grid', 'Наши залы', true, '#0284c7', 'white',
    '', '{}', 2
  ),
  (
    'b-home-news', 'page-home', 'main', 'rich_text', 'Новости и достижения', true,
    '#0369a1', 'slate-50',
    '<h3>Сезон подведён</h3><p>Команда «Магмы» завершила сезон: новые личные рекорды, '
    'выход в финал городских соревнований и запуск утренних групп.</p><ul>'
    '<li><strong>Открыт набор</strong> в группу функционального тренинга по будням.</li>'
    '<li>Наши воспитанники взяли медали на первенстве города.</li>'
    '<li>Стартовала программа «Первый месяц» для новичков.</li></ul>',
    '{}', 3
  ),
  (
    'b-home-contacts', 'page-home', 'main', 'rich_text', 'Контакты', true, '#0284c7', 'white',
    '<p>Ждём вас ежедневно с 7:00 до 23:00.</p>'
    '<p><strong>Адрес:</strong> ул. Спортивная, 12, Москва<br>'
    '<strong>Телефон:</strong> +7 (495) 000-00-00<br>'
    '<strong>Почта:</strong> info@magma-club.ru</p>'
    '<p>Записаться на пробное занятие можно по телефону или через форму на сайте.</p>',
    '{}', 4
  )
on conflict (id) do nothing;

insert into page_blocks (
  id, page_id, slot, module, title, show_title, title_color, bg_tone,
  content_html, settings, sort_order
) values
  (
    'b-club-about', 'page-club', 'main', 'rich_text', 'О клубе', true, '#0369a1', 'white',
    '<p>Клуб «Магма» — это современные залы, внимательные тренеры и атмосфера, '
    'в которую хочется возвращаться.</p>'
    '<p>Мы верим, что регулярные тренировки меняют жизнь: укрепляют здоровье, '
    'добавляют уверенности и дисциплины.</p>'
    '<h3>Наши принципы</h3><ul><li>Безопасная техника важнее рекордов.</li>'
    '<li>Программа подбирается под человека, а не наоборот.</li>'
    '<li>Прогресс виден и измерим — от первой тренировки до соревнований.</li></ul>'
    '<p>Приходите знакомиться: первое пробное занятие бесплатно.</p>',
    '{}', 0
  ),
  (
    'b-club-team', 'page-club', 'main', 'trainers_grid', 'Наша команда', true,
    '#0284c7', 'slate-50', '', '{}', 1
  ),
  (
    'b-schedule-table', 'page-schedule', 'main', 'schedule_table', 'Расписание занятий',
    true, '#0284c7', 'white', '', '{}', 0
  ),
  (
    'b-schedule-cards', 'page-schedule', 'sidebar', 'schedule_cards', 'Ближайшие занятия',
    true, '#0369a1', 'slate-50', '', '{}', 0
  )
on conflict (id) do nothing;

insert into page_blocks (
  id, page_id, slot, module, title, show_title, title_color, bg_tone,
  content_html, settings, sort_order
) values
  (
    'b-trainers-grid', 'page-trainers', 'main', 'trainers_grid', 'Тренерский состав',
    true, '#0284c7', 'white', '', '{}', 0
  ),
  (
    'b-trainers-note', 'page-trainers', 'sidebar', 'rich_text', 'Как выбрать тренера',
    true, '#0369a1', 'slate-50',
    '<p>Выберите направление: силовые, функциональные, единоборства или растяжка.</p>'
    '<p>На первой встрече тренер проведёт диагностику и предложит план на первый месяц.</p>',
    '{}', 0
  ),
  (
    'b-articles-reader', 'page-articles', 'main', 'articles_reader', 'Статьи и материалы',
    true, '#0284c7', 'white', '', '{}', 0
  ),
  (
    'b-articles-about', 'page-articles', 'sidebar', 'rich_text', 'О разделе', true,
    '#0369a1', 'slate-50',
    '<p>Здесь собраны материалы клуба: разборы техники, советы по восстановлению, питанию и режиму.</p>'
    '<p>Все статьи пишут наши тренеры и приглашённые специалисты.</p>',
    '{}', 0
  )
on conflict (id) do nothing;
