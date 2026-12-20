# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: волна W50 закрыта (2026-12-20T15:35Z), волна W51 в работе
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 46 строк (44 узла), дрейфа нет
- web_db src/web/db.js — 264 строки: кэш SWR + нормализация page_blocks (show_title, title_color, settings, slot) без падения на старой схеме БД
- web_seed src/web/seed.js — 313 строк: плейсхолдеры (тренеры, достижения, расписание, блоки главной), withFallback, seedIfEmpty, buildMigrationSql

## DIFFS
- W50: db.js (устойчивое чтение pages/page_blocks: select("*") + клиентская нормализация и фильтрация), seed.js (новый модуль контента)
- src/web/seeder.js остаётся до волны очистки: его роль выполняет seed.js

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- W51: src/web/index.html, src/web/styles.css — чистый каркас и светлая тема
- запреты: push только по «Одобряю push»; пломбы не перепечатывать; правка строго по билету

## ATTACH
- unittest 3/3 OK; run: ЖЁЛТЫЙ (G1 ok, G2 ok, G3b 5/5, G5 ok; G4 skip); коммит локальный
