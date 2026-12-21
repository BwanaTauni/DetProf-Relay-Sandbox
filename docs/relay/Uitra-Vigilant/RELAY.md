# RELAY — транспорт передачи (машинный формат)

## META
session: Uitra-Vigilant
branch: arena/19a99983-detprof-relay-sandbox
seal: DFFBB4E0 - Abune - Nestor
date: 2026-12-21
protocol: DetProf v3.3, волна = brief -> правка -> run -> отчёт -> коммит

## FILE_MAP
src/web/index.html - 63 - подключение styles.css + themes.css, тема до отрисовки
src/web/db.js - 323 - SWR-кэш localStorage, get/setTheme, invalidate
src/web/styles.css - 390 - 4 темы, scrollbar-gutter, .logo flex-shrink
src/web/app.js - 353 - hydrateLocal при старте, мгновенный рендер из кэша, SWR-обновление
src/web/blocks.js - 333 - gymLabel по gym_id, ЗАЛ не пустой, демо-бейдж справа
MAP.md - карта, loc по wc -l

## DIFFS
W71 app.js: +56 строк: cacheRows/hydrateLocal (тема + данные из localStorage синхронно), renderAll, boot рендерит мгновенно и обновляет по сети
W71 blocks.js: +21 строка: gymMap с числовыми/строковыми ключами, gymLabel с fallback «Зал №N»/«—», бейдж demo в правом углу card__head и hero
W70 index.html: +1 строка, link themes.css после styles.css
W70 db.js: +80 строк: readCache/writeCache/clearCache, getTheme/setTheme, loadRows SWR, invalidate чистит localStorage
W69 styles.css: +45 строк: [data-theme] cloud/strict/slate/editorial, html scrollbar-gutter, .logo flex-shrink:0
W69 index.html: +1 строка: инлайн-скрипт темы из localStorage до CSS

## BENCH
run: ЖЁЛТЫЙ RUN:10 (норма для веб-волн); G1 нарушений 0; G2 0; G3b 5/5; G5 0
relay: ЗЕЛЁНЫЙ Uitra-Vigilant

## NEXT_PROMPT
Волна W72: создать src/web/themes.css и перенести туда [data-theme] блоки из styles.css (2 файла + MAP.md); затем волны: admin_content.js+admin_data.js (селектор темы в «Настройки клуба», сохранение в site_settings.theme с fallback в localStorage через setTheme), далее db.js при необходимости.

## ATTACH
docs/relay/Uitra-Vigilant/JOURNAL.md
