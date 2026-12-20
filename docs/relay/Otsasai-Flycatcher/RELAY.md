# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: волны W50–W51 закрыты (2026-12-20T15:38Z)
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 46 строк (44 узла), дрейфа нет
- W50: web_db 264 (SWR + нормализация page_blocks), web_seed 313 (плейсхолдеры + генератор миграции)
- W51: web_index 101 (чистый каркас), web_styles 252 (светлая тема + зазоры блоков)

## DIFFS
- W50: db.js — колонки show_title, title_color, settings, slot добираются по умолчанию, фильтрация на клиенте; seed.js — тренеры/достижения/расписание/блоки главной, withFallback, seedIfEmpty, buildMigrationSql
- W51: index.html — color-scheme light, убраны утилитарные классы тела, noscript; styles.css — .block--hidden и тоны фона блоков (white/slate-50)

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- дальше по плану MAGMA: модули src/web/modules/* и рендер блоков; очистка src/web/seeder.js (заменён seed.js)
- запреты: push только по «Одобряю push»; пломбы не перепечатывать; правка строго по билету

## ATTACH
- unittest 3/3 OK; run: ЖЁЛТЫЙ (G1 ok, G2 ok, G3b 5/5, G5 ok; G4 skip); коммиты локальные
