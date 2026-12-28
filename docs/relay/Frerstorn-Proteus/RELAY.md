# RELAY — восстановление Q1–Q4
## META
Frerstorn-Proteus SOLO recovery/q1-q424 от b9e349df82235f6c96b2648a0346c793b61ce33c
## FILE_MAP
q424 src/embroidery/machine_plan.py 441, src/embroidery/dst_routes.py 364
q423 src/embroidery/tatami.py 212, src/embroidery/plan_helpers.py 209
q422 src/web/svg_replan.py 371, tests/test_integration_scale.py 175
q420 src/embroidery/planner.py 336, tests/test_satin_safety_preservation.py 149
q417 src/embroidery/machine_plan.py 445, src/embroidery/hole_locks.py 253
q416 src/embroidery/hole_locks.py 140, src/embroidery/plan_helpers.py 186
q412 docs/app.js 450, docs/preflight.js 115
q411b docs/editor.js 435, src/web/svg_replan.py 366
q411a docs/index.html 198, docs/app.js 447
q49 docs/editor.js 435, tests/ui_profile.py 164
q48 src/web/svg_replan.py 360, tests/test_coordinate_contract.py 282
q47b docs/editor.js 435
q47a docs/editor.js 396, docs/canvas_render.js 414
q46 docs/editor.js 441
q45b2 src/embroidery/machine_plan.py 443, tests/test_hole_links.py 41
q45b1 src/embroidery/machine_plan.py 404, src/embroidery/hole_locks.py 53
q45 src/embroidery/machine_plan.py 449, tests/test_machine_plan.py 429
q44d docs/editor.js 419, docs/drawing.js 122
q44c src/web/api.py 441, tests/test_drawing_api.py 48
q44b src/web/drawing.py 113, tests/test_drawing.py 64
q43 docs/app.js 432, docs/canvas_render.js 369
q4t tests/ui_profile.py 155, AGENTS.md 21
Q4.2 docs/app.js 416, docs/editor.js 411
Q4.1b docs/app.js 393, docs/editor.js 377
Q4.1a docs/app.js 391, docs/editor.js 273
Q4.0 docs/canvas_render.js 361, docs/editor.js 252
tests/test_tatami_geometry.py 159
src/embroidery/machine_plan.py 404, tests/test_rail_satin.py 266
src/embroidery/machine_plan.py 395, src/embroidery/rail_locks.py 52
src/embroidery/machine_plan.py 444, tests/test_rail_satin.py 179
src/embroidery/machine_plan.py 430, tests/test_rail_satin.py 162
src/embroidery/rail_satin.py 213, tests/test_rail_satin.py 99
src/embroidery/machine_plan.py 377, tests/test_satin_route_pairs.py 47, MAP 52.
## DIFFS
Восстановлены правки из записи i=53, команды 8, 9 и 10. Исходный Q1 f9c9b16 не доступен для сравнения дерева.
Проверка обеих сторон между разрывами после округления сохраняет обрезку на открытой стороне.
## BENCH
На W4A воспроизведено 2 вместо 1 обрезки. После исправления 3/3, полная проверка 186/186.
Координаты DST и B совпадают для 09_synthetic_test.png (35129) и vim.svg (9549).
Сравнение с отключённым разворотом подтвердило сохранение геометрии тел на обоих примерах.
Нет прежнего внешнего набора 01/02/03 и диагностического угла 424 → 423. Повтор этих измерений не заявляется.

Q2.1 i44 · генератор одного поворота по двум кромкам. Ran 4 tests in 7.388s.

Q2.2 i43 · атомарное применение и отказ для целого региона. Ran 6 tests in 19.074s.

Q2.3 i42 · закрепки внутри контура и проверка длины. Ran 6 tests in 19.521s.

Q2.4 i41 · вынесение расчёта закрепок. Ran 6 tests in 19.244s. На рамке, клине и Vim совпали B, DST и EXP до и после выделения модуля.

Q2.5 i41/40 · проверка входа Vim и явный разворот узлов. Ran 7 tests in 28.528s. Проверены Vim и разворот узлов, полная проверка Ran 193 tests in 218.977s. Сравнение с исходным деревом Q2 недоступно.
Q3.0 · запись 39. Тестов 2, пройдены все.
Q3.1 · запись 38. Тестов 4, пройдены все.
Q3.2 · запись 37. Тестов 6, пройдены все. Полный прогон Ran 199 tests in 210.475s. На двух SVG совпали 3681 событие и шесть экспортов DST/EXP/PES.

Q4.0 · единое управление холстом. Chromium 131, локальный сервер. Проверено — gestures.

Q4.1a · групповое выделение. Chromium 131, локальный сервер. Проверено — group.

Q4.1b · редактирование узлов SVG. Chromium 131, локальный сервер. Проверено — nodes, reject.

Q4.2 · пропорциональный размер SVG. Chromium 131, локальный сервер. Проверено — resize, group, nodes, reject. Ran 199 tests in 200.997s. На двух SVG совпадают B и по три формата экспорта с контролем Q3.

Q4.T UI profile · i32/31. База полного прогона заменена на восстановленный 24b45279537f7dabaffc7036e25f864818fcdd32. Списки full 199 и ui 187. Проверен запрет на изменение ядра, API, тестов и образцов.

