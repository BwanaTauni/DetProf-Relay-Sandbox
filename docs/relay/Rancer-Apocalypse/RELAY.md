# RELAY — транспорт передачи (машинный формат)

## META
seal_name: Rancer-Apocalypse
branch: arena/4e867fcb-detprof-relay-sandbox
base: 593c3f5769bcacdf6b157a47246cb2fe475536b7
wave: W01 LIMITS_RAISE
status: local-commit, push=NOT_AUTHORIZED, seal=NOT_REPRINTED

## FILE_MAP
- detprof/config.py — LIMITS: FILE_MAX_LINES=450, FUNC_MAX_LINES=50, FILE_MAX_COLS=120 (W01, USER_PRE_AUTHORIZED)
- AGENT.md — п.3.9 под лимиты 450/120 (W01, USER_PRE_AUTHORIZED)
- MAP.md — в билете (автодобавлен brief), изменений в этой волне нет

## DIFFS
- detprof/config.py: 250→450, 40→50, 100→120 (3 константы)
- AGENT.md: 3.9 «вне лимитов 450/120» + строка о лимитах W01

## BENCH
- run (после правок): G1 RED только по пломбам [MODIFIED AGENT.md, detprof/config.py]; G2 ok; G3b ok 5/5 100%; G4 ok; G5 ok
- relay check: ЗЕЛЁНЫЙ (exit 0)

## NEXT_PROMPT
«Одобряю пломбы» — перепечатать пломбы W01 (seal --approve), затем «Дальше» → W02 LIMITS_PROPAGATE + MAP reconcile (F-MAP-1, F-MAP-2).
«Откат» — вернуть config.py и AGENT.md к резервным копиям.
«Стоп» — оставить как есть.

## ATTACH
- docs/relay/Rancer-Apocalypse/JOURNAL.md
- DETPROF_AUDIT_SPEC.md (из /tmp/arena-coding-uploads)
