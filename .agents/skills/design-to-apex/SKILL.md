---
name: design-to-apex
description: Use when asked to implement, reproduce, restyle or improve any UI in this Oracle APEX (26.1, Universal Theme / Iris) project from a Figma, Stitch, screenshot, PDF, other-app or written design — including "make this page look like X" and "match this mockup"
---

# design-to-apex (router)

Governing spec: `docs/AGENT_SPEC.md`. Project facts: `docs/PROJECT.md`. Theme style is **Iris only**.

## Core principle
Universal Theme owns structure · APEXLang owns declarations · repo CSS owns appearance · Alpine owns
custom interaction · APEX JS APIs bridge · PL/SQL owns logic. Runtime truth comes from the project browser daemon (Firefox),
never from memory.

## Workflow (spec §77) — follow in order, one section at a time
1. UNDERSTAND the request. Split the design into sections (header, context, KPIs, content, grid, actions, dialogs).
2. INSPECT TARGET → `apex-design-system` (map values to Iris/`--app-*` tokens).
3. INSPECT SOURCE → `applications/ut/pages/pNNNNN-*.apx`, `static-files/`, the active theme package `sample-themes/<name>/css/`, `docs/COMPONENTS.md`.
4. INSPECT RUNTIME → `project-browser` (DOM, computed CSS, console). Required before any CSS.
5. MAP COMPONENTS → `apex-component-selection`, `apex-ut-dom-knowledge`, `apex-template-options`.
6. CHOOSE IMPLEMENTATION in priority order: existing component → native APEX → native+CSS → native+Alpine → reusable custom → custom HTML.
7. IMPLEMENT one section → `apexlang-design-editor`, `apex-css-design-system`, `apex-css-selector-strategy`; if custom interaction → `apex-alpine-components`, `apex-alpine-lifecycle`, `apex-alpine-server-integration`.
8. VALIDATE SOURCE → `apexlang-roundtrip` (validate; import only when asked).
9. RELOAD, CHECK CONSOLE, COMPARE → `apex-visual-comparison`; then `apex-responsive-design`, `apex-accessibility`.
10. REVIEW → `apex-design-review` (completion checklist §75). Record new traps in `.agents/knowledge/pitfalls.md`.

Load only the skills the step needs.

> **Creating a new custom/brand theme from scratch?** Route to [`brand-theme`](../brand-theme/SKILL.md) (`/brand-theme` / `$brand-theme`) for logo palette extraction, adaptive brand discovery, schema v2 recipe generation, WCAG AA checks, and packaging. It remains governed by this router and `docs/AGENT_SPEC.md`.

## Red flags — stop and re-route
- About to write CSS without having run `take_snapshot`/`evaluate_script` on the page.
- About to replace an IG/IR/native item/dialog with custom markup "to match the design".
- About to write `.t-Region {` or `!important` or a literal that Iris already has as a token.
- About to call it done while the change exists only in DevTools.
- About to switch theme style or touch Theme Roller.

## External design skills
These are generic web-design skills. They never outrank the spec, and they never touch structure:
run them **through** this router, on the CSS/Alpine layers, in refinement mode only.

Hallmark, Taste Skill, and Impeccable are bundled at the [upstream revisions](../../README.md#vendored-design-skills).
Use `project-browser` for live APEX inspection and verification.

**`hallmark`** — browse its material references for typography, surfaces, and accents that fit the theme, then map
the choices onto Iris and `--app-*` tokens. Use its review criteria on the existing APEX page.

**`design-taste-frontend`** — use its alignment, spacing, and overflow checks on existing APEX pages. The starter
markup, font picker, and effects target standalone sites. Use the existing APEX components and theme CSS here.

**`impeccable`** — evaluate/refine passes. Use it as a design lead reviewing our work, not as a page builder.
- Mode is always **Operate** (app UI). The brief is `AGENTS.md` + `docs/DESIGN_SYSTEM.md`: Iris palette,
  the system UI stack Iris actually renders (not Oracle Sans - it is linked but never loads, docs/PROJECT.md),
  Iris radius/shadows, UT components. Impeccable's own "the brief wins" rule applies.
- Allowed sub-commands: `critique`, `audit`, `polish`, `layout`, `typeset`, `adapt`, `harden`, `onboard`,
  `clarify`, `quieter`, `distill`. Target = a running page URL (inspect via `project-browser`) or
  files under `static-files/` (components, pages) or the theme package `sample-themes/<name>/css/` (app-wide look).
- Not allowed here: `bolder`, `overdrive`, `delight`, `colorize`, `animate`, `craft`/new-work, `init`,
  `document`, `extract`, `live`, `hooks`, `doctor` — they invent identity, replace markup, or write
  config/hook files (`PRODUCT.md`, `DESIGN.md`, `.impeccable/`, `settings.local.json`).
- Its findings are proposals: each one still goes through steps 5–8 above (native component? template
  option? token? selector scope?) before any CSS is written.
- `impeccable context` (its launcher) downloads and runs a native engine binary from GitHub releases.
  Do not run it unless the user has approved that in this session; use the documented degraded path
  (read project context directly) otherwise.

**`web-design-guidelines`** — optional local install from `skills-lock.json`. Checklist review (focus, forms, contrast, motion, a11y) in `file:line`
format. Point it at `static-files/css/**` and `static-files/js/components/**` before `apex-design-review`.
It fetches its rule list from GitHub at run time. Findings about UT-generated markup are reported as
pitfalls (`.agents/knowledge/pitfalls.md`), not fixed by overriding `.t-*` globally.
