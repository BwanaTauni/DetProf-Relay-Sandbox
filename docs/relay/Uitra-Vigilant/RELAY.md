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
src/web/admin_content.js - 324 - селектор 4 тем с превью в «Настройки клуба»
src/nodes/site_check.py - 193 - whitelist тем в CSS [data-theme=…]
src/web/index.html - 69 - скрипт темы разбит на строки ≤140
MAP.md - карта, loc по wc -l

## DIFFS
W72b index.html: +6 строк: инлайн-скрипт темы перенесён на 7 строк ≤140 (фикс ширины 191>140 из W69)
W72a admin_content.js: +65 строк: THEMES/SWATCH, themeCard/themeSelector/markThemeCard/applyTheme, сохранение site_settings.theme с fallback в localStorage
W72a site_check.py: +17 строк: THEME_IDS/THEME_RE/theme_issues, whitelist cloud/strict/slate/editorial для CSS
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
Функция тем завершена (W69–W72): 4 темы, мгновенный рендер, селектор в админке с сохранением в site_settings.theme. Возможные следующие волны: admin_data.js (админ-таблицы данных), вынести [data-theme] блоки в themes.css (файл уже подключён в index.html).

## ATTACH
docs/relay/Uitra-Vigilant/JOURNAL.md
