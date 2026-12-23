# JOURNAL — журнал сессии (простым русским языком)

## Журнал

- 2026-12-23 — старт сессии. Ветка arena/4e867fcb-detprof-relay-sandbox от 593c3f5.
- Базовый прогон `run` до правок: ЖЁЛТЫЙ после открытия билета (до билета был КРАСНЫЙ: 12 эталонных SVG из fixtures/showcase_batch числились «вне билета»).
- `relay check` до правок: КРАСНЫЙ (сессии не было) → `relay init` создал сессию Rancer-Apocalypse → `relay check` ЗЕЛЁНЫЙ.
- W01 LIMITS_RAISE: detprof/config.py — FILE_MAX_LINES 250→450, FUNC_MAX_LINES 40→50, FILE_MAX_COLS 100→120. AGENT.md — строка 3.9 обновлена под новые лимиты (138 строк, лимит 150).
- Итог прогона после правок: КРАСНЫЙ только по пломбам (2 файла MODIFIED). По правилу 3.7 это норма фазы правки; перепечатка пломб — только по «Одобряю пломбы» заказчика (I-8).
- Не сделано в W01: FILE_WARN_LINES оставлен 230 (в задании не указан).
- Push не выполнялся.
- W02 LIMITS_PROPAGATE: tests/test_limits.py (4 теста, 4/4 ок), коммит e06e659. Карта не менялась тогда.
- Одобрено заказчиком «Одобряю вручную MAP»: MAP.md — добавлен emb_dst_routes (86 строк), платформенные файлы src/nodes/site_check.py (193) и src/site_rules.py (173) зарегистрированы как узлы без удаления; импортные рёбра dst_io→dst_routes, dst_routes→satin/planner, site_check→site_rules описаны; loc renderer 261, shader 196 — по факту.
- W03 RENDER_LAYERS: RenderConfig.layer (full|fabric|stitch|tech), _keep_stitch() в renderer.py. Проверка на 01_source_flat.png (31518 стежков): full 2262027 пикс., fabric 2214072 (без стежков), stitch 2166558, tech 482255 (underlay). Регрессия tests.test_core_regression 8/8 ок.
- Ограничение W03: в renderer есть только underlay как технический слой; edge_run, tie-in/tie-off и jumps здесь отдельных kind нет — их разделение оставлено на W16/W17.
- Пломба 8CF4D48A не затронута (src/ вне области пломб); перепечатка не нужна.
- W04 RENDER_CANCEL: planner.py — RenderCancelled, _check_cancel(); cancel-токен в plan_embroidery_png (фазы load и по регионам) и в render_plan/render_to_png (проверка каждые 256 стежков). Файл при отмене не пишется. Проверка: отмена плана — мгновенно; отмена рендера через 3 проверки — 0.56 с, файл не создан; рендер без отмены — 2302x1957, 18020056 байт.
- MAP: loc planner 250, renderer 264, shader 196 — по факту (G1 перепроверен).
- Не сделано в этом ходе: W05 API_JOBS (src/web/api.py + server.py) и W06 UI_ABORT (docs/app.js + editor.js) — отложены, нужен «Продолжай».
- W05 API_JOBS: src/web/server.py — модель задач: POST /api/jobs {op: render|export, payload} -> 202 + id; GET /api/jobs/<id> -> статус (queued/running/done/cancelled/error); POST /api/jobs/<id>/cancel. Задачи выполняются по одной (общий _RUN_LOCK). src/web/api.py — cancel протянут через render/_png_bytes/export до render_plan.
- Проверка W05 (локальный сервер в процессе): submit -> poll -> done с preview; отмена задачи в очереди -> cancelled; неверная операция -> 400; неизвестная задача -> 404.
- MAP: web_api loc 226, web_server loc 191 и импорт web_server->emb_planner описан.
- Ограничение: готовые задачи хранятся в памяти без очистки (локальный стенд).
- W06 UI_ABORT: docs/app.js — post() принимает signal; runJob() ставит задачу на /api/jobs, опрашивает каждые 150 мс и при отмене шлёт cancel; renderNow() создаёт AbortController на каждый рендер (старый отменяется), затуманивает превью на время расчёта; setViewMode() отменяет рендер, при возврате в «реализм» пересчитывает; pagehide отменяет рендер. docs/editor.js — смена качества отменяет рендер перед новым.
- Проверка W06: node --check для app.js и editor.js — синтаксис ок. Ручной тест переключения режимов в браузере НЕ выполнялся — нужен.
- Слайдер «До/После» не запускает рендер (он только меняет clip-path), поэтому отмена на слайдере не добавлена — отмечено как отклонение от спецификации.
- MAP: web_app docs/app.js 275, web_editor docs/editor.js 166.
- W07 RENDER_TILES: renderer.py — стежки готовятся один раз (_stitch_jobs), затем раскладываются по полосам высотой 256 px (tile_px); пустые полосы пропускаются; внутри полосы порядок стежков сохранён. Паритет: полосы 64 px и 256 px дают байт-в-байт тот же результат, что HEAD (проверено на 01_source_flat.png, 2302x1957).
- Отклонение: regions.py НЕ менялся — per-tile bbox из масок регионов не сделан; скорость не выросла (замер: 9.1 с против 9.4 с у HEAD), ускорение рендера — не цель этой волны, его даёт W08/W17.
- MAP: emb_renderer loc 294.
- W08 PLAN_SKIP_EMPTY: planner.py — регионы с area<=0 пропускаются до оцифровки. Паритет: стежки 31518, sha256 совпал с HEAD на 01_source_flat.png. Пустых регионов в тестовом плане 0 — выигрыша по времени нет (5.44 с HEAD / 5.76 с новая, шум замера). plan_helpers.py не менялся (кэш distance transform и fixed-point не сделаны — отклонение).
- PUSH POINT 1 пройдена без push по указанию заказчика.
- W09 VECTOR_TRANSFORM: svg_io.py — композиция матриц (viewBox × вложенные transform) уже была в _walk/_canvas_box; добавлено: обводка любой толщины остаётся векторным контуром (порог w>1.5 снят). Проверка корпуса 12/12: число объектов old == new (ZERO dropped), ошибок парсинга нет. svg_colors.py не менялся.
- W10 VECTOR_CONTAINER (частично, без отдельной правки): контуры уже идут векторами в region.outline (extract_regions передаёт doc.shapes polygons); растеризация остаётся для маски регионов. Полный перевод планирования на векторы не сделан — отложено как большой архитектурный шаг.
- W11 VECTOR_BBOX_AUTO_CENTER + W12 FIT_TO_CANVAS: svg_io.py — _fit_to_canvas(): bbox по истинным векторам всех не-фоновых фигур, центр холста, поле FIT_MARGIN=12.5 % (ограничивающая ось ровно 12.5 %, вторая — симметрично больше). Фон не трогается, размер холста сохранён. Проверка 12 SVG: min_margin >= 12.5 % и симметрия L=R, T=B; объекты не потеряны (counts совпадают с W09).
- W14 VECTOR_IMPORT_TESTS: tests/test_vector_import.py — корпус 12 SVG: парсинг и число объектов > 0; поля >= 12.5 % и симметрия; плюс синтетика: смещённый viewBox центрируется, тонкий контур (0.5) сохраняется как отдельный объект, слой fabric не содержит стежков. PUSH POINT 2 пройдена без push.
- W10 (переделка): regions.py — _rescue_lost_shapes(): фигура, не покрывшая ни одной ячейки сетки после растеризации, записывается в карту по своему контуру (вершины и рёбра), деталь остаётся объектом. Синтетика: тонкий контур 0.15 сохраняется. Корпус: без пикселей остаются 74 фигуры tastejs, 1 peas-in-pod, 1 silk — вероятно перекрыты более поздними слоями, НЕ проверено; это открытый вопрос.
- Ограничение: svg_io.py в этой переделке не менялся — центрирование в svg_io остаётся (W11 перенесёт его в regions.py + plan_helpers.py).
- W11 (переделка): centering/Fit перенесены в regions.py: fit_document() и FIT_MARGIN=0.125, вызывается в extract_regions до растеризации; математика — plan_helpers.fit_transform() (чистая функция). plan_helpers больше не импортирует regions на верхнем уровне (Region только для аннотаций). Проверка 12 SVG: min_margin 12.5 %, симметрия, число объектов не меняется; тесты 6/6.
- Ограничение: svg_io.py всё ещё содержит свой _fit_to_canvas (W12). Двойной проход идемпотентен (k=1 на втором), но дубль логики остаётся — убрать в волне, где svg_io станет разрешённым файлом.
