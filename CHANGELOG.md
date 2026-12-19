# Changelog

## 1.4.1 (2026-12-19)

### Installer

- Preflight checks `apex_workspace_preferences` for non-Iris saved user theme style preferences
  (`APEX_THEME_STYLE_A<app_id>T42`) and counts public non-Iris Universal Theme styles; warns during preflight/dry-run.
- On `--apply`, calls `APEX_THEME.DISABLE_USER_STYLE` and `APEX_THEME.CLEAR_ALL_USERS_STYLE` for theme 42 when non-Iris
  user preferences or public non-Iris styles are present, keeping users on Iris without unsubscribing Universal Theme.

### Runtime

- `theme-factory-runtime.js` logs a console warning on `theme42ready` if `document.body` is missing `.apex-theme-iris`
  so it is immediately obvious why Theme Factory CSS overrides are not applying.

## 1.4.0 (2026-12-16)

### Installer

- A custom Universal Theme style built on Iris (Theme Roller input `Iris.less`) is accepted as the current style; the
  installer keeps it and installs on top of it. A custom style built on another style is still refused (exit 3).
- New `--default-theme <name|iris>` for `install.sh`, `theme_factory install` and `install-all-themes`: choose the
  default theme instead of the last one listed. `iris` keeps the app's own style as the default.

### Themes and checks

- `theme.sh check` measures each theme's own colour pairs (`THEME_PAIR_CONTRAST`, AA 4.5:1): the app-facing `--tf-*`
  pairs and the selected/current side-menu label over its fill on the side bar. Pairs that alias Iris are left to the live
  audit, with a `THEME_PAIRS_UNRESOLVED` note when only some of a theme's pairs resolve.
- The dark themes and Linen declare `--app-text-chrome`, `-muted` and `-selected` as their side bar paints them, so
  `--tf-sidebar-*` matches what is on screen.
- Citrus Pop, Cobalt Press and Estate Slate: the selected side-menu label was the primary colour on the dark side bar
  (2.3–3.3:1); a new `--app-text-chrome-selected` token carries a light tint (6.3–8.0:1).
- Interactive reports on APEX 26.2: the toolbar's square corners covered the report's rounded border; they now follow
  it (Citrus Pop, Velvet Signal, Linen, Solarized Dark, Estate Slate, Estate Slate Dark).
- Offline gate: a dialog button in a Buttons Container footer slot (create, next, previous, close …) must sit in a
  footer region (`lib/theme_factory/dialog_slots.py`).
- Theme versions: `carbon-volt` 1.3.6, `citrus-pop` 1.4.1, `cobalt-press` 1.3.6, `coin-cavern` 1.2.2, `estate-slate`
  1.3.5, `estate-slate-dark` 1.3.6, `linen` 1.4.1, `solarized-dark` 1.5.2, `velvet-signal` 1.3.6.

### For consumer apps

- A versioned app-facing CSS API, `--tf-*` (`--tf-api-version: 1`): surfaces, text, side bar, and status fills with
  their text colours. Guide: `docs/CONSUMER_CSS.md`.
- `tools/consumer_css_lint.py` checks an app's own CSS against that guide (brand scope, literal colours, white on a
  themed fill, internal tokens, card outlines).

### Audit tooling

- `tools/page_audit.py --attach` audits an app on another server in the signed-in tab: pages are fetched into a
  srcdoc frame (no typed URLs, gets past `X-Frame-Options: DENY`), dialogs open by a click on their link.
- Contrast samples what is painted under the text (`elementsFromPoint`), so sibling fills count; a page reached
  through a redirect is measured again after 2.5 s.
- The audit opens a collapsed side nav in the page (never through its toggle) before scoring, so side-menu labels
  are measured.

## 1.3.0 (2026-12-05)

### Installer and runtime

- Optional server-side theme preference: `--server-preference` keeps each signed-in user's choice in APEX, so it follows
  them to another browser, and `--no-server-preference` turns it off again. It is off by default. The installer adds one
  hidden Page 0 item with Per User storage: no processes, application items or PL/SQL. Visitors who aren't signed in stay
  browser-only. See "Server-side theme preference" in `docs/GET_STARTED.md`.
