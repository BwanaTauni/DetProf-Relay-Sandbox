# MAP v3 | project=DetProf-stand | entry=src/nodes/site_check.py | loc=38/80
# legend: U=node E=edge A=asset | col2: *=под пломбой -=живой | col5: -> = без договорных стыков (техзона) | bud:- = бюджета нет
U config detprof/config.py - 101 -> raid:off bud:- entry:no nb:seals,cli
U relay detprof/relay.py - 185 -> raid:off bud:- entry:no nb:config,seals
U relay_check detprof/relay_check.py - 164 -> raid:off bud:- entry:no nb:relay,config,seals
U relay_templates detprof/relay_templates.py - 69 -> raid:off bud:- entry:no nb:-
U seals detprof/seals.py - 217 -> raid:off bud:- entry:no nb:config,cli
U cli detprof/cli.py - 237 -> raid:off bud:- entry:no nb:main,config,seals,fixtures,gate_util
U main detprof/__main__.py - 10 -> raid:off bud:- entry:no nb:cli
U schema detprof/schema.py - 214 -> raid:off bud:- entry:no nb:rules
U rules detprof/rules.py - 145 -> raid:off bud:- entry:no nb:schema
U g1 detprof/g1_integrity.py - 227 -> raid:off bud:- entry:no nb:config,seals,maplib,wavelock
U maplib detprof/maplib.py - 206 -> raid:off bud:- entry:no nb:-
U fixtures detprof/fixtures.py - 249 -> raid:off bud:- entry:no nb:schema,rules
U g2 detprof/g2_contracts.py - 250 -> raid:off bud:- entry:no nb:fixtures,schema,rules,config,gate_util
U probe detprof/probe.py - 242 -> raid:off bud:- entry:no nb:config,fixtures
U bench detprof/bench.py - 242 -> raid:off bud:- entry:no nb:config,heatmap
U heatmap detprof/heatmap.py - 137 -> raid:off bud:- entry:no nb:bench,config
U g5 detprof/g5_seams.py - 199 -> raid:off bud:- entry:no nb:g2,rules,schema
U build detprof/build.py - 248 -> raid:off bud:- entry:no nb:bench,config,fixtures,gate_util,heatmap,seals,wavelock
U brief detprof/brief.py - 99 -> raid:off bud:- entry:no nb:config,seals,wavelock
U wavelock detprof/wavelock.py - 220 -> raid:off bud:- entry:no nb:config,seals
U gate_util detprof/gate_util.py - 153 -> raid:off bud:- entry:no nb:config,probe,heatmap,fixtures
U site_check src/nodes/site_check.py - 193 -> raid:off bud:- entry:yes nb:site_rules
U site_rules src/site_rules.py - 173 -> raid:off bud:- entry:no nb:-
U web_index src/web/index.html - 80 -> raid:off bud:- entry:no nb:-
E web_inline_edit web_ui # inline_edit.js: импортирует el, toast из ui.js
E web_inline_edit web_db # inline_edit.js: импортирует getPageBlocks, updateBlockProps, loadRows, updateRow из db.js
E web_inline_edit web_admin_content # inline_edit.js: подключает редакторы контента к панели
U web_inline_edit src/web/inline_edit.js - 366 -> raid:off bud:- entry:no nb:web_ui,web_db,web_admin_content
U web_themes src/web/themes.css - 177 -> raid:off bud:- entry:no nb:-
E web_styles web_themes # styles.css: @import тем админки themes.css
U web_styles src/web/styles.css - 545 -> raid:off bud:- entry:no nb:web_themes
U web_ui src/web/ui.js - 129 -> raid:off bud:- entry:no nb:-
E web_db web_seed # db.js: SEED - резерв при заглушках/без сети; при ключах - пустое состояние до загрузки
E web_db web_config # db.js: namespace-импорт config.js (CONFIG, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, CLUB_FALLBACK)
U web_db src/web/db.js - 800 -> raid:off bud:- entry:no nb:web_seed,web_config
U web_seed src/web/seed.js - 193 -> raid:off bud:- entry:no nb:-
U web_config src/web/config.js - 18 -> raid:off bud:- entry:no nb:-
E web_blocks web_admin_content # blocks.js: редакторы контента + renderBlock для обеих форм блоков
U web_blocks src/web/blocks.js - 308 -> raid:off bud:- entry:no nb:web_admin_content
E web_app web_blocks # app.js: импортирует renderBlock из blocks.js
E web_app web_db # app.js: импортирует данные и настройки из db.js
E web_app web_ui # app.js: импортирует el, toast, каркас из ui.js
E web_app web_admin # app.js: динамически импортирует admin.js (mountAdmin или default)
U web_app src/web/app.js - 229 -> raid:off bud:- entry:no nb:web_blocks,web_db,web_ui,web_admin
E web_admin web_db # admin.js: вход signIn (Supabase Auth + rpc is_admin)
E web_admin web_admin_data # admin.js: таблицы Studio, темы по email, блоки конструктора
E web_admin web_ui # admin.js: импортирует toast из ui.js
E web_admin web_inline_edit # admin.js: динамически импортирует inline_edit.js (On-Air)
U web_admin src/web/admin.js - 744 -> raid:off bud:- entry:no nb:web_admin_data,web_db,web_ui,web_inline_edit
E web_admin_content web_db # admin_content.js: импортирует данные из db.js
U web_admin_content src/web/admin_content.js - 254 -> raid:off bud:- entry:no nb:web_db
E web_admin_data web_config # admin_data.js: импортирует CONFIG из config.js
E web_admin_data web_blocks # admin_data.js: импортирует BLOCK_TYPES из blocks.js
E web_admin_data web_db # admin_data.js: импортирует данные из db.js
U web_admin_data src/web/admin_data.js - 443 -> raid:off bud:- entry:no nb:web_config,web_blocks,web_db
U pages_sql supabase/migrations/001_pages_blocks.sql - 138 -> raid:off bud:- entry:no nb:-
U core_tests tests/test_core_regression.py - 51 -> raid:off bud:- entry:no nb:site_check
U web_migration_v2 src/web/supabase_migration_v2.sql - 160 -> [create if not exists pages, page_blocks; alter page_blocks (show_title, title_color, settings, slot); демо-данные on conflict do nothing] | nb:-
