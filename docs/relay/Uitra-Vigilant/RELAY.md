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
MAP.md - карта, loc по wc -l

## DIFFS
W70 index.html: +1 строка, link themes.css после styles.css
W70 db.js: +80 строк: readCache/writeCache/clearCache, getTheme/setTheme, loadRows SWR, invalidate чистит localStorage
W69 styles.css: +45 строк: [data-theme] cloud/strict/slate/editorial, html scrollbar-gutter, .logo flex-shrink:0
W69 index.html: +1 строка: инлайн-скрипт темы из localStorage до CSS

## BENCH
run: ЖЁЛТЫЙ RUN:10 (норма для веб-волн); G1 нарушений 0; G2 0; G3b 5/5; G5 0
relay: ЗЕЛЁНЫЙ Uitra-Vigilant

## NEXT_PROMPT
Волна W71: создать src/web/themes.css и перенести туда [data-theme] блоки из styles.css (2 файла + MAP.md); затем волны: admin_content.js+admin_data.js (селектор темы в «Настройки клуба», сохранение в site_settings.theme), app.js (синхронная гидрация из localStorage при загрузке), blocks.js (ЗАЛ по gym_id), db.js при необходимости.

## ATTACH
docs/relay/Uitra-Vigilant/JOURNAL.md