- Apps load one stylesheet, `css/app.bundle.css`, instead of many separate files. Paths to fonts and images inside it are rewritten.
- The switcher's labels can be translated through APEX Text Messages (`THEME_FACTORY.*`, saved with the exact page
  language, such as `en-us`). The English text is the fallback. App 102 ships the six messages.
- The old `app.theme` migration is removed.

### Themes

- The dark themes share a new opt-in `dark-chrome` adapter for header and navigation styling. Versions: `carbon-volt`
  1.3.5, `coin-cavern` 1.2.1, `estate-slate-dark` 1.3.5, `solarized-dark` 1.5.1, `velvet-signal` 1.3.5.
- Text from shared adapters no longer counts when themes are compared for CSS similarity.

### Checks and tooling

- The page audit opens each dialog page from the normal page that links to it, pressing **Next** for wizard steps, and runs every check inside the dialog. It finds its own tab again after each page.
- The release smoke's keyboard check counts only theme choices, not the Background pattern option.
- shellcheck runs in CI and in the offline gate, and a Node test covers the Page 0 bootstrap.
- `docs/FIREFOX_DEVTOOLS_MCP.md`: start Firefox any way you like, as long as Marionette listens on port 2828.

## 1.2.1 (2026-12-05)

### Themes

- Removed the thin vertical margin lines that Cobalt Press drew on the Iris page canvas. It was the only theme that drew them. Cobalt Press is 1.3.5.

## 1.2.0 (2026-12-05)

### Installer and gallery

- Install and uninstall now preserve consumer stylesheets whose paths contain Theme Factory directory names. Reinstalling changed theme assets requires a version bump, and the installer checks for existing manually installed files before copying.
- When a browser blocks preference storage, choosing a theme applies it to the open page and explains that the choice could not be saved.

- Refined all nine canvas patterns, replaced Linen’s square grid with flax fibers, and softened the patterns at widths of 640px and below.
- Added an installer default (`--background-patterns on` or `off`) and per-browser control through the Theme menu or `ApexThemePatterns.setEnabled()` with a boolean or `null`.
- Added a report row, input and button to every theme gallery card for side-by-side comparison, including stock Iris.
- Added original artwork for all nine themes, redesigned the Getting Started layout, and refreshed the gallery covers.
- Restored reference app ID `102` and made the import command use the ID displayed in the prompt.
- Portable demo builds leave the app ID unset. Use `--app-id 94659` for the hosted demo.

### Themes & Typography

- Solarized Dark uses Alexandria for body and menu text, with Space Grotesk headings. Alexandria ships unmodified under the SIL Open Font License 1.1.
- Coin Cavern uses Readex Pro, Linen uses Almarai, and Citrus Pop uses Baloo Bhaijaan 2 instead of Tajawal. Coin Cavern's body fallback is now a sans stack.
- Theme versions: `solarized-dark` 1.5.0, `coin-cavern` 1.2.0, `linen` 1.4.0 and `citrus-pop` 1.4.0 (font changes); `carbon-volt`, `cobalt-press`, `estate-slate`, `estate-slate-dark` and `velvet-signal` 1.3.4 (navigation hover only).

### Navigation

- Nested navigation branches, such as Design > Mobile Patterns, no longer flash their row or label when the pointer crosses their children. The shared hover rule replaces the top-level-only copies in the light and dark adapters, and it applies to every theme.

### Repository & docs

- Removed the unused impeccable font index (1.1 MB). Re-encoded the PWA screenshot losslessly (1.13 MB to 0.89 MB, pixels identical).
- `docs/FIREFOX_DEVTOOLS_MCP.md` documents the Marionette requirement, the Firefox 161 startup blocker on Ubuntu 26.04, and the Chrome alternative. The Firefox daemon docstring no longer says the debug port is required.
- `docs/DESIGN_SYSTEM.md` and the theme READMEs name the fonts now in use.

## 1.1.1 (2026-11-16)

### Themes & Navigation

