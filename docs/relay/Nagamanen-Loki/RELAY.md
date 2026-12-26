# RELAY — транспорт передачи (машинный формат)

## META
- session: Nagamanen-Loki
- branch: arena/56fdbf4a-detprof-relay-sandbox
- base: 57537a035c5960015ad21a140d70e8c5761ecca4 (main)
- spec: DETPROF_V3.5 HYBRID VECTOR CAD ENGINE (W48–W57), MIGRATION_MODE=HYBRID_COMPATIBLE
- wave_open: нет (W49–W57 закрыты; последняя — W57)
- waves_done: Boot, W48a, W48b, W49, W50, W51, W52, W53, W54, W55, W56, W57
- push: НЕ ВЫПОЛНЯЛСЯ (запрет AGENT.md; нужен ответ заказчика «Одобряю push»)

## FILE_MAP
- AGENT.md (W48a) — v3.5; п.2.1 I-1 снят: numpy, shapely, pyembroidery; detprof/ только stdlib
- detprof/config.py (W48a) — 107 строк; VERSION="3.5"; I1_MODE; EXTERNAL_ALLOWED; EXTERNAL_INSTALL_FILE
- MAP.md (W48a, W49, W50–W57) — loc узлов: config 107, g1 238, svg_io 432, regions 449, dst_routes 203, motifs 225, tatami 179, api 323, dst_io 264; A requirements
- requirements.txt (W48b) — numpy==2.4.6, shapely==2.2.0, pyembroidery==1.5.1
- detprof/g1_integrity.py (W48b) — внешние пакеты берутся из config.EXTERNAL_ALLOWED; detprof/ только stdlib
- src/embroidery/svg_io.py (W49) — 432 строки; paint item = заливка ИЛИ обводка; nonzero по умолчанию; evenodd отдельно; обводка цвета ткани отбрасывается (W09)
- src/embroidery/regions.py (W49, W55) — 449 строк; векторные области Shapely + производные растровые маски; кольцо и дыры в общей системе координат; размеры рамки в памяти
- src/embroidery/dst_routes.py (W50) — 203 строки; карта покрытия вместо обхода регионов
- src/embroidery/motifs.py (W51) — 225 строк; граница маски считается на numpy
- src/embroidery/tatami.py (W52) — 179 строк; выборка вдоль луча на numpy
- src/embroidery/dst_io.py (W57) — 264 строки; сверка с независимым читателем pyembroidery
- src/web/api.py (W56) — 323 строки; в ответе региона поле vector: кольцо, дыры, точная площадь
- renders/illuminati.dst (W54) — файл машины пересобран движком v3.5: стежков по воздуху нет
- tests/ — 49 проверок; добавлены test_dst_export.py (W57) и проверки в test_dst_routes, test_underlay_methods, test_vector_import, test_e2e_stress

## DIFFS
- Boot: baseline run ЖЁЛТЫЙ (10), relay check КРАСНЫЙ (20) -> relay init создал Nagamanen-Loki
- W48a: политика I-1 (два файла); W48b: requirements.txt и allowlist импортов
- W49: гибрид vector/raster: paint items в svg_io, векторные области в regions
- W50: карта покрытия для переходов (numpy) — экспорт DST в 3.1 раза быстрее, байт в байт тот же файл
- W51: граница мотива на numpy — порядок рёбер прежний, строчка прежняя
- W52: выборка татами по лучу на numpy — отрезки совпадают с прежними (4800 лучей)
- W53: две устаревшие проверки приведены к правилам движка (закрепка W16; витрина из 12 файлов; белые заливки — часть рисунка)
- W54: файл машины Illuminati пересобран (было 12 стежков по воздуху 9.6–14.6 мм, стало 0; IoU 0.98796)
- W55: кольцо и дыры региона в общей системе координат; размеры рамки запоминаются
- W56: веб отдаёт векторную геометрию региона
- W57: сверка экспорта DST с независимым читателем pyembroidery

## BENCH
- baseline run: G1 ok (нарушений 0, замечаний 15, файлов 47); G2 ok; G3b ok 5/5; G4 ok; G5 ok
- W49 run: ЖЁЛТЫЙ (10) — G1 ok (нарушений 0, замечаний 17), G2 ok, G3b ok 5/5, G4 ok, G5 ok; relay check ЗЕЛЁНЫЙ (0)
- финальный run (W57): ЖЁЛТЫЙ (10) — G1 ok (нарушений 0, замечаний 17, файлов 47), G2 ok (0/2), G3b ok (5/5, 100%), G4 ok (мед 0.119 мс), G5 ok (0); relay check ЗЕЛЁНЫЙ (0)
- проверки: 49 из 49 проходят (на старте серии было 39 с тремя падениями)
- витрина (12 SVG): регионов 472 (как в W49), стежков 233398 (как в W49); экспорт DST 10.85 с -> 3.35 с
- профиль крупнейшего файла: 3.94 с -> 2.79 с; доля татами 0.73 с -> 0.24 с

## NEXT_PROMPT
- серия W48–W57 закрыта; ждём слова заказчика «Одобряю push»
- push только по этому слову; пломбы не перепечатывались (самоперепечатка запрещена)

## ATTACH
- нет
- W48a: пломбы перепечатаны по одобрению заказчика, run ЖЁЛТЫЙ (10), локальный коммит; разрешено идти до W57 без остановок на ASK.
- W48b: requirements.txt (3 пина); allowlist импортов в g1_integrity; MAP: g1 loc 238, A requirements
- W49: карта обновлена (svg_io 432, regions 450); run ЖЁЛТЫЙ (10), relay check ЗЕЛЁНЫЙ (0)
- W50: карта покрытия; экспорт DST 10.85 с -> 3.45 с, все 12 файлов побайтово те же
- W51–W52: numpy в мотивах и татами; строчка не изменилась, профиль 3.94 с -> 2.79 с
- W53–W54: проверки приведены к правилам движка; файл машины Illuminati пересобран без стежков по воздуху
- W55–W57: общая система координат у контуров; веб отдаёт вектор; сверка с pyembroidery
- Итог: 49 проверок из 49, run ЖЁЛТЫЙ (10) без нарушений, relay check ЗЕЛЁНЫЙ (0), все волны — локальные коммиты; push ждёт одобрения
