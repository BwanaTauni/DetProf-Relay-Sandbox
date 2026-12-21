# RELAY — транспорт передачи (машинный формат)

## META

seal: Vlillirier-Armageddon
branch: arena/3e20d522-detprof-relay-sandbox
created: 2026-12-21T16:42:06+00:00
protocol: DetProf_v3.3
mode: PILOT_DRIVEN
status: волна W80 закрыта, локальный коммит сделан, push запрещён

## FILE_MAP

U web_blocks src/web/blocks.js - 334 -> raid:off bud:- entry:no nb:-
U web_styles src/web/styles.css - 392 -> raid:off bud:- entry:no nb:web_themes
(loc по `wc -l`, оба файла с LF в конце; соседи nb не менялись)

## DIFFS

W80 STEP 1 — витринные модули (главная, залы, тренеры, расписание,
читалка статей): гармония пропорций, контраст, адаптивность.
- blocks.js: hero — действий только при CTA, демо-чип через класс
  (.hero__demo, без inline cssText); обложки зал — loading/decoding
  lazy; карточка тренера — класс .trainer-card; карточка статьи —
  .article-card; читалка — сетка .articles + активный чип рубрики
  (.chip.is-active); rich_text — колонки через класс
  .article-body--cols (без inline style).
- styles.css: .card — переход и подъём при наведении; .card__head .chip
  — отступ; .cover — aspect-ratio 16/9; .avatar — тонкая обводка;
  .trainer-head/.trainer-role/.trainer-card; .hero__demo; .chip.is-active;
  типографика .article-body (17px/1.65, 70ch) + --cols; .articles/
  .article-card; hover расписания; 720px — zebra таблицы, stat 36px,
  заголовок hero letter-spacing; 1024px — сетки 32px, hero 48px,
  статьи — auto-fill сетка.

## BENCH

detprof run (после волны): ЖЁЛТЫЙ, exit 10
G1 ok: нарушений 0, замечаний 8, файлов 27
G2 ok: нарушений 0, замечаний 2
G3b ok: щуп убил 5/5, покрытие 100%
G4 ok: site_check/run: мед 0.119ms / бюджет None — без блокировки
G5 ok: нарушений 0
site_check: GREEN, 14 файлов, 3747 строк, нарушений 0, замечаний 0
headless проверка (jsdom + расчёт контраста, 4 сценария, 38 проверок):
  boot — главная рендерится без ошибок в консоли
  showcase — все 10 модулей рендерит корректно (19 проверок)
  contrast — 12 пар токенов, все >= 4.5:1 (AA)
  csslint — 34 класса blocks.js покрыты CSS, min-width 720/1024, без
    !important (3 проверки)

## NEXT_PROMPT

Волна W80 закрыта локальным коммитом. Ждать следующую [PILOT|WAVE:...]
директиву; push — только по явному «Одобряю push». Пломбы не перепечатаны.

## ATTACH

(нет привязок — скриншоты браузерного прогона не сделаны: в среде нет
браузера; проверка выполнена через headless DOM-симуляцию jsdom и
расчёт контраста; временные артефакты удалены перед коммитом)
