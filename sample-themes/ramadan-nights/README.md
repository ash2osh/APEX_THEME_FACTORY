# Ramadan Nights — Nocturnal Indigo & Lantern Gold for Universal Theme / Iris

*Deep midnight indigo with warm lantern gold accents and serene crescent emerald highlights.*

| | |
|---|---|
| Base | APEX 26.1.x or 26.2.x · Universal Theme 42 · theme style **Iris** (unchanged) |
| Direction | Deep midnight indigo (`#0B1024`), elevated indigo-slate cards (`#151D38`), midnight chrome (`#0F162E`), warm lantern gold primary accent (`#F2B84B`), serene crescent emerald highlights (`#3CD0A0`), warm ivory primary text (`#F5EFE4`), cool moonlight secondary text (`#A6B2CC`) |
| Typography | **IBM Plex Sans Arabic** (bundled OFL-1.1 WOFF2, weights 400, 500, 600, 700) with full Arabic RTL and Latin support |
| Artwork | `artwork/hero.jpg` (1200×800): hanging pierced-brass fanous lanterns, golden crescent moon, star garlands, and distant mosque silhouette — used on `.app-theme-artwork` hero regions and as a scrim-blended page backdrop honoring `ApexThemePatterns` (`Theme → Background pattern`) |
| Scope | App-wide, strictly scoped under `html.app-theme-ramadan-nights` (`color-scheme: dark`); uses `dark/*`, `dark-chrome`, and `shared` adapter families (`prefix=rn`) |

## Verified

- **Static checks**: `scripts/theme.sh adapters --check` (`drift=0`), `scripts/theme.sh responsive --check` (`drift=0`), `scripts/theme.sh check ramadan-nights` (zero policy, contrast, uniqueness, or `RECIPE_DRIFT` issues; only `COVER_MISSING` pending gallery cover capture).
- **Live Firefox audit (App 100, 20 pages, 1440 px & 375 px, `--chart-reload`)**:
  - Audited pages: `405, 406, 500, 1107, 1202, 1208, 1304, 1401, 1402, 1410, 1411, 1500, 1600, 1601, 1800, 1902, 3002, 3007, 4000, 6303`
  - **WCAG AA contrast failures**: `489 → 0` across all 20 pages (`p6303`: 173 → 0, `p406`: 63 → 0, `p1800`: 63 → 0, `p1601`: 34 → 0, `p4000`: 24 → 0, `p405`: 23 → 0, `p1202`: 16 → 0, `p1304`: 13 → 0, `p1500`: 13 → 0)
  - **Console errors**: `0` · **Failed HTTP requests**: `0` · **Horizontal overflow (1440 px & 375 px)**: `0`
