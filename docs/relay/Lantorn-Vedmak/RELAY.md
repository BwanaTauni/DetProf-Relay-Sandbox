# RELAY — транспорт передачи (машинный формат)

## META
branch=arena/8df23398-detprof-relay-sandbox | base=d14caa3
seal_name=Lantorn-Vedmak | waves=pilot | push=после явного одобрения

## FILE_MAP
tools/arena_pilot.user.js | новый | 199 строк | Tampermonkey-пилот
docs/PILOT_PROTOCOL.md | новый | 102 строк | коды S1–S6 и протокол
MAP.md | изменён | 25 строк | узлы pilot и protocol, loc=25/80

## DIFFS
+ перетаскиваемая панель и детерминированный автомат S1–S5
+ резерв S6 через GM_xmlhttpRequest, только при включённом режиме
+ детектор стабилизации main: 4 тика по 3 секунды, tail=3500

## BENCH
node --check tools/arena_pilot.user.js: OK
python3 -m detprof run: 0 нарушений; exit 10 от старых предупреждений
python3 -m detprof relay check: GREEN
лимиты пилота: 199 строк, <=100 колонок; спецификация: 102 строки

## NEXT_PROMPT
После проверки-commit и явного «Одобряю push» отправить текущую ветку.
Не перепечатывать пломбы и не менять служебные константы DetProf.

## ATTACH
нет визуальных данных
