# RELAY — транспорт передачи (машинный формат)

## META
branch=arena/8df23398-detprof-relay-sandbox | base=d14caa3
seal_name=Lantorn-Vedmak | waves=pilot | push=Одобряю push

## FILE_MAP
tools/arena_pilot.user.js | новый | 238 строк | шесть исправлений пилота
docs/PILOT_PROTOCOL.md | новый | 108 строк | актуальная спецификация
MAP.md | изменён | 25 строк | loc pilot=238, protocol=108

## DIFFS
+ панель height=410px, maxHeight=90vh, overflowY=scroll
+ автосохранение и восстановление всех пяти полей; режим ai по умолчанию
+ ProseMirror input + отложенный клик через setTimeout 250 мс
+ гибкий isGreen и API https://api.aitunnel.ru

## BENCH
node --check tools/arena_pilot.user.js: OK
python3 -m detprof run: 0 нарушений; exit 10 от старых предупреждений
python3 -m detprof relay check: GREEN
лимиты: userscript 238 строк, <=100 колонок; спецификация 108 строк

## NEXT_PROMPT
Коммит и push текущей ветки после финальной сверки изменённых файлов.
Пломбы не перепечатывать; временный calc_demo.py не включать.

## ATTACH
нет визуальных данных