Q4.3 Lines · i31. Chromium, сравнение B, DST/EXP/PES и навигации, контроль двух SVG. Профиль ui 187/187.

Q4.4b drawing rectangle · i29 j3. Независимый расчёт прямоугольника и проверка префикса B, экспорт DST/EXP/PES, отказы. Ran 201 tests in 201.289s. Без подключения к API.

Q4.4c drawing_v1 API · i29 j5–6. 4/4, снимок, отказ, отмена, повтор и три экспорта. Подготовка теста восстановлена по полю drawing_base_v1, скрытая строка не считается исходной. Полный прогон на границе Q4.4d.

Q4.4d drawing UI · i29 j8–11, i28. Chromium 131, 3859 → 4353, восстановление B и исходного DST после отмены, undo и запоздалых ответов. HTTP 400 и повтор. Ran 203 tests in 233.637s.

Q4.5 tatami hole locks · i27 j6,7,9. Два выреза, отступ 0,6 мм. Проколы 24 → 17, 97 → 33. Обрезки 22 и 88 без изменений. Сверены 5874 и 7314 проколов в DST/EXP/PES. Ran 204 tests in 226.304s. Не для отшива.

Q4.5b.1 hole locks extraction · i26 j3. Совпали 5922 + 7493 события, полные планы и хеши шести экспортов, 27 целевых проверок. Полный набор в конце Q4.5b.

Q4.5b.2 hole guard · i26 j7,10. Summit 3 → 0 проходов глубже 1,2 мм. Обрезки 22 → 49 и 88 → 111. Ran 206 tests in 232.265s. Шесть экспортов сверены. Q4.5c i25 j7 только историческая диагностика, вариант отвергнут и не повторялся. Физический допуск закрыт.

Q4.6 polygons · i25 j9. Chromium 131, подтверждён прежний ложный отказ. Отмена, зум, панорамирование, вложение, касание и пересечение. После изменения узла 28840 событий. Полный прогон в конце блока редактора.

Q4.7a move rendering · i23 j4. Chromium 131, совпали хеши B, DST, EXP и PES. Полная проверка в конце Q4.7b.

Q4.7b SVG near holes · i23 j7,9. Chromium 131, сохранение B и трёх экспортов при отказе и ошибке. Ran 206 tests in 237.801s. Выпуск заблокирован до контроля Melco.

Q4.8 stable neighbours · i22 j9–10. Проверка упала до исправления. Chromium 131, шесть отличий закрепок устранены, 4722 команды совпадают. Независимые DST/EXP/PES 7420 → 7329. Полный набор на границе блока.

Q4.9 explicit handle gestures · i21 j7. Chromium, ручки и три декодера. Summit 22 → 5 выходов за допуск, контроль 10 → 0. Обрезки 49. Полный набор в конце блока.

Q4.11a dimensions · i19 j4. Chromium 131, основной и верхний выбор файла, блокировка размеров и возврат после ошибки. Полный набор в конце блока.

Q4.11b fabric and thread · i19 j7. Chromium, 3 ткани × 4 нити и прежние запросы, 6554 прокола DST/EXP/PES. Полный набор в конце блока.

Q4.12 preflight and Q4.13 acceptance · i18 j5,9,11 и i17 j2,4. Chromium 131, 1366 и 1024 × 768. Kite 6554 прокола, 60 обрезок, 62 прыжка и 2 смены. Три формата, две ширины, навигация и отмена. Ran 207 tests in 228.768s. Выпуск заблокирован.

Q4.16 shared points and locks · i13 j5,9. 683 → 605 проколов, 78 → 0 коротких связей, границы 55 рядов сохранены. CLI и 626 записей DST. Для диагностики, без допуска. Полный прогон на границе блока.

Q4.17 support points · i12 j3,6,8. Восстановлен только принятый код. 8 изменённых точек, 10 замкнутых циклов. Summit совпал целиком. Новый физический образец и DST не создавались. Полный прогон на границе блока.

Q4.20 underlay bridge · i8 j3. Сбой на дуге R7 воспроизведён до правки. 4 → 0 выходов основных стежков, 4,41 → 0,89 мм, 10 планов B совпали. 16 целевых проверок. Восемь DST, 3238 записей. Ran 208 tests in 238.275s. Остались 137 отрезков закрепок вне номинального допуска, без физического допуска.

Q4.22 scale provenance · i6 j3,4,7. Два теста воспроизводят потерю масштаба. Связи 925 и 731 → 0, пять крайних проколов на месте. DST совпадают с контролем без поля ткани.

Q4.23 continuous spans · i5 j5,10,13. Отверстие 764 → 10 связей, 3352 → 2598 проколов, 34 обрезки. Тонкая перемычка, разрывы и независимое чтение DST проверены.

Q4.24 notch guard · i4 j6,9. Переходы 1,265 и 1,676 мм устранены. Обрезки 9 → 10, пик 31. Сверены семь DST, 17675 записей. Три прежних контроля побайтово совпали. Разворот 0,5 мм остаётся. Ran 210 tests in 226.125s.
## NEXT_PROMPT
Граница восстановления. Сверка отчёта, без публикации, без Q4.25 и Q4.26.
## ATTACH
