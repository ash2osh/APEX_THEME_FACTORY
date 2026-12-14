# Pitfalls §4 — Tooling (Chrome DevTools MCP, SQLcl)

Part of the [pitfalls index](../pitfalls.md); entry numbers are stable and cited as `pitfalls §4.N`.

## 4. Tooling (Chrome DevTools MCP, SQLcl)

### 4.1 Shared browser state
- Every APEX tab shares `localStorage['apex.themeFactory.' + appId]`: navigating *your* tab to `…#theme=x` rewrites the theme
  for the user's other tabs on their next reload. For captures swap the class in the DOM
  (`document.documentElement.className = … 'app-theme-x'`) instead.
- Legacy key `app.theme` is migrated automatically on first page load and then removed.
- Setting that key to pick a theme for a measurement (`localStorage.setItem('apex.themeFactory.102', …)` + reload)
  switches the user's other tabs too. Read the old value first and restore it (or remove the key) when done.
- `resize_page` resizes the **shared Chrome window**; use `emulate {viewport:'1440x900x1'}` (per tab).
- Work in your own tab (`new_page … background:true`), hide `#apexDevToolbar` with a `<style>` for captures,
  close the tab when done.

### 4.2 Same-document hash navigation does not reload
- `navigate_page` to the current URL + `#theme=…` is a hash change; the page-0 bootstrap does not run.
  `ApexThemeFactory.use()` (or `App.theme.use()`) therefore reloads explicitly (and strips a stale `#theme=` first,
  because page 0 would otherwise re-apply it).

### 4.3 The contrast audit finds what screenshots miss
- The 40-line `evaluate_script` in `docs/CHROME_DEVTOOLS_MCP.md` (every visible text node vs its blended
  background, AA thresholds) caught dark-on-dark radio labels, a white IG footer, unreadable Prism tokens and
  white doc tables that looked "fine" at thumbnail size. Run it on the standard page list
  (500, 1201, 1202, 1208, 1304, 1402, 1410, 1500, 1600, 1910/1912, 3110, 4000, 6303, 6304, 405) before
  calling a package verified. Exclusions: `#apexDevToolbar`, hidden nodes; expect Universal Theme's own
  `u-color-*` demo fills (p1304) to fail under any style.
