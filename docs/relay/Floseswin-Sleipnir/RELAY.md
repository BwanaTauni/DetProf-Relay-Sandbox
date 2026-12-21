# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Floseswin-Sleipnir
- ветка: arena/db6b83d2-detprof-relay-sandbox (от 54a6263)
- дата: 2026-12-21
- волны: W74.1 (тема editorial), W75.1 (попап управления), W76.1 (режим «На лету»), W77.1 (DnD + сетка тренеров) — в билете 2 кодовых файла + MAP.md

## FILE_MAP
- src/web/themes.css — 37 строк (W74, новый): все токены темы на `:root` — --space-1..8 (4/8/12/16/24/32/48/64), --radius-sm/md/lg (6/10/14), --accent #c2410c «Магма», --accent-strong #9a3412, --accent-soft #fbeade, --dur-fast/--dur-slow; совместимые --brand/--brand-2/--brand-soft — псевдонимы (их читает admin_content.js).
- src/web/styles.css — 360 строк (W74): компоненты без [data-theme]-тем; отбивки только var(--space-*); `html [hidden]` вместо !important; движение гасится --dur-* и точечными правилами; `.logo__mark rect` красится var(--accent).
- src/web/admin.js — 368 строк (W75): вкладки «Клуб и меню / Блоки страниц / Залы и расписание / Тренеры и статьи», старт «club», динамический импорт renderClubTab/renderTeamArticlesTab, MODULES с человеческими названиями, PALETTE «Магмы» (#c2410c/#9a3412/#1c1917/#57534e/#047857/#b45309).
- src/web/admin_content.js — 421 строка (W75): renderClubTab (лого, название, телефон, город + редактор меню menu_items: порядок/видимость/добавление/удаление), renderTeamArticlesTab (тренеры data.ctx.team + статьи с Quill); выбор тем удалён полностью (THEMES/SWATCH/themeCard/applyTheme/markThemeCard вырезаны).
- src/web/inline_edit.js — 391 строка (W77): режим «На лету»; чекбокс #live-edit-toggle рядом с «Управление», видимость синхронизирована с #btn-admin (MutationObserver hidden); contenteditable на заголовках блоков и теле rich_text; микро-кнопка 26x26 = попап цветов + drag-рукоять (draggable, dataTransfer, click-guard против ложного попапа после dragend); DnD между #view (main) и #sidebar: dragover-подсветка .live-drop, вставка по половине высоты соседа, ренумерация sort_order (i+1)*10 целевой колонки, persistMoves -> updateRow("page_blocks", {slot, sort_order}), демо-путь — тост; инжект-стили: подсветка drop-зоны, .trainer-head (grid 56px+1fr, clamp заголовка и роли в одну строку с ellipsis).
- src/web/blocks.js — 337 строк (W77): renderBlock принудительно ставит document.documentElement.dataset.theme="editorial" при отрисовке каждого блока (поверх localStorage и настроек БД); trainerCard: шапка на grid-классе .trainer-head (аватар 56px + колонка текста), имя и роль с title и одной строкой (ellipsis) — шапки всех карточек тренеров в единую сетку.
- src/web/index.html — 74 строки (W76): label.check #live-edit-wrap (hidden) после btn-admin + <script type="module" src="inline_edit.js">.
- MAP.md: web_themes(37) E-> web_styles(360); web_admin(368) E-> web_admin_content(421); web_inline_edit(280->283) E-> web_ui, E-> web_db; web_index(74).

## DIFFS
- W74: удалены все [data-theme] темы (cloud/strict/slate/editorial); синий дефолт заменён акцентом «Магма» #c2410c (синих правил в CSSOM 0); карточки #ffffff на #f7f7f5 с единым padding 24px; 2 правила с !important заменены эквивалентами; аудит 1280x800/390x844: сдвигов нет, карточки 24/24, шапка выровнена, логотип rgb(194,65,12) на первой отрисовке и после reload.
- W75: попап «Управление сайтом» перестроен на 4 вкладки с человеческими названиями; выбор тем из попапа удалён; добавлен редактор меню навигации (menu_items) во вкладку «Клуб и меню»; «Тренеры и статьи» = тренеры (только чтение) + полный редактор статей; аудит попапа на 1280x800 и 390x844: тело 24/24, карточки 16/16, поля выровнены, скролл панели работает (2701/736 и 4160/780), панель в границах, ошибок JS нет.
- W76: режим «На лету» добавлен; аудит на 1280x800 и 390x844: у гостя чекбокс скрыт, у админа виден рядом с «Управление»; включение/выключение — нулевой сдвиг (rects h1/card/header идентичны), 9 микро-кнопок ровно 26x26, 6 contenteditable-узлов, попап «Заголовок/Фон» (10 образцов) в границах вьюпорта, цвет применяется (rgb(154,52,18)), тосты корректны, ошибок JS нет; найденное аудитой переполнение шапки на мобильном (docSw 437>390) устранено fixed-чипом (<1024px), docSw вернулся к 375/390.

- W77: drag-and-drop блоков между main/sidebar в режиме «На лету» с сохранением slot и sort_order в Supabase (ренумерация целевой колонки, демо-путь — честный тост); форс data-theme="editorial" в renderBlock поверх localStorage/БД (проверено: localStorage=slate -> dataset=editorial, фон #f7f7f5); шапки карточек тренеров выровнены в единую сетку (высоты все 56px, clamp в одну строку, аватары в пределах ряда выровнены); аудит 1280x800/390x844: перенос туда-обратно OK, подсветка drop-зоны снимается, декорации на месте, переполнения нет до/во время/после, ошибок JS нет; build ЗЕЛЁНЫЙ (17 файлов).

## BENCH
- site_check: med 0.11ms, база None, бюджет None — в бюджете (замеры G4: 1, все в бюджете).

## NEXT_PROMPT
- Стыки на следующие волны: blocks.js TONES «brand-soft» #e0f2fe — голубой тон фона блока (и в inline-попапе, и в селекте админки «Мягкий синий»); db.js THEMES по умолчанию «cloud» (имя темы ни на что не влияет, но строка осталась); seed.js bg_tone «slate-50».

## ATTACH

