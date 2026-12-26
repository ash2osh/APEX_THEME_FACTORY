# Ramadan Dawn — Alabaster Parchment & Mosque Emerald for Universal Theme / Iris

*Warm alabaster parchment, crisp ivory surfaces, deep mosque emerald actions, and burnished brass highlights.*

The light companion to [Ramadan Nights](../ramadan-nights/).

| | |
|---|---|
| Base | APEX 26.1.x or 26.2.x · Universal Theme 42 · theme style **Iris** (unchanged) |
| Direction | Parchment page (`#FAF6EE`), white cards, twilight-teal chrome (`#0E3530`), emerald actions (`#0F5C4A`), burnished-brass marks (`#8A5D16`) |
| Surfaces | Explicit steps, no `color-mix()`: page `#FAF6EE`, card `#FFFFFF`, subtle `#F4EDDF`, input `#FFFDF8`, hover `#ECF3EE`, selected `#D9E9E1` |
| Geometry | 5 / 10 / 16 px radii, 38 px controls, soft warm shadows, cards that rise 2 px on hover |
| Typography | **IBM Plex Sans Arabic** (bundled OFL-1.1 WOFF2, weights 400, 500, 600, 700), Arabic and Latin |
| Artwork | `artwork/hero.jpg` (1200×800), original vector drawing: dawn sky, mosque skyline, crescent, brass lanterns, eight-point-star filigree. Used in `.app-theme-artwork` heroes and as a page backdrop under an 88–97 % parchment scrim; **Theme → Background pattern** turns the backdrop off |
| Scope | `html.app-theme-ramadan-dawn` (`color-scheme: light`); `light/*` and `shared` adapter families (`prefix=rd`) |

## Contrast

| Pair | Ratio |
|---|---|
| Primary text `#1F2624` on page / card | 14.31 / 15.43 |
| Secondary text `#4F5B58` on page / card / selected | 6.56 / 7.07 / 5.62 |
| `#FFFFFF` on accent `#0F5C4A` / accentAlt `#8A5D16` / danger `#A62839` | 7.92 / 5.74 / 7.04 |
| Side menu: text / muted on `#0E3530`; selected `#F7E6BF` on `#174B44` | 12.07 / 7.89 / 8.01 |
| Control border `#857A62` on card / page / selected (needs 3:1) | 4.24 / 3.93 / 3.37 |
| Secondary text over the darkest backdrop pixels | 5.3 |

## Verified

- **Static**: `theme.sh adapters --check` and `responsive --check` (`drift=0`), `theme.sh check ramadan-dawn` (`status=PASS issues=0`).
- **Firefox audit** (APEX 26.2, app 100, 27 pages, 1440 px and 375 px, `--chart-reload`; 4,726 text nodes plus 230 after chart reloads): 0 contrast
  failures, 0 overflow, 0 failed app requests, 0 theme console errors. The map page (1906) logged two failed tiles
  from Oracle's external `elocation.oracle.com` server.
- **After that audit** the backdrop was made fainter, and tab underlines, corner radii and the paper behind calendars,
  classic reports and code samples were refined. Those changes were checked by screenshot on the affected pages; the
  27-page sweep was not repeated.
- **States**: default, hot, primary, danger, success and warning buttons at rest, hover, active and focus: 5.74:1 or better.
  Side menu, report menu, modal dialog and validation message inspected.
- **RTL** (app switch, `dir="rtl"`): pages 406, 500, 1402, 1410, 1601 with no overflow. The artwork moves to the
  left edge but its drawing is not flipped.
- **Fonts and patterns**: all four `ThemeFactory-ramadan-dawn-body` faces load; the backdrop turns off and on through
  `ApexThemePatterns`; page 500 shows the artwork once.
