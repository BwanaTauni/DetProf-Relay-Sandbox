# RELAY — транспорт передачи (машинный формат)

## META

- session: Moclinamaud-Nightmare
- branch: arena/57593e6e-detprof-relay-sandbox
- engine: DetProf v3.3 (Python 3.11.2), stdlib only (I-1)
- seal-id: C282E1C8 - Sujarento - Kikimora (не перепечатана: нет «Одобряю пломбы»)
- wave-1: d7d4849 — userscripts/google-ai-chat-tidier.user.js, loc=249, run=10, relay=0
- wave-2: ba42dc4 — чистка при загрузке, loc=244, run=10, relay=0
- wave-3: 47c378a — автопоиск блоков, loc=229, run=10, relay=0
- wave-W05/W06 (tools/calc_demo.py): отозвано заказчиком, `restore` -> удалено 1, возвращено 0
- лимиты: 250 строк / 100 колонок / 40 строк на функцию — соблюдены (факт: 229 / 97)

## FILE_MAP

| путь | роль | loc | строка/ширина | комментарий |
| --- | --- | --- | --- | --- |
| userscripts/google-ai-chat-tidier.user.js | userscript-чистильщик чата ИИ | 229 | 97 |Tampermonkey, @run-at document-start |
| MAP.md | исполняемая карта | 24 | 96 | узел `tidier`, nb:- (Js-ассет, питоновских импортов нет) |
| docs/relay/Moclinamaud-Nightmare/JOURNAL.md | нарратив сессии | — | — | вне лимитов (RELAY_EXEMPT) |
| docs/relay/Moclinamaud-Nightmare/RELAY.md | транспорт | — | — | вне лимитов (RELAY_EXEMPT) |

## DIFFS

- волна 1 -> 2 (смена модели работы):
  - `@run-at document-idle` -> `@run-at document-start`; `boot()` вызывается сразу.
  - наблюдатель: `document.body` -> `document.documentElement || document`.
  - `DEFAULTS.keep: 8` -> `keep: 5`, `keepHidden: 16` -> `3`, `perPass: 40` -> `60`.
  - добавлено: `maxNodes: 9000` (аварийная чистка поверх защиты стриминга),
    `cutLoad: true` (однократный `window.stop()` при `readyState === "loading"`),
    `stripAttrs: true` (`jsdata`/`jsmodel`/`data-*`/значения длиннее 160),
    `n.innerHTML = ""` перед `n.remove()`, класс `gact-live`
    (`content-visibility: auto`) для выживших блоков.
  - удалено: панель настроек (`buildPanel`/`paintPanel`, ~40 строк) -> пункты
    меню Tampermonkey + `prompt()`; профиль `aistudio`.
- волна 2 -> 3:
  - добавлено: `autoDiscover()` (повторяющиеся дети с текстом > 200 символов
    вокруг контейнера поля ввода), `stats.mode`, `stats.found`,
    `__gact.autoFind` для ручной проверки; значок различает
    «профиль» / «автопоиск» / «блоков не видно».
  - сжаты вспомогательные функции (`seen`, `textOf`, `observe`, `render`,
    `trimNow`) — файл ушёл с 268 на 229 строк.

## BENCH

- G4 speed: skip — замеров ещё нет (`detprof run`: «G4 skip: замеров ещё нет»),
  узел лежит в `userscripts/`, вне `src/nodes`, бюджет в MAP не задан (`bud:-`).
- Время прогонов рубежей (факт по выводу команд): run ~0.45–0.51 с,
  relay check ~0.46 с, node --check < 0.1 с.
- Стоимость самой чистки на стороне вкладки не замерялась: браузера в песочнице
  нет. Проверка перенесена к заказчику: `__gact.turns()`, `__gact.stats`.

## NEXT_PROMPT

Волна W07 (по желанию заказчика, одна из):

1. «W07: добавить в tidier выгрузку убираемых блоков в .txt (GM_download) перед
   удалением, чтобы история не терялась безвозвратно.»
2. «W07: добавить профиль по актуальной разметке — приложу скриншот DOM,
   впиши селекторы и режим „только картинки/код“.”
3. «W07: добавить перехват fetch/XHR, чтобы блокировать запрос длинной истории
   целиком (нужен URL из вкладки Network).»
4. «Одобряю пломбы» — перепечатать пломбы (`python -m detprof seal --approve`).

## ATTACH

[ATTACH: artifacts/google-ai-mode-dom.png]
