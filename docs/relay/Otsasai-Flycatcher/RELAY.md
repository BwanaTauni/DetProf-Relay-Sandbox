# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Otsasai-Flycatcher | ветка: arena/a3958d1c-detprof-relay-sandbox | база: 006eace
- протокол: DetProf v3.3 | этап: FIX W50 закрыт (2026-12-20T15:16Z)
- SEAL-ID: DFFBB4E0 - Abune - Nestor | пломбы: не перепечатаны

## FILE_MAP
- MAP.md: 45 строк (43 узла), дрейфа нет
- новый узел: core_tests tests/test_core_regression.py (51) nb:site_check — связь подтверждена импортом
- эталонные примеры fixtures/golden|poison/site_check не менялись

## DIFFS
- FIX W50: tests/test_core_regression.py переписан — старый тест импортировал чужой модуль src.embroidery.* (наследие соседней сессии) и падал на импорте; новый проверяет ядро: эталоны байт в байт, отказы ValueError «site_check:», чистый обход ассетов
- dist/ обновлён командой build (артефакты, по правилу «держать dist/src/web/ в актуальном виде»)

## BENCH
- G4: замеров ещё нет (skip)

## NEXT_PROMPT
- продолжить пересборку MAGMA по волнам; при необходимости — bench для рубежа G4
- запреты: push только по «Одобряю push»; пломбы только по «Одобряю пломбы»; правка строго по билету

## ATTACH
- unittest: 3 теста OK; run: ЖЁЛТЫЙ (G1 ok, G2 ok, G3b 5/5, G5 ok; G4 skip); локальный коммит без push
