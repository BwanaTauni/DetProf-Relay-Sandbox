# RELAY — транспорт передачи (машинный формат)

## META
- сессия: Floseswin-Sleipnir
- ветка: arena/db6b83d2-detprof-relay-sandbox (от 54a6263)
- дата: 2026-12-21
- волна: W74.1 — единственная тема «editorial» (билет: src/web/themes.css, src/web/styles.css, MAP.md)

## FILE_MAP
- src/web/themes.css — 37 строк (новый): все токены темы на `:root` — --space-1..8 (4/8/12/16/24/32/48/64), --radius-sm/md/lg (6/10/14), --accent #c2410c «Магма», --accent-strong #9a3412, --accent-soft #fbeade, --dur-fast/--dur-slow; совместимые имена --brand/--brand-2/--brand-soft оставлены как псевдонимы (их читает admin_content.js).
- src/web/styles.css — 360 строк: компоненты без [data-theme]-тем; каждая отбивка через var(--space-*); правило `html [hidden]` вместо `!important`; движение гасится токенами --dur-* и точечными `html .toast`/`html .skeleton__bar` в prefers-reduced-motion; `.logo__mark rect` красится var(--accent).
- MAP.md: узел web_themes (37) + web_styles (360->), E-ребро web_themes -> web_styles (потребление токенов).

## DIFFS
- удалены все [data-theme] блоки cloud/strict/slate/editorial и их точечные переопределения (было 4 темы);
- синий дефолт (#0369a1/#0284c7, голубой hero-градиент) заменён акцентом «Магма» #c2410c — синих правил в CSSOM 0;
- карточки: белые #ffffff на подложке #f7f7f5, padding 24px (--space-5) единый;
- 2 правила с !important заменены эквивалентами без потери поведения;
- визуальный аудит (headless Chromium): 1280x800 и 390x844 — горизонтального сдвига нет, карточки 24/24, gaps stack 16 / grid 24, центры шапки 32/32, логотип rgb(194,65,12) на первой отрисовке и после reload.

## BENCH
- site_check: med 0.11ms, база None, бюджет None — в бюджете (замеры G4: 1, все в бюджете).

## NEXT_PROMPT
- W75: редизайн админ-попапа в понятные человеку секции.
- Стыки на следующие волны (в W74 не входили): admin_content.js держит карточки тем cloud/strict/slate (теперь визуально неактивны), db.js по умолчанию отдаёт «cloud», blocks.js TONES содержит голубой #e0f2fe — заменить при правке JS.

## ATTACH

