# MAP v3 | project=DetProf-stand | entry=src/nodes/site_check.py | loc=54/80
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
U site_check src/nodes/site_check.py - 176 -> raid:off bud:- entry:yes nb:site_rules
U site_rules src/site_rules.py - 173 -> raid:off bud:- entry:no nb:-
U web_index src/web/index.html - 103 -> raid:off bud:- entry:no nb:-
U web_styles src/web/styles.css - 397 -> raid:off bud:- entry:no nb:-
U web_builder_css src/web/builder.css - 2 -> raid:off bud:- entry:no nb:-
U web_login src/web/login.js - 249 -> raid:off bud:- entry:no nb:-
U web_admin src/web/admin.js - 158 -> raid:off bud:- entry:no nb:-
U web_auth src/web/auth.js - 219 -> raid:off bud:- entry:no nb:-
U web_app src/web/app.js - 154 -> raid:off bud:- entry:no nb:-
U web_db src/web/db.js - 297 -> raid:off bud:- entry:no nb:-
U web_blocks src/web/blocks.js - 298 -> raid:off bud:- entry:no nb:-
U web_widgets src/web/widgets.js - 309 -> raid:off bud:- entry:no nb:-
U web_router src/web/router.js - 124 -> raid:off bud:- entry:no nb:-
U web_builder src/web/builder.js - 323 -> raid:off bud:- entry:no nb:-
U web_admin_articles src/web/admin_articles.js - 175 -> raid:off bud:- entry:no nb:-
U web_admin_data src/web/admin_data.js - 189 -> raid:off bud:- entry:no nb:-
U web_admin_settings src/web/admin_settings.js - 91 -> raid:off bud:- entry:no nb:-
U web_admin_pages src/web/admin_pages.js - 243 -> raid:off bud:- entry:no nb:-
U web_home src/web/views/home.js - 324 -> raid:off bud:- entry:no nb:-
U web_schedule src/web/views/schedule.js - 187 -> raid:off bud:- entry:no nb:-
U web_articles src/web/views/articles.js - 200 -> raid:off bud:- entry:no nb:-
U web_seeder src/web/seeder.js - 163 -> raid:off bud:- entry:no nb:-
U pages_sql supabase/migrations/001_pages_blocks.sql - 138 -> raid:off bud:- entry:no nb:-
U core_tests tests/test_core_regression.py - 51 -> raid:off bud:- entry:no nb:site_check
U web_seed src/web/seed.js - 339 -> raid:off bud:- entry:no nb:-
U web_mod_core src/web/modules/core_widgets.js - 206 -> raid:off bud:- entry:no nb:-
U web_mod_content src/web/modules/content_widgets.js - 189 -> raid:off bud:- entry:no nb:-
U web_admin_editors src/web/admin_editors.js - 272 -> raid:off bud:- entry:no nb:-
U web_admin_blocks src/web/admin_blocks.js - 210 -> [renderBlocksTab → pagePicker, addForm, blockCard → cardSettings → settingNode; patch, move, removeBlock] | nb:-
U web_admin_content src/web/admin_content.js - 274 -> [renderArticlesTab, renderGymsScheduleTab, renderSettingsTab → buildEditor; loadQuill; photoField] | nb:-
U web_migration_v2 src/web/supabase_migration_v2.sql - 160 -> [create if not exists pages, page_blocks; alter page_blocks (show_title, title_color, settings, slot); демо-данные on conflict do nothing] | nb:-