- Fixed side navigation collapse clipping defect in `citrus-pop` and `velvet-signal`: removed `padding: var(--app-space-unit)` from `.t-Body-nav` which prevented the element from collapsing to 0 width and caused an opaque strip to cover page content. Moved tree row breathing-room padding to `.apex-theme-iris.js-navExpanded .t-Body-nav .t-TreeNav`.
- Fixed `carbon-volt` side navigation collapse: replaced physical `border-inline-end: 2px` on `.t-Body-nav` with native Universal Theme inset box-shadow tokens (`--ut-body-nav-border-width: 2px; --ut-body-nav-border-color: var(--app-color-info); border-inline-end: none;`) to eliminate 2px border bleeding into main content when collapsed.
- Audited all 9 themes in live Firefox DevTools: confirmed 0px collapsed nav width, 0 overlap, and clean text visibility across standard and component pages.
- Updated demo reference application ID in `deployments/default.json` and demo builder to `94659` for direct deployment to oracleapex.com workspaces.
- Exported complete `f94659.sql` and `theme-factory-demo.zip` packages.

## 1.1.0 (2026-11-16)

### Themes

- Added new dark 8-bit subterranean arcade theme **Coin Cavern** (`coin-cavern` v1.0.0), inspired by classic retro gaming underground levels.
- Distinctive 8-bit visual language: strict 0px border radii, hard offset drop shadows (`--app-shadow-*`), subterranean brick borders (`#2A3B4F`), deep abyss canvas (`#080C12`), and stone brick card surfaces (`#131B26`).
- High-contrast arcade palette: iconic Warp Pipe Green (`#00D659`) for hot buttons and primary actions, Coin Gold (`#FFC400`) for markers, highlights, and focus rings, Fireball Red (`#FF6E67`) for danger states, Ice Cyan (`#38D8FF`) for info telemetry, and crisp HUD White (`#F5F9FC`) typography.
- Fully wired into the standard dark family adapter templates (`theme-templates/adapters/dark/*.css.tmpl`) with zero specificity violations and full reduced-motion support.
- Registered in Universal Theme reference app (App 102) with live theme switching support.

## 1.0.3 (2026-11-10)

### Themes

- Fixed side navigation tree menu flickering on unselected parent items when hovering underlying items across all themes (`:has(ul:hover)` neutralization and direct child combinators).
- Fixed Velvet Signal collapsible region top accent line and rounded corner geometry: replaced asymmetric `border-block-start` with an inset pseudo-accent bar and `overflow: hidden;` to eliminate miter distortion and corner clipping artifacts.
- Exempted header and navigation buttons (`#t_Button_navControl`, `.t-Button--header`, `.t-Button--navBar`) from hover lift transforms to prevent edge-hover jitter.
- Fixed popup menu corners across all themes by assigning `--a-menu-border-radius` and `overflow: hidden` to `.a-Menu` and `.a-Menu-content`.
- Preserved square inner joints on button groups (`.t-ButtonGroup`, `.apex-button-group`) when individual buttons use pill radius.
- Resolved top navigation active item text contrast failures in `citrus-pop`, `cobalt-press`, and `estate-slate` on dark header bars, and fixed RDS tab container background and breadcrumb contrast in dark themes.
- Re-released all 8 themes with patch version bumps (Carbon Volt 1.2.2, Citrus Pop 1.2.1, Cobalt Press 1.2.1, Estate Slate Dark 1.2.2, Estate Slate 1.2.1, Linen 1.2.1, Solarized Dark 1.3.2, Velvet Signal 1.2.2).

## 1.0.2 (2026-11-09)

### Reliability

- Install, uninstall and sync read `file "…" ( … )` entries in `static-files.apx` with one balanced parser. Before,
  three separate scanners each stopped at the first `)` they met, so an entry with a parenthesis in it could be
  removed half-way.
- An export without a closing parenthesis, a damaged translation row from SQLcl, and a translation row missing a key
  are now refused with a clear message instead of a raw `KeyError` or a corrupted file.
- The translation-script repair no longer refuses a script that has an `if` nested inside another.
- `release` reports a failed restore of the baseline next to the failure that caused it, instead of replacing it.
- `THEME_FACTORY_DEBUG=1` shows the full traceback of an unexpected error. A checksum file with an upper-case digest is
  refused as invalid, not reported as a mismatch.
- `scripts/fetch-vendor.sh` checks the SHA-256 of Alpine.js; `apply-theme.sh` validates the navigation menu style;
  `apex-export.sh` fails when it exports nothing; `reset-consumer.sh` accepts an app id with a leading zero.
- `tests/run-offline.sh` lists the tests it skipped.

### Themes

- The `cards-buoyant` template moved cards with a fixed offset that reduced motion could not switch off; it now uses
  `--app-hover-transform`. A new policy check, `motion-token-misuse`, fails any theme `transform` that doesn't.
