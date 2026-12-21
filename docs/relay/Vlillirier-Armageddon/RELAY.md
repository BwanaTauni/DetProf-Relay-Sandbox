# RELAY — транспорт передачи (машинный формат)

## META

seal: Vlillirier-Armageddon
branch: arena/3e20d522-detprof-relay-sandbox
created: 2026-12-21T16:42:06+00:00
protocol: DetProf_v3.3
mode: PILOT_DRIVEN
status: волна W79 закрыта, локальный коммит сделан, push запрещён

## FILE_MAP

U web_index src/web/index.html - 68 -> raid:off bud:- entry:no nb:-
U web_app src/web/app.js - 441 -> raid:off bud:- entry:no nb:-
(loc по `wc -l`, оба файла с LF в конце; соседи nb не менялись)

## DIFFS

W79 STEP 1 — инициализация, шапка, навигация, загрузка бренда/логотипа:
- index.html: удалён мёртвый inline-скрипт темы (localStorage magma-theme);
  добавлен индикатор сети #net-status (chip--warn, role=status).
- app.js: boot рисует шапку/подвал сразу (кэш или FALLBACK), страница — из
  кэша мгновенно или скелетон; loadAndPaint перерисовывает только при
  реальной разнице снапшотов (без прыжков при F5); единая тема — больше
  не ставится data-theme из localStorage (блоки ставят «editorial»);
  applyLogo: mark по умолчанию, img раскрывается по onload, на onerror —
  обратно на mark; net-state (online/offline + failure) и тосты; makeData
  единый конструктор данных; tolerant к data=null.

## BENCH

detprof run (после волны): ЖЁЛТЫЙ, exit 10
G1 ok: нарушений 0, замечаний 8, файлов 27
G2 ok: нарушений 0, замечаний 2
G3b ok: щуп убил 5/5, покрытие 100%
G4 ok: site_check/run: мед 0.119ms / бюджет None — без блокировки
G5 ok: нарушений 0
site_check: GREEN, 14 файлов, 3718 строк, нарушений 0, замечаний 0
headless проверка (jsdom, 5 сценариев, 22 проверки): все OK
  a) F5 без кэша — шапка сразу, контент, навигация, подвал
  a2) управляемый клиент — скелетон до ответа, затем рендер
  b) F5 с кэшем — мгновенный рендер, перерисовки нет (renderPage=1)
  c) битый логотип — mark виден, img скрыт, url в data
  d) offline/online — индикатор сети виден/скрыт

## NEXT_PROMPT

Волна W79 закрыта локальным коммитом. Ждать следующую [PILOT|WAVE:...]
директиву; push — только по явному «Одобряю push». Пломбы не перепечатаны.

## ATTACH

(нет привязок — скриншоты браузерного прогона не сделаны: в среде нет
браузера; проверка выполнена через headless DOM-симуляцию jsdom)
