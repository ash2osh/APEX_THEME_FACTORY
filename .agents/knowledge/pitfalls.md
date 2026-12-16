# Pitfalls and lessons — living record

Every trap this project has fallen into, with the fix that worked. Organised by layer, not by date; each
entry says how it was verified. When something surprises you, add the entry to its layer file and its heading
line here. Verified on APEX 26.1.4 / Universal Theme 42 / Iris, app 102.

Companion files: [`ut-26.1-iris-runtime.md`](ut-26.1-iris-runtime.md) (runtime facts),
[`iris-ut-tokens.md`](iris-ut-tokens.md) (token values), `ut-dom-*.md` (markup hooks),
[`reference/README.md`](reference/README.md) (offline CSS/JS copies).

Entries live in one file per layer under `pitfalls/`. Entry numbers are stable, so `pitfalls §4.3c` still
means entry 4.3c: find it below and open its layer file. Skim this index before theme, runtime or import
work; read a layer file when one of its headings touches the task.

---

## 1. Universal Theme / Iris CSS — [pitfalls/1-ut-iris-css.md](pitfalls/1-ut-iris-css.md)
- **§1.1** Iris declares ~70 `--ut-*` tokens and ~100 `--a-*` atoms with *literal* colours on `:root`
- **§1.1b** Iris 26.1.4 does not render Oracle Sans
- **§1.2** `var()` chains in Iris `:root` resolve at `:root`, not where consumed
- **§1.3** "Atom not found in Core/Iris" ≠ dead
- **§1.4** `.u-Report` utility tables are hard-coded light in the widget CSS
- **§1.5** Component atoms declared *on the element* beat body-level overrides
- **§1.6** Iris `!important` on the tree nav
- **§1.7** Solarized (and most terminal palettes) fail AA on a card surface
- **§1.8** Reference-app demo pages style their own markup with literal light values
- **§1.9** Where a colour comes from when no rule seems to set it
- **§1.10** A scripted `:root` literal-extraction pass can silently drop tokens
- **§1.11** Fixing a themed *text* atom without its paired *background* atom is a half-fix
- **§1.12** A layout rule must match the layout UT actually uses on that element
- **§1.13** A `:root` alias of a palette atom freezes too: restate `--a-form-error-text-color` and the body-info band on the theme scope
- **§1.14** Badge text reads its own atom: circular labels, outline badges and the subtle info badge need theme-scope text atoms
- **§1.15** Consumer CSS on the outer `li.a-CardView-item` or the badge pill doubles the themes' card outline: style one level, through `--a-cv-*`
- **§1.16** A filled `.a-IRR-toolbar` covers its report's rounded corners on 26.2: give it the report's inner radius

## 2. APEX JavaScript and widgets — [pitfalls/2-apex-javascript-widgets.md](pitfalls/2-apex-javascript-widgets.md)
- **§2.1** Navigation-bar menus are built by theme42 on `apexreadyend`; `theme42ready` fires on **window**
- **§2.2** The `menu` widget accepts a `radioGroup` item
- **§2.3** Pages without a navigation bar: `$()` chains don't throw
- **§2.4** Cards regions render after DOM-ready and don't fire `apexafterrefresh` on `refresh()`
- **§2.5** Card > CSS Classes supports `&COLUMN.` substitution and lands on `.a-CardView`
- **§2.6** Alpine.js being registered as a static file doesn't mean it's loaded
- **§2.7** A Dynamic Content region that prints with `sys.htp.p` cannot be refreshed
- **§2.8** JavaScript text messages load only for the exact page language (`en-us` is not `en`)
- **§2.9** Per-user state: Page 0 has no processes, and `nobody` shares every per-user value: use a Per User page 0 item and ignore it for `nobody`

## 3. APEXLang / Builder — [pitfalls/3-apexlang-builder.md](pitfalls/3-apexlang-builder.md)
- **§3.1** Static ID is `advanced { htmlDomId: … }`
- **§3.2** App-level CSS/JS are top-level blocks
- **§3.3** Theme styles of a subscribed theme are read-only and not in APEXLang
- **§3.4** Removing the last app process
- **§3.5** Static files that only exist in the export
- **§3.6** Static files as data
- **§3.7** `apex import` is a full replace
- **§3.8** APEXLang comment lines never come back from `apex export`
- **§3.9** Lists are exported into one `shared-components/lists.apx`
- **§3.10** Translations and `apex import`: two methods, two versions
- **§3.11** APEX 26.2 import dropped two region landmark labels
- **§3.12** A single-file component import can leave the old static URL cached

## 4. Tooling (Chrome DevTools MCP, SQLcl) — [pitfalls/4-tooling.md](pitfalls/4-tooling.md)
- **§4.1** Shared browser state
- **§4.2** Same-document hash navigation does not reload
- **§4.3** The contrast audit finds what screenshots miss
- **§4.3b** The contrast audit's `bgOf()` used to double-composite `<body>`'s own background
- **§4.3d** "0 failures" is not evidence unless the scan says how many nodes it scanned
- **§4.3c** A second `chrome-devtools-mcp --autoConnect` may never answer
- **§4.4** SQLcl / DB
- **§4.5** In an agent-driven tab, `requestAnimationFrame` runs ~1×/s — don't call rAF-deferred UI a defect
- **§4.6** A `@font-face` is only downloaded when something renders text in it
- **§4.7** Computed padding is the padding atom minus the border
- **§4.8** `document.styleSheets` does not list rules from `@import`ed files
- **§4.9** "First matching element" probes pick the wrong element
- **§4.10** Firefox records every tab: scope console and network checks to the page under test
- **§4.11** Firefox refuses cross-origin fonts without CORS (reported as a sanitizer error)
- **§4.12** JET charts paint their colours once: measure them after a reload in the theme
- **§4.13** Pages can look broken when they are not: hidden labels, transparent text, direct dialog access
- **§4.14** Firefox cannot shrink its window below about 500 px, so a 375 px resize measures 500 px: measure phone widths in a same-origin frame
- **§4.15** Firefox can open without Marionette listening: check that port 2828 is listening, not that the window opened
- **§4.16** Consumer app on another server: don't type its URLs (ends the session); `page_audit.py --attach` fetches into a srcdoc frame and opens dialogs by a click
- **§4.17** A parent-chain background walk misses a sibling fill: the contrast snippet samples `elementsFromPoint`
- **§4.18** A collapsed side nav (and its `aria-hidden`) hides the side-menu labels: `page_audit.py` opens it in the page for the scan

## 5. Workflow — [pitfalls/5-workflow.md](pitfalls/5-workflow.md)
- **§5.1** Another agent may be editing the same tree
- **§5.2** Review before claiming
- **§5.5** Hardcoding a package version in a helper script silently skips a theme
- **§5.6** `pkill` on a wrapper shell orphans the Python process doing the work
- **§5.7** The live smoke needs a clean consumer app
- **§5.8** A passing `sync-static --check` does not mean you deploy what is on `main`
- **§5.9** Cloud sessions may leave `claude/…` branches they cannot delete
- **§5.10** An adapter segment is not rendered until every member file has its fence
