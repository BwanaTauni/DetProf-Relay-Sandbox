# RELAY — транспорт передачи (машинный формат)

## META
branch=arena/a3355cb4-relay-project | base=f5a8607 | seal_name=Amamake-Legion | seal_id=B34AA399 - Todifrauan - Dominix (не перепечатана) | waves=1.1,1.2,3,4,5 | коммиты локальные, push запрещён

## FILE_MAP
detprof/config.py | изменён | 95 -> 101 строк | COMMANDS +relay (7); RELAY_ROOT, RELAY_STATE, RELAY_EXEMPT, RELAY_MAX_TRIES
detprof/wavelock.py | изменён | 220 -> 220 строк | EXTRA_EXCLUDE += config.RELAY_EXEMPT
detprof/relay.py | новый | 185 строк | имена Система-Корабль, реестр .detprof/session_relay.json, relay init, seed_session
detprof/relay_check.py | новый | 158 строк | relay check: привязка, WRITE GUARD, разделы, ATTACH, PNG-пара, картинки
detprof/relay_templates.py | новый | 69 строк | stdlib PNG-писатель (zlib+struct)
detprof/cli.py | изменён | 235 -> 237 строк | подкоманда relay init|check
detprof/g1_integrity.py | изменён | 220 -> 227 строк | _exempt(): docs/relay/**, .detprof/** вне сбора .py
AGENT.md | изменён | 132 -> 138 строк | 3.6 relay check перед коммитом; 3.9 исключения; 4.1 семь команд; 7.6 блок ```text```
.clinerules | изменён | 11 -> 13 строк | правило 2 (семь команд); правило 7
.gitignore | новый | 2 строки | .detprof/, __pycache__/
MAP.md | изменён | 20 -> 23 строки | U relay, U relay_check, U relay_templates; шапка loc=23/80
docs/relay/Amamake-Legion/ | новый | RELAY.md, JOURNAL.md, artifacts/ | сессия

## DIFFS
+ config: RELAY_EXEMPT=("docs/relay", ".detprof"); RELAY_MAX_TRIES=4096
+ wavelock: EXTRA_EXCLUDE = ["SEALS.json", ".git"] + list(config.RELAY_EXEMPT)
+ relay: name_for(n, branch) = systems[h%64]-ships[(h>>16)%64], h=sha256(f"{branch}|{n}")
+ relay: pick_name() пропускает занятые имена (casefold; папки + реестр всех веток)
+ relay: init_session() mkdir(exist_ok=False), artifacts/, seed_session() режим "x"
+ relay_check: _guard() по git status --porcelain --untracked-files=all
+ g1: _exempt(rel) фильтрует _py_files()

## BENCH
run (последний): G1 RED только по пломбам (9 файлов, изменены код и AGENT.md/.clinerules); G2 ok (нарушений 0); G3b skip; G4 skip (замеров нет); G5 skip
selftest: relay 6/6; relay_check 3/3; relay_templates 5/5; wavelock 14/14
relay check (сессия Amamake-Legion): GREEN, exit 0
лимиты: relay.py 185 строк/89 кол.; relay_check.py 158/87; relay_templates.py 69/83; cli.py 237/91; g1_integrity.py 227/87 — все <=250 и <=100

## NEXT_PROMPT
Волна 6 (финал): получить «Одобряю пломбы» от заказчика -> `python -m detprof seal --approve` (только заказчик, I-8) -> `python -m detprof run` ожидать ЗЕЛЁНЫЙ -> `python -m detprof relay check` ожидать exit 0 -> отчёт 10 строк в text-блоке.

## ATTACH
нет (визуальных данных нет; скриншоты не создавались)
