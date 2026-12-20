# Domain × Tone Reference Matrix

Every enum value in this guide comes strictly from `lib/theme_factory/recipe.py` (schema version 2):

- `mode`: `light`, `dark`
- `borderStyle`: `technical`, `hairline`, `soft`, `strong`
- `shadowStyle`: `none`, `offset`, `layered`, `soft`
- `components.navigation`: `rail`, `pill`, `editorial`, `minimal`
- `components.cards`: `flat`, `layered`, `offset`, `buoyant`
- `components.buttons`: `square`, `rounded`, `underline`, `pill`
- `components.forms`: `dense`, `comfortable`, `outlined`, `soft`
- `components.reports`: `ruled`, `spacious`
- `components.dialogs`: `flat`, `layered`, `offset`
- `rhythm.density`: `compact`, `balanced`, `spacious`
- `rhythm.spacing`: `technical`, `editorial`, `soft`, `playful`
- `rhythm.typeScale`: `compact`, `balanced`, `editorial`, `display`
- `interaction.hover`: `none`, `lift`, `shift`, `glow`
- `interaction.selected`: `fill`, `rail`, `underline`, `outline`
- `interaction.motion`: `none`, `precise`, `smooth`, `buoyant`
- `responsive.strategy`: `compress`, `reflow`, `stack`
- `responsive.compactControlsAt`: `0`, `375`, `768`, `1024`
- `sharedAdapters`: `["dark-chrome"]` (for dark themes) or `[]`

## Curated Domain × Tone Matrix

| Domain | Default Mode | `borderStyle` / `shadowStyle` | `navigation` / `cards` / `buttons` | `forms` / `reports` / `dialogs` | `density` / `spacing` / `typeScale` | `hover` / `selected` / `motion` | `responsive.strategy` / `compactControlsAt` | `sharedAdapters` | Suggested Palette Direction |
|---|---|---|---|---|---|---|---|---|---|
| **1. Enterprise / FinTech / Banking** | `light` | `technical` / `layered` | `editorial` / `flat` / `rounded` | `outlined` / `ruled` / `layered` | `balanced` / `technical` / `balanced` | `shift` / `rail` / `precise` | `reflow` / `768` | `[]` | Cool slate or warm stone canvas, deep navy chrome, restrained forest/cobalt/amber primary, distinct crimson danger |
| **2. Hospitality / Restaurant / Food & Beverage** | `light` | `hairline` / `soft` | `editorial` / `layered` / `rounded` | `comfortable` / `spacious` / `layered` | `spacious` / `editorial` / `editorial` | `lift` / `underline` / `smooth` | `reflow` / `768` | `[]` | Warm cream/linen canvas, espresso or olive chrome, terracotta/saffron/deep-fig accent, calm secondary neutrals |
| **3. Retail / E-commerce / Consumer Brands** | `light` | `hairline` / `soft` | `pill` / `layered` / `pill` | `comfortable` / `spacious` / `layered` | `balanced` / `playful` / `display` | `lift` / `fill` / `buoyant` | `reflow` / `768` | `[]` | Crisp off-white canvas, charcoal chrome, confident brand primary (deep teal, berry, cobalt), warm neutral accent |
| **4. Healthcare / Clinical / Life Sciences** | `light` | `hairline` / `none` | `minimal` / `flat` / `rounded` | `comfortable` / `ruled` / `flat` | `balanced` / `technical` / `balanced` | `none` / `rail` / `precise` | `reflow` / `768` | `[]` | Clean cool-white canvas, calm teal-slate chrome, high-contrast medical teal/blue primary, clear amber/red alerts |
| **5. Analytics / BI / Operations Dashboards** | `dark` | `technical` / `none` | `rail` / `flat` / `square` | `dense` / `ruled` / `flat` | `compact` / `technical` / `compact` | `glow` / `rail` / `precise` | `compress` / `1024` | `["dark-chrome"]` | Deep graphite/blue-slate canvas, elevated slate cards, crisp cyan/emerald/amber primary, muted cool secondary text |
| **6. Government / Public Sector / Legal** | `light` | `strong` / `none` | `editorial` / `flat` / `square` | `outlined` / `ruled` / `flat` | `balanced` / `editorial` / `balanced` | `none` / `underline` / `none` | `stack` / `768` | `[]` | Neutral paper/alabaster canvas, authoritative navy/charcoal chrome, deep burgundy/emerald/royal-blue primary |
| **7. Creative Studio / Editorial / Media** | `dark` | `hairline` / `offset` | `editorial` / `offset` / `underline` | `outlined` / `spacious` / `offset` | `spacious` / `editorial` / `display` | `shift` / `underline` / `smooth` | `reflow` / `768` | `["dark-chrome"]` | Deep ink/aubergine canvas, sharp contrast typography, disciplined single vibrant accent + neutral ink scale |

