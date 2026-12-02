# Theme Restyle Rollout

## Goal

Restyle the eight remaining themes in place and give the maintainer matched before-and-after screenshots for each theme.

## Approach

Use the Linen proof of concept as the review process. Each theme keeps its own identity and has a reviewable CSS diff. Work from the [project spec](../../AGENT_SPEC.md), the [design system](../../DESIGN_SYSTEM.md), and the [design-to-APEX workflow](../../../.agents/skills/design-to-apex/SKILL.md).

Use Hallmark to select the visual principle for each theme, Impeccable's critique to rank what needs improvement on the actual APEX pages, and Taste Skill to review alignment, density, and responsive behavior.

## Rollout order

| Batch | Theme | Restyle focus |
| --- | --- | --- |
| 1 | Cobalt Press | Use cobalt rules to establish hierarchy across warm paper surfaces. Reserve vermilion for a deliberate emphasis and keep report headings easy to scan. |
| 2 | Citrus Pop | Use aqua to distinguish surfaces and tangerine for primary emphasis. Keep the playful geometry on cards and actions while giving reports a calmer reading surface. |
| 2 | Estate Slate | Improve separation between title, toolbar, and data using slate and white. Keep champagne amber concentrated on priority actions. |
| 2 | Estate Slate Dark | Carry the same hierarchy and geometry into the dark package. Check the amber and emerald roles against their actual surfaces and states. |
| 3 | Solarized Dark | Improve scanability in dense reports with distinct terminal-inspired surface levels and clearer cyan emphasis for the active control. |
| 3 | Carbon Volt | Use the square graphite structure to clarify grid boundaries, with acid lime for primary actions and cyan for status and telemetry. |
| 4 | Velvet Signal | Clarify rounded aubergine surfaces, including modal and card boundaries. Use fuchsia where the eye should go first. |
| 4 | Coin Cavern | Preserve the arcade identity through chrome, state colors, and key actions. Refine the quieter surfaces behind form fields and data tables so operational text stays legible. |

Review Cobalt Press on its own first. It exercises a distinctive visual identity and a familiar light-theme contrast surface before the larger batches. Review the two Estate Slate packages together for consistency and give each its own acceptance check.

## Before-and-after proof

Capture all six views before editing a theme and again after deployment. Use actual Firefox captures from the project daemon at **1440 × 900** and **375 × 812** CSS pixels. Use a same-origin phone frame for the 375 px viewport and verify its measured width. For the desktop view, verify the actual viewport dimensions as well.

| View | Page | Capture target |
| --- | --- | --- |
| App shell | 500, Getting Started | Page title, header, and navigation. Match the navigation state between shots. |
| Theme Lab | 406 | Bilingual type, section headings, semantic surfaces, and primary action. |
| Interactive Report | 1402 | Demo report toolbar, header row, and first visible records. Match report settings and row order. |
| Interactive Grid | 1410 | Native grid toolbar, columns, and selected row. Match the selection between shots. |
| Forms | 1600 | A representative form with the same field values and the same keyboard-focused control. |
| Native modal | 1910 → 1913 | Open the fixed-size modal from its launcher. Capture the title, dialog surface, and footer actions. |

This yields **12 comparison pairs per theme**. Keep the individual PNGs alongside the paired review sheet. Use `<theme>/p<page>/<viewport>-before.png` and `<viewport>-after.png` so each pair is easy to find.

For the review, open with three high-signal pairs per theme and link the full set. Add a short caption per pair showing what changed and, where useful, the measured difference. Preserve browser zoom, scroll position, direction, data, menu state, and focus state across each pair. If content changes between the two captures, repeat the pair with matching content. These are review artifacts. Update curated package previews from approved after captures.

## Per-theme checklist

- [ ] Confirm the active package and capture the six baseline views at both widths. Note the rendered page-title size before choosing spacing or typography changes.
- [ ] Identify two or three observable improvements from the captures. Write down which surface or control carries each one.
- [ ] Edit the owning modules in `sample-themes/<theme>/css/apex/`. For palette value changes, edit `css/tokens.css` and `theme.recipe.json` together. Keep adapter-fenced edits in the template source. Check other consumers before changing a shared adapter.
- [ ] Run `scripts/theme.sh check <theme>`, regenerate using `scripts/sync-static.sh`, and verify synchronization with `scripts/sync-static.sh --check`. Run `tests/run-offline.sh` and confirm `OFFLINE status=PASS`.
- [ ] Preview on the local Docker app using Universal Theme 42 and Iris. Compare the checkout with the live export before deploying. For a CSS-only update, verify that the served static URL advanced and that Firefox renders the edited file.
- [ ] Capture the after views and verify alignment at 1440, 1024, 768, and 375 px. Check that any wide data stays within the report or grid's own scroller. Confirm the breadcrumb trail and title fit at phone width and that the desktop title stays at its baseline size unless the review explicitly calls for a change.
- [ ] Run the project contrast sweep on the standard pages with visible-node counts. Verify report Actions, grid selection, form focus and validation, and modal open and close. Check dark palettes in hover, focus, and selected states, as well as at rest.
- [ ] Hand over the paired screenshots, quantified changes, and observed exceptions. Use the feedback to close the theme before moving it into the release set.
