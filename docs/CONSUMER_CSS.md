# Your app's own CSS under Theme Factory themes

An app that installs Theme Factory themes usually has CSS of its own: a brand header, status colours, card tweaks.
Written for stock Iris, that CSS keeps its fixed colours when a visitor switches theme, and the result is
low contrast (white text on a light fill, a teal label on a dark side bar) or a doubled outline. This page is the
pattern that follows the themes, and `tools/consumer_css_lint.py` checks a stylesheet against it.

```bash
python3 tools/consumer_css_lint.py path/to/app.css
```

It prints `file:line: SEVERITY CODE message` per finding and `CONSUMER_CSS status=PASS|FAIL`. It fails only on errors;
add `--strict` to fail on warnings too, `--json` for a machine-readable report.

## 1. Read the versioned API, not package internals

The themes expose a small set of variables for app CSS. Every package declares them, and with no theme active
they carry the Iris defaults. `theme.sh check` measures each text/fill pair below against WCAG AA (4.5:1) and fails
a theme that misses one (`THEME_PAIR_CONTRAST`). It can only measure colours the theme's own tokens resolve to.
A theme that aliases Iris for every pair (Linen) is left to the live contrast audit; a theme where only some pairs
resolve gets a `THEME_PAIRS_UNRESOLVED` note naming the rest. In the other eight sample themes every pair is measured
and passes.

They are declared on `body` as well as `:root`, so override one on `body` or a lower element, not on `:root`.

| Variable | Role |
|---|---|
| `--tf-api-version` | `1`. Names and roles in a version never change or go away; new ones raise the number. |
| `--tf-surface-page` / `--tf-surface-raised` | page canvas / regions, cards, dialogs |
| `--tf-text` / `--tf-text-muted` | body text / labels, subtitles (on either surface) |
| `--tf-border` / `--tf-radius` | decorative hairline / the theme's medium radius |
| `--tf-sidebar-background` | side navigation fill |
| `--tf-sidebar-text` / `--tf-sidebar-text-muted` / `--tf-sidebar-text-selected` | text on `--tf-sidebar-background`: normal, secondary, and the colour the theme gives the current or selected item |
| `--tf-primary` / `--tf-on-primary` | primary fill / text on it |
| `--tf-primary-text` | primary as text on `--tf-surface-raised` (links, emphasis) |
| `--tf-success`, `--tf-warning`, `--tf-danger`, `--tf-info` | status fills |
| `--tf-on-success`, `--tf-on-warning`, `--tf-on-danger`, `--tf-on-info` | text on those fills |

Anything else (`--app-*`, a theme's private `--cit-*` or `--sol-*`) is package-internal and can change in any
release. The linter warns on `var(--app-…)` (`INTERNAL_TOKEN`).

## 2. Keep the brand look for "no theme" only

Put your brand colours in tokens defined only in the brand scope, and read them with a theme fallback:

```css
/* brand tokens: defined only when no Theme Factory theme is active */
html:not([class*="app-theme-"]) {
    --brand-c-0b5cad: #0b5cad;
    --brand-c-ffffff: #ffffff;
}

/* the rule works in both worlds: brand colour without a theme, the theme's colour with one */
.my-header {
    background: var(--brand-c-0b5cad, var(--tf-primary));
    color:      var(--brand-c-ffffff, var(--tf-on-primary));
}
```

- Name brand tokens `--brand-c-<hex>` and define them **only** in `html:not([class*="app-theme-"])`. Defined
  anywhere else they win under every theme too (`BRAND_TOKEN_SCOPE`, an error).
- A literal colour outside the brand scope is fixed under every theme (`LITERAL_COLOR`). Use the pattern above.
- **Fixed status tints keep fixed text colours.** A rule that sets both a literal background and a literal text
  colour (`.status-late { background: #fde2e1; color: #7a1712; }`) is a self-contained pair, not flagged.
- **White text on a coloured fill uses the fill's contrast colour.** `color: #fff` on `var(--tf-primary)` is
  2.4–2.9:1 in themes with light primaries; write `var(--tf-on-primary)` (`WHITE_ON_FILL`). In Iris terms that is
  `--ut-palette-primary-contrast`.

## 3. One section for theme-only overrides

When something needs a different value under any theme (not a colour that the fallback already handles), keep it
in one clearly marked section:

```css
/* ---- theme-only overrides ---- */
html[class*="app-theme-"] .my-header { box-shadow: none; }
```

Per-theme fixes use the theme's class, `html.app-theme-citrus-pop …`. The linter accepts literal colours and
card rules in these sections, since they are deliberate.

## 4. Cards: style one level (pitfalls §1.15)

The themes style the inner `.a-CardView` (its own border and radius) and give the `.a-CardView-badge` holder a
coloured background. An app that also puts a border, radius or top accent on the outer `li.a-CardView-item`, or a
pill on `.a-CardView-badgeValue`, gets a double outline and a pill inside a pill (`CARD_OUTER_LEVEL`).
Set the Cards atoms on your region instead; themes and Iris both read them:

```css
.my-cards {
    --a-cv-border-radius: var(--tf-radius);
    --a-cv-badge-background-color: transparent;
}
```

## Checking a running app

`tools/page_audit.py` measures contrast in the browser. For a consumer app on another server, attach it to a tab
where you are already signed in (see the script's `--help`, "remote" options).
