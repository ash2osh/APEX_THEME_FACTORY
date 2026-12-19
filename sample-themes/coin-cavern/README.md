# Coin Cavern — an 8-bit arcade subterranean theme for Universal Theme / Iris

*Subterranean 8-bit stone blocks, iconic warp pipes, and shining coin gold directives.*

| | |
|---|---|
| Base | APEX 26.1.x or 26.2.x · Universal Theme 42 · theme style **Iris** (unchanged) |
| Direction | Dark retro arcade underground inspired by World 1-2: `#080C12` deep cavern canvas, `#131B26` subterranean stone brick blocks, warp pipe green `#00D659` for primary actions, spinning coin gold `#FFC400` for markers and focus |
| Palette | Subterranean slate, warp green, coin gold, fireball red |
| Scope | app-wide, one CSS layer scoped under `html.app-theme-coin-cavern` |

## Preview

![](preview/cover.jpg)

## What's inside

```text
theme.json               manifest: name, title, tagline, direction, class, declarative template options
theme.recipe.json        strict schemaVersion 2 recipe with palette, geometry, and component profiles
css/theme.css            entry, loaded by static-files/css/app.css (@themes block, generated)
css/tokens.css           --coin-* palette, --app-* deltas, --ut-* and --a-* remaps on body.apex-theme-iris
css/apex/
  shell.css              cavern header (#0D141E) · retro navigation rail · title bar · footer
  regions.css            stone block cards · 0px radius · hard 4px offset pixel shadow · metric cards
  buttons.css            warp pipe green hot buttons · stone brick default buttons · 0px radius
  forms.css              recessed stone inputs · coin-gold focus ring · 2px pixel borders
  reports.css            ruled data rows · subterranean slate headers · 8-bit styled pagination
  dialogs.css            arcade dialogue frames · 6px hard offset drop shadow
  misc.css               badges (coin gold, pipe green, fireball red) · status pills · alerts
  responsive.css         compact controls at <=768px (generated from recipe)
preview/
  cover.jpg              960 px gallery image
```

## Palette & Contrast (WCAG 2.1 AA)

All core colors audited and verified for high legibility on dark surfaces:

| Role | Colour | On Card `#131B26` | On Canvas `#080C12` | WCAG AA Ratio |
|---|---|---|---|---|
| titles, emphasized text (`--app-text-emphasized`) | Arcade HUD White `#F5F9FC` | 16.36:1 | 18.51:1 | Pass (>= 4.5:1) |
| body text (`--app-text-primary`) | Ice Stone White `#E6EEF8` | 14.80:1 | 16.74:1 | Pass (>= 4.5:1) |
| labels, muted text (`--app-text-secondary`) | Subterranean Slate `#98B8D4` | 8.36:1 | 9.46:1 | Pass (>= 4.5:1) |
| primary action fill (`--app-color-primary`) | Warp Pipe Green `#00D659` | 10.04:1 (with dark ink) | - | Pass (>= 4.5:1) |
| alt accent, focus (`--app-color-warning`) | Coin Gold `#FFC400` | 12.27:1 (with dark ink) | 10.84:1 (border) | Pass (>= 3.0:1) |
| danger / validation (`--app-color-danger`) | Fireball Red `#FF6E67` | 6.33:1 | 7.16:1 | Pass (>= 4.5:1) |
| dark ink on accent fills (`--app-text-on-accent`) | Cavern Ink `#080C12` | 10.04:1 / 12.27:1 | - | Pass (>= 4.5:1) |

## Use this theme

```bash
scripts/apply-theme.sh coin-cavern # make it the app default
scripts/sync-static.sh             # assemble static-files into APEX export
```

Switch live in the browser via the navigation bar **Theme** menu, page 405 *Themes*, URL hash `#theme=coin-cavern`, or in DevTools:

```javascript
ApexThemeFactory.use('coin-cavern')
```

## Verified

- **APEX:** 26.2.0 / 26.1.4 (Universal Theme 42, Iris)
- **Viewports:** desktop + 375px
- **Date:** 2026-12-19
- **Live Firefox audit:** PASS (danger badge & chat icon ink updated to `#080C12` at 7.16:1, chrome text hierarchy separated, RTL hover mirror, logical properties and `.a-IRR-toolbar` corner radius consolidated)

<!-- theme-factory-font-provenance:start -->
## Typography and provenance

- Family: **Readex Pro**
- Metadata: `https://github.com/google/fonts/blob/edd5662b010dc0319ce8e9b02970fed8d85cd129/ofl/readexpro/METADATA.pb`
- Source revision: `edd5662b010dc0319ce8e9b02970fed8d85cd129`
- Upstream repository: `https://github.com/googlefonts/readexpro` at `563dfbb36ae45e52ec50829b016ce724ac2fca70`
- Variable source: `ReadexPro[HEXP,wght].ttf`
- License: SIL Open Font License 1.1 in `licenses/OFL.txt`
- Conversion tools: fonttools 4.60.1; brotli 1.1.0
- `fonts/readex-pro-400.woff2` — weight 400, SHA-256 `b6a271e4b0cd1c404bccbea4a13985d91ac373b421f4a82e7e2c6d43095c0f10`
- `fonts/readex-pro-500.woff2` — weight 500, SHA-256 `2ff8a7f847f479485fd1252459da2a1b4a96d5e64180f871cfdb1205a3464b4a`
- `fonts/readex-pro-600.woff2` — weight 600, SHA-256 `01ef1ea1d3c95e5a4d91e6d664e6354138b48e77eec0dc390de9b31b4dbad825`
- `fonts/readex-pro-700.woff2` — weight 700, SHA-256 `d2c51b0337e794967113daea6b0f894997466f24132f700dd8d8eb8345a2827e`
<!-- theme-factory-font-provenance:end -->
