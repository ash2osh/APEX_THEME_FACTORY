---
name: brand-theme
description: Interactive brand-discovery chat that creates a custom, WCAG AA-verified Oracle APEX Universal Theme (Iris) package from business domain, tone, region/RTL, app name, and optional logo.
---

# brand-theme

Turn a short brand conversation (and optional logo) into a validated, portable Oracle APEX **Universal Theme 42 / Iris** package stored in `sample-themes/<name>/` and ready to zip for any APEX 26.1 or 26.2 app.

Governing spec: `docs/AGENT_SPEC.md`. Design router: `.agents/skills/design-to-apex/SKILL.md`. Theme authoring guide: `docs/BUILDING_A_THEME.md`.

## Hard Constraints

- **Universal Theme 42 / Iris only** (light base style). Never switch theme styles or use Theme Roller.
- **Recipe-driven generation only**: always go through `theme.recipe.json` (schema v2) → `scripts/theme.sh new <name> --recipe <file>` → `scripts/theme.sh check <name>`. Never hand-write raw unvalidated theme CSS from scratch.
- **Scoped CSS**: all rules scoped to `html.app-theme-<name>` / `.app-theme-<name>`.
- **RTL-safe layout**: use logical CSS properties (`margin-inline`, `padding-inline`, `border-inline-start`, `inset-inline-start`, `text-align: start`) so Arabic and bilingual apps mirror cleanly.
- **Motion discipline**: animate only through `--app-motion-duration` and `--app-hover-transform` so `prefers-reduced-motion` stays intact.
- **Local licensed fonts only**: bundle only OFL/licensed WOFF2 files inside `sample-themes/<name>/` via `scripts/theme.sh font add`; external font URLs (`fonts.googleapis.com`, CDNs, `@import url(...)`) are forbidden.
- **Never run `scripts/apex-import.sh`** unless the user explicitly asks to import into the reference app.

## 6-Stage Workflow

### Stage 1: Logo-First Fast Path

If the user provides a logo (`.svg`, `.png`, `.jpg`, `.jpeg`, `.webp`), an app name, or a brand hex color, start here instead of asking redundant questions:

1. Visually inspect the logo image if your runtime supports vision.
2. Run the palette extractor:
   ```bash
   python3 .agents/skills/brand-theme/scripts/extract_logo_palette.py <logo-file> [--mode light|dark] [--limit 6] [--json]
   ```
   - On `.svg` files it parses `#RGB`, `#RRGGBB`, and `rgb(...)` fills/strokes with zero extra dependencies.
   - On raster images it uses Pillow when installed; otherwise it exits cleanly (`0`) with `fallback: "inspect_visually"` so you inspect the image directly.
   - It filters near-white/near-black/neutral noise, computes WCAG 2.1 contrast ratios against light (`#FFFFFF`) and dark (`#151B26`) card surfaces plus `#FFFFFF` / `#111827` text, and recommends roles (`accent_fill`, `accent_text`, `surface_tint`).
3. Confirm the detected mode (light/dark), accent candidates, and app name, then skip directly to Stage 3 for anything already answered.

### Stage 2: Adaptive 4–6 Turn Brand Interview

Follow [`references/interview-guide.md`](references/interview-guide.md). Keep it conversational and short (4–6 turns total — never a rigid 20-question wizard). Skip any topic already settled by a logo or brand guide.

Cover:
1. **Domain & purpose** — what the app does and who uses it daily.
2. **Personality / tone & mode** — calm/formal vs. energetic/warm, light vs. dark.
3. **Audience, region & RTL** — Latin, Arabic, or bilingual (`dir="rtl"`), preferred script readability.
4. **Assets & preferences** — logo, brand colors to keep, font preference, density (dense ops vs. spacious client UI).

Consult [`references/domains.md`](references/domains.md) to map the domain and tone onto valid `theme.recipe.json` enums and proven OFL font pairings (including Arabic-first pairings). Route aesthetic choices through `design-to-apex` and `hallmark` to avoid generic purple/indigo SaaS defaults.

**Taste & Contrast Pushback Rule**: If the user asks for clashing or low-contrast combinations (for example, bright red buttons on a yellow canvas, neon text on white, or the same hue for both primary CTA and danger/error states), politely refuse that specific pairing. Explain the WCAG AA bar (**>= 4.5:1** for body/button text, **>= 3:1** for large text and control borders/focus rings) and propose 2 harmonized alternatives that preserve their brand hue.

### Stage 3: Brand Direction Brief & Recipe v2 Generation

Before creating files, present a concise **Brand Direction Brief** for confirmation:
- **Slug** (`<name>`, kebab-case), **Title**, **Tagline**, **Mode** (`light` | `dark`)
- **9 Palette Anchors** (`page`, `card`, `chrome`, `textPrimary`, `textSecondary`, `accent`, `accentAlt`, `onAccent`, `danger`) with key WCAG contrast ratios
- **Typography** (`bodyFamily`, `headingFamily`, `fallback`, `weights`)
- **Geometry, Focus & Component Profiles** (`navigation`, `cards`, `buttons`, `forms`, `reports`, `dialogs`, `rhythm`, `interaction`, `responsive`, and `sharedAdapters: ["dark-chrome"]` for dark themes)
- **Short rationale** tying the visual direction back to the user's domain and audience

