# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: волны W52–W53 закрыты (2026-12-20T15:48Z)
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 48 строк (46 узлов), дрейфа нет
- W52: web_mod_core 206 (реестр виджетов + hero, stats, schedule_table, schedule_cards), web_mod_content 189 (gyms_grid, trainers_grid, articles_reader, rich_text)
- W53: web_router 124 (плавная смена вида), web_app 161 (автосев + модули)

## DIFFS
- W52: реестр самоописываемых виджетов с декларативными схемами настроек (заголовок/цвет/фон + свои поля); hero с фото из медиатеки или силуэтом каратиста; articles_reader с поиском и категориями справа
- W53: router строит вид в DocumentFragment и меняет содержимое одним шагом (старый вид живёт до готовности нового — без мигания); app.js запускает автосев seedIfEmpty и подключает модули

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- дальше по MAGMA: админ-панель (модальное окно с вкладками), очистка legacy views/blocks/builder, dist-сборка
- запреты: push только по «Одобряю push»; пломбы не перепечатывать; правка строго по билету

## ATTACH
- unittest 3/3 OK; run: ЖЁЛТЫЙ (G1 ok, G2 ok, G3b 5/5, G5 ok; G4 skip); коммиты локальные
