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

- Run `page_audit.py --attach` once against the consumer app on its real server (CSP, session, real dialogs).
- Optional future **APEX-native Theme Studio** page for non-agent APEX users who only download ZIPs — reusing the same `theme.recipe.json` v2 schema with OCI GenAI / Gemini API.

## Upgrade test 26.1.0 → 26.2.0 (2026-12-16) — done

- A throwaway copy with all nine themes installed was upgraded in place, then Refresh Theme. 123 pages of app 102 in
  every theme at 1440 and 375 px (headless Chrome, the `page_audit.py` checks): contrast counts per page unchanged, no
  overflow, no failed request; app 9010 kept its themes. Not covered: map drawing (no WebGL2), page 1202 (access denied).
- Only regression: report toolbar corners (pitfalls §1.16), fixed and imported into app 102 on local Docker (backup:
  `theme-factory-backups/app102-before-irr-corners-20261216/`). The fix was not re-run on 26.1.

## Checked live on app 102 (2026-12-14)

- Normal audit, pages 500/406/1912 in citrus-pop and velvet-signal: no page reports a redirect (APEX keeps the
  numeric URL), so nothing is measured twice.
- `--attach`, same pages: 0 console errors after the `<base href>` fix, dialog 1912 opened from 1910 by a click
  on its button, the 375 px frame width applied, and the tab was left on its URL with no frame or dialog.
- The audit now opens a collapsed side nav for the scan (pitfalls §4.18). Page 500 on the app's current CSS:
  selected label 2.30 / 2.92 / 3.25:1 in Citrus Pop / Cobalt Press / Estate Slate; with this branch's CSS, 0.
- Imported into app 102 on local Docker (backup: `theme-factory-backups/app102-before-pr11-import-20261214/`,
  APEXLang and `f102.sql`). Audit with no injected CSS, pages 500/406/1912 in Citrus Pop, Cobalt Press, Estate
  Slate, Velvet Signal and Linen: 0 contrast failures, 0 console errors, 0 failed requests, no 375 px overflow.