Once confirmed:
1. Write a schema v2 `theme.recipe.json` (using only valid enum values from `lib/theme_factory/recipe.py`) inside a directory whose **parent folder name matches `<name>`** (for example `/tmp/<name>/theme.recipe.json` or `sample-themes/<name>/theme.recipe.json` — never `/tmp/<name>.recipe.json`, because `theme.sh new` checks `recipe_path.parent.name == identity.name`).
2. Scaffold the package:
   ```bash
   scripts/theme.sh new <name> --recipe <dir>/<name>/theme.recipe.json
   ```
3. Optionally fetch licensed OFL static WOFF2 font faces (pinned commit/revision) via:
   ```bash
   scripts/theme.sh font add <name> --family "<Family>" --metadata-url "<URL>" --source-revision "<SHA>" --weights 400,500,600,700
   ```
4. Add concise brand/logo consumer CSS guidance to `sample-themes/<name>/README.md` showing how the app's own CSS can follow the versioned `--tf-*` tokens (`--tf-api-version: 1`, `--tf-surface-page`, `--tf-surface-raised`, `--tf-primary`, `--tf-on-primary`, `--tf-sidebar-background`, `--tf-sidebar-text-selected`, etc.) — referencing `docs/CONSUMER_CSS.md`.
5. `scripts/theme.sh new` declares `"cover": "preview/cover.jpg"` in `theme.json` without creating the image. Before running `theme.sh check` / `theme.sh package` with zero errors, capture or provide a 960 px gallery cover at `sample-themes/<name>/preview/cover.jpg` (for example via `scripts/theme.sh cover <name> --output sample-themes/<name>/preview/cover.jpg --apply` when Chrome is available, or a clean 960×474 brand cover JPEG).

### Stage 4: Automated Gate

Run the static author check:
```bash
scripts/theme.sh check <name>
```
Must pass with **0 errors** (checks `RECIPE_DRIFT`, `THEME_PAIR_CONTRAST`, CSS policy, fonts, manifest, packaging, and uniqueness). Fix any error immediately by adjusting `theme.recipe.json` and `css/tokens.css` together (and ensure `sample-themes/<name>/preview/cover.jpg` exists so `COVER_MISSING` does not block packaging).

### Stage 5: Live Visual Preview & Natural Iteration Loop

- **When local APEX (`localhost:8181`) + Firefox daemon are running**:
  1. Run `scripts/sync-static.sh` first so the new theme's flattened CSS is copied into `applications/ut/shared-components/static-files/css/themes/<name>/` (which `--inject-css` serves).
  2. Preview on **Theme Lab (Page 406)** and **Interactive Report (Page 1402)** without importing into app 102 (`--widths` specifies phone widths; desktop is measured automatically):
     ```bash
     python3 tools/page_audit.py --label brand --base http://localhost:8181/ords/r/demo/ut \
       --pages 406,1402 --themes <name> --widths 375 --inject-css --out scratch/brand-audit.jsonl
     ```
  3. Capture desktop and `375px` mobile screenshots via `python3 tools/browser_client.py <tool> '<json>'` (always through the project daemon — never call browser MCP tools directly).
  4. If the app is Arabic or bilingual, also check RTL layout (`dir="rtl"`): sidebar/rail alignment, icon spacing, table headers, and form labels.
  4. Accept natural follow-up refinements ("make the cards softer", "darken the header", "tighter tables"), update `theme.recipe.json` and `css/tokens.css` together, re-run `scripts/theme.sh check <name>`, and re-preview.
- **When no local APEX / Firefox daemon is running**:
  - Gracefully degrade to offline-only mode: verify `scripts/theme.sh check <name>` passes and proceed directly to packaging in Stage 6. Note clearly that live visual and RTL checks should be run once connected to an APEX 26.1/26.2 environment.

### Stage 6: Packaging & Install Hand-off

Build a deterministic, single-theme distributable ZIP:
```bash
scripts/theme.sh package --theme <name> --output-dir dist/<name>
```

Hand the user copy-paste install commands (dry-run first, then `--apply`), referencing `docs/CLI_REFERENCE.md`:

```bash
# Linux / macOS (unzip dist/<name>/<name>-<version>.zip and cd into the extracted folder)
./install.sh --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID>            # dry-run preview
./install.sh --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID> --apply    # install
```

```powershell
# Windows PowerShell
powershell -ExecutionPolicy Bypass -File .\install.ps1 --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID>            # dry-run preview
powershell -ExecutionPolicy Bypass -File .\install.ps1 --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID> --apply    # install
```

Mention optional flags from `docs/CLI_REFERENCE.md` such as `--default-theme <name|iris>`, `--with-switcher` / `--without-switcher`, `--background-patterns <on|off>`, and `--server-preference`.

## Reference Files

- [`references/domains.md`](references/domains.md) — Curated Domain × Tone recipe matrix, Arabic/bilingual OFL font pairings, and anti-slop guardrails.
- [`references/interview-guide.md`](references/interview-guide.md) — Bilingual EN/AR interview prompts, adaptive skip rules, pushback scripts, and adjective-to-recipe mapping.
- [`scripts/extract_logo_palette.py`](scripts/extract_logo_palette.py) — SVG/raster palette extractor with WCAG 2.1 contrast scoring and role suggestions.