- `estate-slate-dark` now sets the warning, info and primary-alt text tokens, so outline badges and faceted-search
  buttons are readable on dark cards. The success text token of the other dark themes moved into the shared dark
  adapter.
- Removed the stale `theme-templates/neutral/css/tokens.css.tmpl`; `recipe.py` is the only tokens generator.
- The four dark themes are re-released as Estate Slate Dark, Carbon Volt and Velvet Signal 1.2.1, and Solarized Dark
  1.3.1, so an installed copy can be told from the new one.
- The foundation token comment and `docs/DESIGN_SYSTEM.md` now describe what the policy enforces: the foundation is the
  shared vocabulary, and a theme declares any extra `--app-*` token it uses.

### Install and uninstall

- A run that refuses before it imports no longer leaves a backup folder behind. Before, a refused install, such as
  `--with-switcher` on an app whose navigation bar isn't a static list, left a folder that looked restorable but had no
  translations.

## 1.0.1 (2026-11-04)

### Translated apps

- **Application-Based translations now survive an install, uninstall or restore on APEX 26.2.** Version 1.0.0 refused
  these apps. The installer now carries the translations through the import, repairs a bug in the translation file that
  SQLcl generates, seeds and publishes every language again, and compares every translated string with a copy it saved
  first. That copy also puts back text that APEX's own export leaves out, such as Faceted Search and Smart Filter labels
  and item help. Backups include the translations.
- **Text Message-Based translations** are confirmed to survive on 26.1 and 26.2, with no special handling.
- **Application-Based translations on APEX 26.1** can't be handled by the installer, because APEXLang doesn't support
  them on that version. The installer now explains this and the options, instead of showing a raw ORA-20987 error.

## 1.0.0 (2026-11-04)

### Install and uninstall

- An app with translated text is now refused, because an import empties that text. `--discard-translations` accepts
  the loss, and a manual install keeps it.
- A failed import is now reported as a failure. SQLcl exits 0 when an import fails, and the installer used to miss that.
- Running `install.sh` or `uninstall.sh` again from the extracted package folder works. Before this, the first
  backup made the package fail its own check, so every later run stopped with exit code 2.
- Removing the last theme puts the app's navigation menu style back.
- Backup folders are private to your user (mode 700).
- SQLcl calls stop after 30 minutes instead of 5, and `THEME_FACTORY_SQLCL_TIMEOUT` can change that.
- A refused app now gets the steps to refresh Universal Theme and set Iris.
- Each package includes this project's MIT licence.
- The guides now say what an install does to sessions, saved reports, role assignments and translated text.

- Windows PowerShell: every package has `install.ps1`, `uninstall.ps1` and `restore.ps1`, and the repository has
  `scripts/theme.ps1`, `install-all-themes.ps1` and `build-demo.ps1`. CI runs them on Windows and macOS.
- `restore.sh` replaces the long `python3 -m` restore command.
- Get started now explains how to set up SQLcl and is shorter, and the README opens with the themes.

### Themes (Solarized Dark is now 1.3.0, and the others are 1.2.0)

- Citrus Pop, Cobalt Press, Estate Slate: the current item in a top menu bar now meets AA contrast (it was 2.3:1 to 3.25:1).
- Estate Slate: links on the pale info band now meet AA contrast (it was 4.3:1).
- Carbon Volt, Estate Slate Dark, Solarized Dark, Velvet Signal: printing keeps the dark background, so text stays readable.
- Estate Slate, Estate Slate Dark, Solarized Dark: the IBM Plex font files are renamed internally, as the Open Font
  License requires for modified files.

### Theme authors

- `theme.sh cover` no longer refuses a new theme because its cover is missing.
- Adding a theme no longer fails two tests that counted the themes.
- Pushing a `v*` tag builds every package and creates a draft GitHub release.

### Public demo

- `scripts/build-demo.sh` builds one ZIP you can import on public APEX hosting: the reference app with all eight themes,
  under its own name, with a new session-state protection salt. [Put the demo online](docs/PUBLIC_DEMO.md) is the guide.

### Repository

- Oracle's Universal Theme runtime files and the third-party agent skills are removed from the repository and its
  history. The reference app stays, under the licence Oracle publishes it with (UPL 1.0).