- It only samples nodes present (and visible) at rest, on page load. It missed two Solarized Dark failures that
  only exist on `:hover` (IR/IG toolbar control labels — Iris sets the hover-background atom directly on the
  type-specific `.a-IG-controls-item--*` element, pale, outranking the body-level mapping) and `:empty:before`
  (page 4000's "No Results" state, only rendered once a search returns nothing) — caught instead by PR review
  (2026-09-14, `chatgpt-codex-connector`). Before calling a package verified, also drive the interactive states
  the static audit can't see: hover every toolbar/report control, and empty a search box.

### 4.3b The contrast audit's `bgOf()` used to double-composite `<body>`'s own background
- **Symptom (fixed 2026-09-14, PR review on #3):** a lone 50%-alpha `<body>` background composited to
  `rgb(64,64,64)` instead of the correct `rgb(128,128,128)` — roughly 10.4:1 instead of the real ~4:1, a false
  clean result that could hide a real near-failure.
- **Cause:** the ancestor walk already includes `document.body` (loop condition only excludes
  `document.documentElement`), but the old code then re-read and re-composited `document.body`'s background a
  second time as the "page background" backdrop — while never reading `document.documentElement`'s own
  background at all.
- **Fix:** after the loop, composite `acc` once over `document.documentElement`'s background (if any, else
  white) — not over `document.body`'s again. Sanity-check both cases before trusting a re-derived copy of this
  script: 50% red / 50% blue / white → `rgb(191,64,128)`; lone 50% black on `<body>` over an unstyled canvas →
  `rgb(128,128,128)`.

### 4.3d "0 failures" is not evidence unless the scan says how many nodes it scanned
- **Two ways a contrast sweep reports clean while the page is broken, both met in this project:**
  1. *The instrument can't see the nodes.* The documented audit walked text nodes and read CSS `color`. Oracle
     JET paints SVG text with `fill`, and `<text>` is not reached usefully by a body text-node walk — so
     p1902, with **24 of 25** chart labels at 1.46–1.62:1, reported **clean** on every pass before 2026-09-17.
     Fixed by querying `svg text, svg tspan` explicitly and scoring `fill`
     (now `tools/browser_check.py::_contrast_function`, regression test
     `tests/test_browser_check.py::ContrastInstrumentTests`).
  2. *The scan ran somewhere else.* A probe pointed at the wrong tab/page returns `{svgTextNodes: 0,
     failures: 0}` — **byte-identical in shape to a genuine pass**. Hit live on 2026-09-17: a chart probe ran
     against the previous page because the tab had moved on.
- **Rule:** every audit result must carry the population it examined (`svgTextNodes`, node count, page id,
  `document.documentElement.className`), and a claim about a component must assert that count is non-zero for
  *that* component. `failures: 0` alone is not falsifiable and must not be quoted as evidence.
- Corollary for verdicts: when a scenario's PASS depends on an instrument, the instrument needs its own test.
  Fixing the blind spot **before** the re-sweep is what let p1902 fail honestly rather than read as clean.

### 4.3c A second `chrome-devtools-mcp --autoConnect` may never answer
- When another instance already holds the Chrome connection (or Chrome is showing the consent prompt),
  `tools/call` requests simply never return. The daemon now times out per request
  (`THEME_FACTORY_CHROME_MCP_TIMEOUT`, default 60 s) and keeps serving; before 2026-09-16 the first
  such call held the lock forever and every client hung. Use the daemon that owns the approved session
  (`THEME_FACTORY_CHROME_MCP_SOCKET=…`) instead of starting a second one.

### 4.4 SQLcl / DB
- `apex_application_theme_styles` lists the six Iris/Vita/Redwood rows; `apex_application_static_files`
  shows what is really deployed (sizes tell you whether the working tree was imported).
- `sql -S -name docker-demo` validate + import ≈ 65 s; validate alone ≈ 25 s.
- `whenever sqlerror exit failure` does **not** stop a script after a failed `apex validate` (probe
  2026-09-23: a deliberately broken page produced three `APEXlang Compile Errors`, the next statement still
  ran, `sql` exited 0). Anything after validate in the same script — an `apex import` — would run. Imports
  therefore run a separate, text-checked validate first (`scripts/apex-validate.sh` greps
  `Validation successful`; `SqlclClient.validate` requires validation/success text), then validate + import
  in one session. Cost: ~25 s per import.

### 4.5 In an agent-driven tab, `requestAnimationFrame` runs ~1×/s — don't call rAF-deferred UI a defect
- Alpine's `x-show` hide path goes through `_x_toggleAndCascadeWithTransitions`, which defers with
  `requestAnimationFrame` (when `document.visibilityState === 'visible'`). A tab driven over CDP is not being
  painted, so rAF ticks about once per second: measured 2026-09-16, `open=false` left `display:block` at
  0/50/150/400 ms and only became `display:none` at ~1000 ms (`_x_hidePromise` still set the whole time).
  A 300–400 ms settle window "proves" a phantom bug. Poll to ≥ 2 s, and count rAF ticks
  (`let n=0,t=()=>{n++;requestAnimationFrame(t)}`) before trusting any animation-frame-timed measurement.
- Same class of trap: instrumenting APEX APIs can *create* the failure. Replacing `apex.item` with a wrapper
  dropped its static members (`apex.item.existsInMemoryState`) and aborted the very refresh under test with
  `TypeError`. Measure with element/DOM identity and `ajaxSuccess`/`ajaxError` hooks instead of monkey-patches.

### 4.6 A `@font-face` is only downloaded when something renders text in it
- A declared face that no captured page uses is indistinguishable, to a naive probe, from a face that is
  missing: `document.fonts.check()` is false and no `performance` resource entry exists, because the browser
  never fetched it. Met 2026-09-17 on `solarized-dark`, which declares an IBM Plex Mono face: no consumer page
  renders monospace text, so `mono/400` came back `check: false` with an empty `requestUrl` on all 12 browser
  rows, and `heading/700` failed on every page except the one business page that renders a 700-weight heading.
  The package was correct throughout — `--app-font-family-mono` resolved to `"ThemeFactory-solarized-dark-mono",
  ui-monospace, monospace`, the WOFF2 was registered and served, and a forced load fetched it from
  `.../solarized-dark/1.1.0/fonts/ibm-plex-mono-regular.woff2` in ~20 ms.
- **Force the face, then judge that.** `await document.fonts.load('<weight> <style> 16px "<family>"', 'Ag0')`
  and require every returned `FontFace` to report `status === 'loaded'`. That answers the question the evidence
  actually claims — *is this face installed and usable from the package* — instead of *did this page happen to
  use it*. `tools/browser_check.py::page_snippet()` does this (introduced in `c88ce9d` in the since-removed `browser_matrix.py`).
- **Read `performance.getEntriesByType('resource')` after the forced loads, never before.** The request only
  exists once the load is forced, and `requestUrl` is what stops `document.fonts.check()` passing on a
  system fallback with the same name. Order matters: probe, then harvest.
- The inverse failure is worth naming too. A check can be wrong in the *pessimistic* direction, and that is
  still a defect — it cost a 50-minute re-capture and briefly looked like a broken theme. "The gate said no"
  is not the same as "the artifact is bad": confirm which, live, before changing either one.

### 4.7 Computed padding is the padding atom minus the border
- UT paints `padding-block: calc(var(--a-button-padding-y) - var(--a-button-border-width, 1px))` (inputs likewise with
  `--a-field-input-*`). A `.375rem` (6px) atom reads `paddingTop: "5px"` in `getComputedStyle`. Compare against
  `atom − 1px`, or read the custom property itself, before calling a value wrong (met 2026-09-24, step 2.5).

### 4.8 `document.styleSheets` does not list rules from `@import`ed files
- app 102 loads themes through `@import` in `app.css`; a top-level scan of `sheet.cssRules` only sees
  `CSSImportRule`s and reports a rule missing that is live. Recurse: `rule.styleSheet && scan(rule.styleSheet)`.

### 4.9 "First matching element" probes pick the wrong element
- On most pages the first `.t-Button` is the header's `.t-Button--headerTree` (menu toggle) and the first
  `.apex-item-text` can be a floating-label field (`paddingTop` ≈ 25px). Scope probes to `.t-Body-content`, exclude
  `.t-Button--headerTree` / `--small` / `--large` / `--tiny` / `--noUI` and
  `.t-Form-fieldContainer--floatingLabel`, and record the element id you measured.

### 4.10 Firefox records every tab: scope console and network checks to the page under test
- The Firefox DevTools MCP keeps one console and one network log for the whole browser, not per tab. A console error
  from a previous tab (or another site) fails the page under test unless the check is limited by host
  (`urlContains`) and by time (`sinceMs` from the start of the row). Its default limit of 50 can also hide older failures.
- An empty answer is printed as a summary line ("Total messages: 0, Filters: level=error"), which a naive filter reads
  as an error. Keep only lines with a level word.

### 4.11 Firefox refuses cross-origin fonts without CORS, and reports the refusal as a sanitizer error
- An injected stylesheet served from another origin (here `127.0.0.1:8765`) loads its `@font-face` files cross-origin.
  Without `Access-Control-Allow-Origin` Firefox fails them with `NetworkError`, and the console says
  "downloadable font: rejected by sanitizer". The font itself is fine: the consumer's own copy loads. Send CORS headers
  from any local server used to inject CSS, and check a `FontFace` load before reading the font checks.
- Firefox does not list font loads in resource timing, so a font check that needs a `resource` entry always fails there.
  Fetch the face's own `url()` (from its `CSSFontFaceRule`) to prove the bytes come from the package.

### 4.12 JET charts paint their colours once; a per-theme class swap measures the wrong chart
- Oracle JET reads its `--oj-*` colours at bootstrap and bakes them into SVG `fill`. Swapping `html.app-theme-*` in the
  page afterwards leaves the chart in the colours of the page's first theme, so the audit reports failures a real visitor
  never sees. Measure charts after the runtime reloads the page in that theme (`use(theme)`), and restore the visitor's
  stored choice afterwards. `tools/page_audit.py --chart-reload` does this on pages that draw SVG.

### 4.13 Pages can look broken when they are not
- A visually hidden label (clipped to 1px) is not visible text, and the contrast audit must skip it. Transparent text is
  invisible too: a collapsed side navigation hides its labels that way on purpose.
- Modal dialog pages (`pageMode: modalDialog`) report "cannot be rendered successfully" when opened directly. Check
  them from the page that opens them.
  `tools/page_audit.py` does this itself: it finds the opening page from the APEXLang links, runs that page's
  `apex.navigation.redirect('#action$a-dialog-open?...')` opener and audits inside the dialog frame.

### 4.14 Firefox cannot shrink its window below about 500 px, so a 375 px "resize" measures 500 px
- **Symptom (2026-11-03):** the audit and release smoke reported their 375 px rows, but `window.innerWidth` read 500.
  `set_viewport_size` is a WebDriver window resize, and the Firefox window has a minimum width.
- **Fix:** load the page into a same-origin iframe of the requested width and measure inside it
  (`tools/phone_frame.py`). Check the frame's own `innerWidth` against the width asked for; the phone row fails if
  they differ. Same-origin means the parent can script the frame, so the theme and contrast checks run inside it.

### 4.15 Firefox can open without Marionette listening: check port 2828, not the window
- **Symptom (2026-12-05, Ubuntu 26.04):** `/usr/bin/firefox --marionette …` (the `/usr/lib/firefox` build) opened
  normally but never listened on 2828. It logged `Wayland Proxy … bind() error : Permission denied` and
  `unshare(CLONE_NEWPID): EPERM`. The leftover processes then refused `kill` and `kill -9` and kept the profile
  locked. It made no difference whether the agent's sandbox or the user's own shell started it.
- **Fix:** start Firefox in whatever way ends with Marionette listening on 2828; how is the user's choice. That
  day a different Firefox build started with the same flags worked. Before blaming the daemon, check with
  `ss -ltnp | grep 2828`. Stuck processes go away when the session ends, or with `sudo kill`.

### 4.16 Auditing a consumer app on another server: never type its URLs, and open dialogs by a click
- **Symptom (2026-12-14, consumer app audit):** typing `f?p` or friendly URLs into the signed-in tab ended the APEX
  session; normal pages sent `X-Frame-Options: DENY`, so the phone frame could not load them; a dialog URL built by
  hand was refused (it needs the `dialogCs` checksum only the link adds), and the dialog opened in the top window,
  not in the frame that held its parent page.
- **Fix:** `tools/page_audit.py --attach` keeps the tab where it is: it fetches each page with the tab's own session
  (`?session=` from `apex.env.APP_SESSION`) and shows it in a full-tab iframe through `srcdoc` with an injected
  `<base href>` (same-origin, so XFO does not apply); widths are the iframe's width. Dialogs open by `click()` on the
  parent's link, and the checks then run in the top window's dialog frame.
- **Also:** a page reached through a redirect measured differently 2.5 s after load: the audit measures it again
  (`REDIRECT_SETTLE_S`) and keeps the later numbers, with the first counts in `redirect.firstFailures`. In
  `--attach` mode a page that lands on another page number (login, home, error) is an error, not a record.
- **Dialog links without an alias** (`--dialogs 21:20`): the link is found by `pageId=21`, `p_page_id=21`,
  `clear=21` / `clear=RP,21` (friendly URLs) or `f?p=APP:21` after decoding `\u002F`, `\u0026` and `&amp;`.
- **Live on app 102 (2026-12-14):** APEX pages carry `<base href="/ords/">`. An injected base placed in front of it
  won, so `app.bundle.css` and the app's JS resolved under the page path and were blocked (`nosniff`), and
  contrast was measured without the theme CSS. The page's own base is now made absolute instead. A dialog that a
  *button* opens has no link attribute: its `apex.navigation.redirect('#action$a-dialog-open…')` call is in a
  script, and its `trgEl` names the button to click.
- **Limits:** the srcdoc frame inherits the tab's Content Security Policy. An app with CSP nonces blocks the
  fetched page's inline scripts (its nonce is new), so `apex.env` never appears; without `unsafe-eval` the frame
  checks (`contentWindow.eval`) fail. APEX's `history.replaceState` from `about:srcdoc` can log console errors
  that are the frame's, not the page's: read `record["console"]` with that in mind.

### 4.17 A parent-chain background walk misses a sibling fill: sample what is painted under the text
- **Symptom (2026-12-14):** tree-nav labels scored against the side bar, not the `.a-TreeView-row` fill that sits
  under them as a *sibling*, so selected-item failures were both missed and invented.
- **Fix:** the contrast snippet (docs/CHROME_DEVTOOLS_MCP.md) composites `document.elementsFromPoint()` at the text's
  centre, from the text's element down; it falls back to the parent walk when the text is off-screen or not
  hit-testable (`pointer-events: none`).

### 4.18 A collapsed side nav hides every side-menu label from the contrast audit
- **Symptom (2026-12-14, app 102 p500):** the audit reported 0 failures in Citrus Pop, Cobalt Press and Estate
  Slate while their selected side-menu label was 2.30 / 2.92 / 3.25:1. The nav was collapsed
  (`js-navCollapsed--hidden`), so the labels had no box, and collapsing also sets `aria-hidden="true"` on the nav
  container, which the scan skips on purpose.
- **Fix:** `page_audit.py` opens a collapsed nav in the page only before the scan (`NAV_OPEN_JS`: body
  `js-navExpanded`, nav `visibility: inherit`, container `aria-hidden="false"`) and puts all of it back after
  (`NAV_RESTORE_JS`); `record["nav"]` says how many labels were then on screen. It never clicks the toggle, so the
  visitor's stored nav preference is untouched. Opening only the classes is not enough: the `aria-hidden` must go too.

