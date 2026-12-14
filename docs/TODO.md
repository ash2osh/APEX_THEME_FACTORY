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

- `page_audit.py` never opens a collapsed side nav, so it never scores the side-menu labels (live, app 102 page 500:
  the nav was collapsed; with it opened by hand the old Citrus Pop label measured 2.3:1, the new one passes). Decide
  whether the audit should open it (DOM-only, without touching the stored nav preference).
- Run `page_audit.py --attach` once against the consumer app on its real server (CSP, session, real dialogs).
- Import this branch's CSS into app 102 (`scripts/apex-import.sh`, the user's call); the live app still serves
  the old Citrus Pop/Cobalt Press/Estate Slate side-menu colours.

## Checked live on app 102 (2026-12-14)

- Normal audit, pages 500/406/1912 in citrus-pop and velvet-signal: no page reports a redirect (APEX keeps the
  numeric URL), so nothing is measured twice.
- `--attach`, same pages: 0 console errors after the `<base href>` fix, dialog 1912 opened from 1910 by a click
  on its button, the 375 px frame width applied, and the tab was left on its URL with no frame or dialog.
