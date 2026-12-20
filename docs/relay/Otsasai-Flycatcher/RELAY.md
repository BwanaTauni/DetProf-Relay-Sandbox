# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: волна W52 закрыта (2026-12-20T15:46Z), W53 в работе
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 48 строк (46 узлов), дрейфа нет
- web_mod_core src/web/modules/core_widgets.js (206): реестр виджетов, hero (фото/силуэт каратиста), stats, schedule_table, schedule_cards
- web_mod_content src/web/modules/content_widgets.js (189): gyms_grid, trainers_grid, articles_reader (поиск + категории справа), rich_text

## DIFFS
- W52: модульная система виджетов — каждый модуль самоописываем, схема настроек (заголовок/цвет/фон + свои поля) регистрируется в реестре; функция длиннее 40 строк раздроблена после замечания утилиты
- W53 (в работе): router.js, app.js — плавный роутер без мигания

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- W53: плавный роутер (DocumentFragment, сверка swap без очистки старого вида) + app.js на модулях
- запреты: push только по «Одобряю push»; пломбы не перепечатывать; правка строго по билету

## ATTACH
- unittest 3/3 OK; run: ЖЁЛТЫЙ (G1 ok, G2 ok, G3b 5/5, G5 ok; G4 skip)
