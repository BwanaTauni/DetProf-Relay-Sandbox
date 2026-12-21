# RELAY — транспорт передачи (машинный формат)

## META

seal: Vlillirier-Armageddon
branch: arena/3e20d522-detprof-relay-sandbox
created: 2026-12-21T16:42:06+00:00
protocol: DetProf_v3.3
mode: PILOT_DRIVEN
status: волна W81 закрыта, локальный коммит сделан, push запрещён

## FILE_MAP

U web_admin src/web/admin.js - 449 -> raid:off bud:- entry:no nb:web_admin_content
U web_admin_content src/web/admin_content.js - 457 -> raid:off bud:- entry:no nb:web_admin
(loc по `wc -l`, оба файла с LF в конце; соседи nb не менялись)

## DIFFS

W81 STEP 1 — админ-панель «Управление»: интуитивная структура, логичные
сценарии редактирования контента и расписания, защита от ошибок, плавная
обратная связь.
- admin.js: подпись порядка меню (removeMenuItem/menuRow/addMenuItem
  читают opts.getData().menu; отрисовка перечитает данные при перерисовке —
  убран баг со ставшим порядком); moveBlock — прямой swap внутри
  data.blocks (демо-порядок сохраняется), сортировка перенумерована,
  построчное updateRow; statsItemsEditor защищён от отсутствующего
  settings; confirmAction — корректный confirm (resolve до закрытия модалки,
  ui.confirmDialog ломал OK через onClose); защищённая гоночка вкладок
  (async-загрузка пишет контент только для активной вкладки — tabSeq);
  disabled-состояние и error-тосты на refresh/logout/save/move,
  errorState с повтором в loadTabModule.
- admin_content.js: pickFile/imageOk (<= 5 МБ) во всех загрузчиках;
  Quill захват сохраняет набранный текст; saveArticle/saveMenuItem в
  try/catch; saveArticleFrom; меню целиком переподключено к
  opts.getData().menu; удаления статей и пунктов меню через confirmAction.
- MAP.md: loc web_admin 449, web_admin_content 457.

## BENCH

detprof run (после волны): ЖЁЛТЫЙ, exit 0
G1 ok: нарушений 0, замечаний 8, файлов 27
G2 ok: нарушений 0, замечаний 2
G3b ok: щуп убил 5/5, покрытие 100%
G4 ok: site_check/run: мед 0.119ms / бюджет None — без блокировки
G5 ok: нарушений 0
site_check: GREEN, 14 файлов, 3864 строки, нарушений 0, замечаний 0
headless проверка (jsdom, 3 сценария, 30 проверок, все зелёные):
  admin — модалка, 4 вкладки, карточки блоков, перестановка (stats,hero)
    и удаление блока сохраняются, вкладки рендерятся, без ошибок в консоли
    (10 проверок)
  content — клуб/меню (добавление, порядок, перерисовка), тренеры, статьи,
    поиск и фильтр по рубрике, редактор статьи (12 проверок)
  editor — захват Quill сохраняет набранный текст, сохранение в данные,
    закрытие модалки (8 проверок)

## NEXT_PROMPT

Волна W81 закрыта локальным коммитом. Ждать следующую [PILOT|WAVE:...]
директиву; push — только по явному «Одобряю push». Пломбы не перепечатаны.

## ATTACH

(нет привязок — скриншоты браузерного прогона не сделаны: в среде нет
браузера; проверка выполнена через headless DOM-симуляцию jsdom;
временные артефакты .webqa удалены перед коммитом)
