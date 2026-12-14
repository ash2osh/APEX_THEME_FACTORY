# To-do

## Ideas from a consumer app audit (2026-12-14) — done

1. Build-time contrast check of each theme's own colour pairs: `theme.sh check` → `THEME_PAIR_CONTRAST`
   (`lib/theme_factory/checks.py`). Citrus Pop, Cobalt Press and Estate Slate failed on the selected side-menu label
   (primary on the dark side bar, 2.3–3.3:1) and now set `--app-text-chrome-selected` (6.3–8.0:1). White on orange
   or on a light primary was the consumer app's own CSS, not a theme pair; see item 4.
2. Card View pitfall: `.agents/knowledge/pitfalls/1-ut-iris-css.md` §1.15, `docs/CONSUMER_CSS.md` §4, linter rule
   `CARD_OUTER_LEVEL`.
3. Versioned app-facing variables: `--tf-*` with `--tf-api-version: 1` in `static-files/css/foundation/tokens.css`,
   documented in `docs/CONSUMER_CSS.md` §1 (a test keeps the two in step).
4. Guide and linter for consumer CSS: `docs/CONSUMER_CSS.md`, `tools/consumer_css_lint.py`.
5. `tools/page_audit.py --attach` for consumer apps on another server (pitfalls §4.16).
6. Fewer audit false positives: contrast samples `elementsFromPoint` (pitfalls §4.17); redirected pages are measured
   again after 2.5 s.
7. Dialog footer slots: `lib/theme_factory/dialog_slots.py`, run by `tests/run-offline.sh`; app 102 passes.

## Open

- Run the normal `page_audit.py` once on app 102 and check how many pages report `redirect`: if APEX rewrites
  `/10` to the page alias, every page is measured twice (+2.5 s) and `path_changed` should ignore alias rewrites.
- Run `page_audit.py --attach` once against the consumer app on its real server, and once against local app 102.
  So far its browser code is proven on a local harness page in a real browser (X-Frame-Options DENY page loaded,
  sibling tree-nav fill scored 2.31:1, 375 px overflow caught, dialog opened by a click), not against APEX.
