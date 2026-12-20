# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: волна 1.1 закрыта (2026-12-20T14:36Z)
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 44 строки (было 42), дрейфа нет
- новые узлы: pages_sql supabase/migrations/001_pages_blocks.sql (138), web_seeder src/web/seeder.js (163)
- боевой код: src/nodes/site_check.py, src/site_rules.py — не менялся
- веб: src/web/* — legacy; цель: модульная пересборка (MAGMA)

## DIFFS
- волна 1.1: +2 файла (SQL-миграция pages/page_blocks с заглушками; автосевер seeder.js с fallback из памяти); MAP.md +2 строки
- данные клуба не тронуты: статьи, залы, расписание, админы сохранены

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- следующая волна (1.2): ядро модульной системы — реестр модулей с схемами настроек и рендер упорядоченных блоков (слот main/sidebar, заголовки, фоны)
- запреты: push только по «Одобряю push»; пломбы только по «Одобряю пломбы»; правка строго по билету; конфиги config.js/config.local.js не трогать

## ATTACH
- run: ЖЁЛТЫЙ (G1 ok, G2 ok, G3b 5/5, G5 ok; G4 skip); relay check: см. журнал; коммит локальный
