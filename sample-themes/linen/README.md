# Linen — a quiet-product look for Universal Theme / Iris

*Light linen canvas, hairline seams, one teal thread.*

| | |
|---|---|
| Base | APEX 26.1.x or 26.2.x · Universal Theme 42 · theme style **Iris** (unchanged) |
| Direction | "Quiet product": white chrome, hairline borders, flat 8px surfaces, tighter density, Iris teal `#00688c` reserved for actions and selection |
| Palette / font | Iris palette tokens with Almarai bundled WOFF2 (weights 400/700/800, SIL OFL-1.1) |
| Scope | app-wide, one CSS layer; no page-level edits |

## Preview

| Getting Started (1440) | Interactive Report | Modal dialog | Mobile nav (375) |
|---|---|---|---|
| ![](preview/p500-getting-started-1440.jpg) | ![](preview/p1402-interactive-report-1920.jpg) | ![](preview/p1910-modal-dialog-1920.jpg) | ![](preview/p500-mobile-nav-375.jpg) |

## What's inside

```text
theme.json               manifest: name, class, declarative template options (nav Style B)
css/theme.css            entry, loaded by static-files/css/app.css (@themes block, generated)
css/tokens.css           token deltas over the shared foundation, scoped to html.app-theme-linen
css/apex/
  shell.css              header (white, no accent strip) · side nav (white, Style B pill, teal-on-shade current) · title bar · hero
  regions.css            8px regions and cards · quiet header bands · ruled section headings · compact breadcrumb title
  buttons.css            36px / 13px-500 / 6px · default white+hairline · hot + button-group teal · :focus-visible ring
  forms.css              6px inputs · visible focus ring · 13px semibold stacked and inline labels
  reports.css            teal-tinted IR and IG toolbars · compact rows · horizontal hairlines · tabular numerals
  dialogs.css            12px radius · single soft shadow · hairline title bar · menus
  misc.css               alert/badge/component shadows off · badge radius
preview/                 captures
```
Shared foundation (reset, typography, utilities, the full `--app-*` vocabulary with Iris defaults) lives in
`static-files/css/foundation/` and is not part of the package.

## Technique

Every rule is scoped to `html.app-theme-linen`, so all theme packages can be loaded together and the
class chosen per visitor (page 0 "Theme" regions apply it before paint; see `sample-themes/README.md`).

Core/Iris declare each component's *base* atoms (`--a-button-*`, `--a-field-*`, `--a-gv-*`, `--jui-dialog-*`,
most `--ut-*`) on `:root` and every modifier/state on the element. Linen overrides the base atoms on
`body.apex-theme-iris` (the theme-style scope — never `:root`), so `--small`, `--hot`, `--header`, floating
labels, palette buttons etc. keep precedence. Atoms set on an element (`.a-IRR{--a-gv-border-radius}`) are
overridden on that element; the three `!important`s mirror Iris' own and are commented.
Detaching `css/app.css` restores Iris exactly.

## Declarative requirements (already in `applications/ut/application.apx`)

```apexlang
css {
    fileUrls: #APP_FILES#css/app.css
}
navigationMenu { templateOptions: [ … t-TreeNav--styleB ] }   # Side Navigation Menu → Style: Style B
```

## Use this theme

To install this theme in your own app, follow [Get started](../../docs/GET_STARTED.md). The commands below are for the
reference app in this repository.

```bash
scripts/apply-theme.sh linen      # make it the app default (page-0 DEFAULT + template options from theme.json)
scripts/sync-static.sh            # assemble static-files + sample-themes/*/css into the APEXLang export
scripts/apex-import.sh            # validate + import
```
Live, per browser: open any page with `#theme=linen` (or `App.theme.use('linen')` in the console);
`#theme=none` shows bare Iris, `#theme=default` returns to the app default.

## Identity

Linen is the quiet application default: minimal text-led navigation, editorial title tracking, hairline
separators, flat paper regions, and underline-selected actions. It is a standalone Iris package, not a parent
theme or scaffold source for the other packages.

## Verified

- **APEX:** 26.2.0 / 26.1.4 (Universal Theme 42, Iris)
- **Viewports:** desktop + 375px
- **Date:** 2026-12-19
- **Live Firefox audit:** PASS (overrides moved into `.app-theme-linen .apex-theme-iris`, chrome text hierarchy separated, nested TreeView hover fixed, dead declaration removed, logical properties and safe `.a-IRR-toolbar` radius updated)

<!-- theme-factory-font-provenance:start -->
## Typography and provenance

- Family: **Almarai**
- Metadata: `https://github.com/google/fonts/blob/3d8d20e89d99f25cadd5aa26953f7b070235ac8f/ofl/almarai/METADATA.pb`
- Source revision: `3d8d20e89d99f25cadd5aa26953f7b070235ac8f`
- Upstream repository: `https://github.com/JuergenWillrodt/Almarai` at `7307ede5d42bcb5b9f905736a7c6eb04347afa3b`
- Variable source: `Almarai-Regular.ttf, Almarai-Bold.ttf, Almarai-ExtraBold.ttf`
- License: SIL Open Font License 1.1 in `licenses/OFL.txt`
- Conversion tools: fonttools 4.60.1; brotli 1.1.0
- `fonts/almarai-400.woff2` — weight 400, SHA-256 `80ef2eae01ec253a247d8150c62d3769c229c9549e97423e401b150370526b1b`
- `fonts/almarai-700.woff2` — weight 700, SHA-256 `969e68da56828b1dcaf93115a91b468103aa2d349543c96d87224647b6f1c6d5`
- `fonts/almarai-800.woff2` — weight 800, SHA-256 `1fd42fc0ba002180e3a2f9d260c9e30b9c12427abfcc0b4422b819634992c88d`
<!-- theme-factory-font-provenance:end -->
