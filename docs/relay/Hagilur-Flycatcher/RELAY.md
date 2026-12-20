# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Hagilur-Flycatcher
- ветка: arena/4a7df359-detprof-relay-sandbox
- SEAL-ID: DFFBB4E0 - Abune - Nestor (без перепечатки)
- дата: 2026-12-20

## FILE_MAP
- src/web/index.html — единственный HTML: шапка, дропдаун, main+sidebar, футер, корни модалок
- src/web/styles.css — токены и компоненты светлой темы, mobile-first @media
- src/web/ui.js — DOM-набор: el, модалки, тосты, пустые состояния, скелетон
- src/web/db.js — Supabase-клиент, кэш TTL 30 с, загрузчики, CRUD, вход, медиа
- src/web/seed.js — демо-данные и SVG-аватары data:-URI
- src/web/blocks.js — реестр RENDER из 10 модулей блоков
- src/web/app.js — загрузка, hash-роутер, шапка, сборка страниц
- src/web/admin.js — админ-панель: блоки страниц, вкладки, живое превью
- src/web/admin_content.js — вкладки «Статьи» и «Настройки клуба» (W68)
- src/web/admin_data.js — вкладка «Залы и расписание» (W68)

## DIFFS
- W64: полный снос старого слоя src/web до brief; каркас index.html + styles.css
- W65: ядро ui.js + db.js
- W66: демо-слой seed.js + реестр blocks.js
- W67: фасад app.js + админ-каркас admin.js
- W68 (план): admin_content.js + admin_data.js, сборка dist, смотровой прогон

## BENCH
- G4: замеров ещё нет (skip); прогон run ~0,7 с; RESULT.json wall_ms=6 (relay)

## NEXT_PROMPT
- Продолжить: W68 — редакторы статей, залов и настроек, затем сборка и смотровой прогон

## ATTACH
- Живой список страниц: см. JOURNAL.md, раздел «Зонд страниц» (проба недоступна из песочницы)