## Tone Variations (Light ↔ Dark Overrides)

- Switching a `light` domain row to `dark`: set `mode: "dark"`, add `sharedAdapters: ["dark-chrome"]`, keep cards one clear step lighter than `page`, keep `textPrimary` ≥ 10:1 and `textSecondary` ≥ 4.5:1 on both `page` and `card`.
- High-trust print/compliance variant: switch `shadowStyle: "none"`, `interaction.motion: "none"`, and `components.buttons: "square"`.
- Mobile field-worker variant: set `rhythm.density: "spacious"`, `responsive.strategy: "stack"`, and `responsive.compactControlsAt: 375`.

## Arabic-First & Bilingual RTL Font Pairings

All families below are proven OFL fonts already bundled across this repository's themes:

| Use Case | `bodyFamily` | `headingFamily` | `weights` | Character & Fit |
|---|---|---|---|---|
| **Enterprise / FinTech / Gov (Arabic + Latin)** | `IBMPlexSansArabic` | `body` | `[400, 500, 600, 700]` | Crisp, authoritative, tabular-friendly, balanced metrics in mixed Arabic/English tables |
| **Editorial / Legal / Publishing** | `Cairo` | `body` | `[400, 500, 600, 700]` | Structured neo-grotesque Arabic with strong headline presence |
| **Quiet Corporate / Healthcare** | `Almarai` | `body` | `[400, 700]` (add `500`/`600` if needed) | Calm, highly legible UI sans for clean light surfaces and dense forms |
| **Modern Product / SaaS / Retail** | `Readex Pro` | `body` | `[400, 500, 600, 700]` | Contemporary geometric proportions for friendly bilingual apps |
| **Creative / Dark Studio / Expressive** | `Alexandria` | `body` | `[400, 500, 600, 700]` | Distinct modern display-friendly Arabic that pairs well with dark ink surfaces |
| **Analytics / Operations / Technical** | `Noto Kufi Arabic` | `body` | `[400, 500, 600, 700]` | Compact Kufi rhythm that anchors dense navigation rails and dashboards |
| **Hospitality / Warm Consumer / F&B** | `Baloo Bhaijaan 2` | `body` | `[400, 500, 600, 700]` | Rounded, welcoming shapes suited to menus, loyalty, and family-friendly brands |

## Anti-Slop Guardrails

Route visual direction choices through `design-to-apex` and `hallmark`:

- **Avoid generic purple/indigo SaaS defaults** (`#6366F1`, `#7C3AED`, neon-violet gradients) unless the user's actual logo or brand guide requires violet.
- **Keep surfaces calm**: `page` and `card` should be low-chroma neutrals (tinted subtly with the brand hue, never saturated candy slabs).
- **Separate brand primary from semantic status**: never reuse `accent` for `danger` (if the brand primary is red/crimson, pick a cool slate/navy for primary chrome or shift `accent` slightly and reserve a distinct high-contrast red for errors, always with text/icon cues).
- **One clear accent hierarchy**: let `accent` own primary actions and focus rings, `accentAlt` play a quiet secondary role (charts, subtle tags, links), and keep navigation chrome legible (`>= 4.5:1`).
- **Real component proportions**: never sacrifice Interactive Report readability or form label clarity for decorative borders or oversized radii.
