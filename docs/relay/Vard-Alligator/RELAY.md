# RELAY — транспорт передачи (машинный формат)

## META
- session: Vard-Alligator
- branch: arena/beb2b026-detprof-relay-sandbox
- base: b982b09ece57d2c6fcc2181c31a108248ddb4bc5
- waves_done: W35 (96d133e), W36 (b508305), W37 (e3a20e5), W38 (1431ffd), W39 (07e4dc2), W40 (см. git log), W41 (2006311, исправление db2af8c)
- wave_open: нет
- push: выполнен в arena/beb2b026-detprof-relay-sandbox по «Одобряю push»
- seal: не перепечатана (SEAL-ID 8CF4D48A - Maurasi - Armageddon)

## FILE_MAP
- src/web/api.py (W35, W40) — plan_data, _stitch_items, _source_polylines, _plan_steps; W40: plan_data берёт last_plan, контуры масштабируются
- src/web/server.py (W35) — 208 строк: GET /api/plan_data, сброс source_text при загрузке
- docs/canvas_render.js (W36) — 274 строки: DetProfCanvas.createRenderer (web_canvas_render)
- docs/index.html (W37) — один canvas превью, HUD в статусной строке, модальный прогресс
- docs/style.css (W37) — блок W37: стейдж, нижняя статусная строка, прогресс
- docs/app.js (W38) — 355 строк: UI на рендерере, слои/режимы/zoom/шторка локально
- docs/editor.js — без изменений в W38 (applyView и drawDstPaths остались в мёртвом коде)
- MAP.md — строки web_api, web_server, web_canvas_render, web_app
- src/embroidery/dst_routes.py (W39) — 129 строк: переход над фоном начинает блок с виртуальным id, энкодер ставит TRIM; planner.py не менялся

## DIFFS
- W35: новый JSON-план для Canvas; переходы = разрывы >2.2 мм между концами стежков (phoenix: 119 против 114 у энкодера)
- W36: рендерер в одном мировом пространстве; пути собираются один раз; zoom держит точку под курсором
- W37: удалены img/svg-слои и inline-скрипт; один canvas; HUD перенесён в нижнюю строку
- W38: app.js переведён на рендерер; прогресс только при загрузке SVG и «Пересчитать»
- Известные пробелы: правки областей не видны на холсте до доработки plan_data (брать last_plan);
  trim в plan_data ещё не выдаётся; перетаскивание угла и точек контура на холсте отключено
  (остался диск угла в панели); толщина нити слайдером на холсте не меняется

## BENCH
- run: ЖЁЛТЫЙ (код 10) после каждой волны; G1 без нарушений; G2 без нарушений; G3b 5/5; G5 без нарушений
- G4: site_check/run медиана 0.119 ms (бюджета нет)
- plan_data phoenix.svg: ~0.01 с; загрузка ~0.6 с
- Canvas: замеры в браузере не выполнялись (нет браузера в песочнице); проверка логики — в Node с заглушками

## NEXT_PROMPT
- W39 и W40 выполнены. Открыто: docs/app.js — после «Пересчитать» перечитывать /api/plan_data (нужен отдельный билет).
- Отдельной волной: plan_data брать state.last_plan, чтобы правки отражались на холсте; выдавать trim в plan_data.
- Проверить интерфейс в настоящем браузере (слои, режимы, шторка, прогресс) — в песочнице браузера нет.

## ATTACH
- нет
