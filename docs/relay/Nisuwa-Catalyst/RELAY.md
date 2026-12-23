# RELAY — транспорт передачи (машинный формат)

## META
- Сессия: Nisuwa-Catalyst
- Ветка: arena/ced44147-detprof-relay-sandbox (от main 266ca15a)
- Дата: 2026-12-22
- Протокол: DetProf_v3.3
- Режим: PILOT_DRIVEN
- Задача: новая платформа клуба Magma (Главная, Команда, Клубы, Статьи + #admin)

## FILE_MAP
- docs/relay/Nisuwa-Catalyst/variant-1-editorial.html — схема «Редакционная колонка»
- docs/relay/Nisuwa-Catalyst/variant-2-split.html — схема «Разделённый экран»
- docs/relay/Nisuwa-Catalyst/variant-3-magazine.html — схема «Журнальная сетка»
- docs/relay/Nisuwa-Catalyst/RELAY.md — этот файл
- docs/relay/Nisuwa-Catalyst/JOURNAL.md — журнал сессии

## DIFFS
- Волна 1.0: созданы 3 схемы макета в docs/relay/Nisuwa-Catalyst/ (docs/relay/** вне лимитов и вне проверок G1–G5)
- Состояние стенда до волн: `python -m detprof run` — КРАСНЫЙ (код 20), G1: 4 нарушения «вне билета» (вывод назвал src/web/admin.js, src/web/blocks.js, src/web/inline_edit.js), G2/G3b/G4/G5 зелёные
- Служебные файлы (STATUS.md, HEATMAP.md, detprof/reports/) меняли только команды стенда

- W1 (волна 2.1): src/web/index.html (48 строк) + src/web/styles.css (430 строк) переписаны по варианту 1 «Редакционная колонка»; вход только по #admin; связь web_themes->web_styles убрана; run ЖЁЛТЫЙ (10), нарушений 0

- W2 (волна 2.2): src/web/seed.js (120 строк) + src/web/config.js (18 строк) — демо-данные и конфиг Sandbox Demo DB mode (демо-вход admin/magma-demo); в MAP добавлена строка web_config; run ЖЁЛТЫЙ (10), нарушений 0

- FIX:W02 шаг 1: причина красного отчёта — 7 строк длиннее 100 знаков в seed.js (до 139); seed.js переписан с переносами (193 строки, данных те же), config.js чист; остаток: 4 длинные строки в index.html волны 2.1 (вне этой волны)

- W03 (волна 2.3): db.js (168 строк) + blocks.js (214 строк) — Sandbox Demo DB (localStorage, демо-вход admin/magma-demo) и реестр из 7 типов блоков с разметкой для On-Air; стыки web_db->web_seed, web_db->web_config; пломбы перепечатаны по одобрению (26 файлов); run ЖЁЛТЫЙ (10), нарушений 0

- W04 (волна 2.4): app.js (94 строки) + ui.js (92 строки) — роутинг #home/#team/#clubs/#articles и скрытый #admin (без кнопки в шапке), журнальная подача страниц, сайдбар списков навигации/рубрик/статей; стыки web_app->web_blocks, web_db, web_ui, web_admin; пломбы ждут перепечатки заказчиком; run ЖЁЛТЫЙ (10), нарушений 0

- Пломбы перепечатаны по одобрению (26 файлов, штамп DFFBB4E0 - Abune - Nestor); локальный коммит; сигнал OK для запуска W05; служебные замечания стенда оправданы (6 файлов движка почти полны, шапка карты, 2 обещания формата)

- W05 (волна 2.5): admin.js (426 строк) + admin_data.js (171 строка) — полностраничный вход #admin и панель: акцент в реальном времени, конструктор с перетаскиванием и стрелками, вкладки контента; стыки web_admin->web_admin_data/web_ui/web_inline_edit и web_admin_data->web_config/web_blocks/web_db; старая связь admin->admin_content убрана; run ЖЁЛТЫЙ (10), нарушений 0

- W06 (волна 2.6): admin_content.js (254 строки) + blocks.js (262 строки) — полное редактирование команды/клубов/статей/рубрик с выбором рубрик, каталог из 9 типов блоков с параметрами и перестановкой moveInArray; стыки web_blocks->web_admin_content и web_admin_content->web_db; run ЖЁЛТЫЙ (10), нарушений 0

- W07 (волна 2.7): inline_edit.js (150 строк) + index.html (54 строки) — On-Air с реальным сохранением после перезагрузки, слой правки на каждой странице, маршруты #home-стиля, без длинных строк; установщик редакторов W06 подключён; QA двойной роли 19/19; dist/src/web пересобран; пломбы у заказчика

- W01 (фаза W01–W03): index.html (50 строк) + db.js (537 строк) — живой Supabase: 8 таблиц Studio, вход auth+rpc('is_admin'), CDN jsdelivr, SEED-резерв при заглушках или без сети; синий акцент #2563eb/#3b82f6 вместо красных образцов; QA 20/20; пломбы перепечатаны по предодобрению

- W02: styles.css (432 строки) + themes.css (177 строк) — публичный акцент стал синим #2563eb; изолированные темы админки .admin-studio-dark (Studio #171717/#1f1f1f/#2e2e2e, акцент #3b82f6) и .admin-studio-light (#2563eb); контракт сохранения темы по email (magma_theme::<email>); QA 11/11; пломбы у заказчика

- W03: admin.js (661) + admin_data.js (419) — #admin как Supabase Table Editor: 8 таблиц, сетка с фильтром/сортировкой/+ Insert/массовым удалением/пагинацией, конструктор блоков с On-Air, темы по email (magma_theme::<email>); QA 18/18; dist пересобран; push по одобрению

- W04: db.js (728) + blocks.js (308) — адаптер legacy-схемы Supabase (module/settings/page_id, content_html/category/created_at, gyms->clubs), записи без поломки legacy-колонок, без SEED-вспышки, живой фолбэк главной; renderBlock для обеих форм блоков; QA 16/16; пломбы предодобрены

- W05: app.js (100) + admin.js (666) — #admin монтируется без заглушки, mountAdmin именованный+default, импорты admin↔admin_data сверены (21 имя), вход Supabase Auth + rpc('is_admin'); QA 6/6 + 5/5; dist пересобран; push по одобрению

- W06: index.html (80) + styles.css (474) — публичные шапка/подвал в одну строку (MAGMA, разделы, синие образцы #2563eb), скрытие в admin-mode, студия на весь экран, левая панель 180px с подписями; QA 12/12; пломбы предодобрены

- W08: db.js (797) + inline_edit.js (201) — вычистка таблиц убрана, построчные updateRow/insertRow/deleteRows с маппингом колонок, плавающая панель On-Air с откликом сохранения; QA 8/8 + 5/5; пломбы предодобрены

- W09: admin.js (639) + admin_data.js (425) — все поля статей/залов редактируемы без заглушки, конструктор (DnD+стрелки) пишет точечно в page_blocks, тумbler On-Air в плавающей плашке; dist пересобран; QA 9/9+8/8; push

- W10: styles.css (533) + inline_edit.js (251) — липкий подвал, категории сайдбара ссылками с активом, панель #onair-bar с тумблером «Режим правки: ВКЛ/ВЫКЛ» и статусом; статьи/блоки правятся на blur; QA 10/10 + 10/10

- W11: app.js (215) + ui.js (129) — рубрики из категорий статей с фильтром ленты, полный текст #article/<id> по клику, #clubs (залы+расписание), #team (тренеры); QA 6/6 + 6/6; push запрещён

- W12: admin.js (657) + admin_data.js (440) — 6 колонок статей точечно, маппинг gyms name->title/schedule->hours/note->description без 400, page_blocks «заголовок/текст», плашка «✓ сохранено в page_blocks»; dist пересобран; QA 4/4 + 8/8; push

- W13: db.js (800) + inline_edit.js (319) — gyms пишут name без переименования (400 устранён), строковые id статей + getArticle, тумблер On-Air в шапке вместо образцов акцента, все тексты правятся с outline-подсветкой; QA 4/4 + 10/10

- W14: admin.js (680) + admin_data.js (443) — CSS chip без разрывов, кнопка «Сбросить демо» удалена, палитра 8 акцентов с сохранением для сайта, 6 колонок articles без «Только чтения» (String-id); dist пересобран; QA 4/4 + 9/9; push

- W15: app.js (238) + inline_edit.js (366) — тело статьи как санитизированный HTML (без <script>/on*/javascript:), тумблер On-Air на всех маршрутах (body.dataset.route), клики по правимым ссылкам не уводят, rich-тела блоков правятся с сохранением innerHTML; QA 7/7 + 7/7

- W16: admin.js (744) + styles.css (545) — дубль renderPalette устранён (renderAccentPalette), модалка textarea+Сохранить для длинных текстов (>50), сетка 1120px, перенос рубрик, бейдж строкой; QA 12/12

- W17: admin.js (800) + admin_data.js (468) — «Обзор проекта» (статус базы, счётчики, 5 карточек перехода), русские разделы меню с описанием и иконками, акцент #3b82f6; dist пересобран; QA 17/17; push

## BENCH
- G4 (на старте): site_check/run медиана 0.119 мс (справочно, без блокировки)

## NEXT_PROMPT
- Заказчик выбирает вариант макета (1/2/3) → далее волны кода в src/web/* по директивам [PILOT|WAVE:...]: brief → правка ≤2 файлов + MAP.md → run → отчёт 10 строк → relay check → локальный коммит
- При кодировании: вычистить старый интерфейс (файлы вне билета), не переиспользовать старые стили Magma

## ATTACH
- variant-1-editorial.html
- variant-2-split.html
- variant-3-magazine.html
