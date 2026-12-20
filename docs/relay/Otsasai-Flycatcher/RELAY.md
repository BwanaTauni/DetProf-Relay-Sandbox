# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: финальная волна W56 закрыта (2026-12-20T16:13Z)
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 51 строка (47 узлов), дрейфа нет
- W56: web_migration_v2 (идемпотентная миграция page_blocks + демо-данные), site_check (+.sql в ассетах)

## DIFFS
- W56: src/web/supabase_migration_v2.sql — create if not exists pages/page_blocks, расширение page_blocks (show_title, title_color, settings, slot) с проверкой ограничения slot, демо-данные (5 страниц, 13 блоков) с on conflict do nothing; строка идемпотентна
- W56: site_check теперь проверяет и .sql в src/web (UTF-8, LF, лимиты 500/140)

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- сборка релиза dist/src/web (build) и push по «Одобряю push»
- запреты: пломбы не перепечатывать; правка строго по билету

## ATTACH
- site_check CLI: файлов 28, нарушений 0; unittest 3/3 OK; run: ЖЁЛТЫЙ (G4 skip)
