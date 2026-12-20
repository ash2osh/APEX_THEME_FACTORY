# Chrome DevTools MCP — install & usage

> Firefox is the default browser for live checks now. This page covers the Chrome backend, which stays
> available with `THEME_FACTORY_BROWSER=chrome` and `tools/chrome_mcp_daemon.py`. See [FIREFOX_DEVTOOLS_MCP.md](FIREFOX_DEVTOOLS_MCP.md).

`chrome-devtools-mcp` (Google, https://github.com/ChromeDevTools/chrome-devtools-mcp) gives agents
Puppeteer/CDP access to Chrome: pages, snapshots, screenshots, `evaluate_script`, console,
network, emulation, performance traces.

In this project it connects to **the user's already-running Chrome** (not a throw-away profile)
so it sees the APEX Builder session, cookies and the logged-in app.

## How the connection works

Chrome ≥ 144 exposes a user-consented remote-debugging endpoint:

1. In Chrome open `chrome://inspect/#remote-debugging` and enable **Allow remote debugging for this browser**.
2. Start the server with `--autoConnect`. It reads `DevToolsActivePort` from the stable-channel
   profile and attaches. No `--remote-debugging-port` flag on Chrome is needed.
3. The **first** tool call after start can take 20–40 s (Chrome may show a consent prompt).
   Later calls are fast. Don't treat a slow first `list_pages` as a failure.

`http://127.0.0.1:9222/json/version` returns an empty body in this mode — that is expected; the
endpoint is gated, not broken.

## Persistent project daemon

Start this once, while Chrome approval is available, before running project browser checks:

```bash
python3 tools/chrome_mcp_daemon.py
```

Then call the allowlisted MCP tools through:

```bash
python3 tools/chrome_devtools_client.py list_pages
```

The daemon keeps one MCP/Chrome session open across Linux, macOS, and Windows:
- **Linux & macOS**: Default socket is `$XDG_RUNTIME_DIR/chrome-mcp/chrome-mcp.sock` (or `/tmp/apex-theme-factory-<uid>/chrome-mcp/chrome-mcp.sock`), with a private `0700` directory and `0600` socket.
- **Windows**: Default endpoint is TCP loopback `127.0.0.1:9223` (since standard Python on Windows lacks `AF_UNIX` socket support).
- **TCP loopback (all platforms)**: Set `THEME_FACTORY_CHROME_MCP_SOCKET` to `127.0.0.1:<port>` or `tcp://127.0.0.1:<port>` (e.g. `127.0.0.1:9223`) to override the endpoint or run over localhost TCP instead of UNIX sockets if preferred.
- **TCP token**: loopback TCP is reachable by every local account, so a TCP daemon writes a random token to
  `tcp-<port>.token` in the per-user state directory (`%LOCALAPPDATA%\apex-theme-factory\chrome-mcp\` on Windows,
  next to the socket elsewhere) and refuses any request without it. The client reads it on every call; the daemon
  deletes it on exit. `THEME_FACTORY_CHROME_MCP_TOKEN_DIR` moves it (the tests use a temp directory).

Set `THEME_FACTORY_CHROME_MCP_SOCKET` only when deliberately connecting to a known existing project daemon. The client does not silently spawn a daemon; a missing or failed daemon is reported as an error. Do not start a second daemon while the first owns the approved Chrome session: a second `chrome-devtools-mcp --autoConnect` instance may never answer while the first holds the connection.

Lifecycle guarantees (verified by `tests/test_chrome_mcp_daemon.py`):
- Requests are correlated by JSON-RPC id through a reader thread; a call the MCP never answers fails with a
  timeout error after `THEME_FACTORY_CHROME_MCP_TIMEOUT` seconds (default 60) and does **not** block later clients.
- `SIGTERM`/`SIGINT`/`SIGHUP`/`SIGBREAK` stop the accept loop, terminate the MCP child, join the reader threads and unlink
  the socket only if it is still the one this daemon created. A stale socket left by a crash is replaced on the
  next start after a connection probe confirms nothing is listening.
- Child process execution cross-platform: resolves npm wrappers (`.cmd`/`.bat`) and Python scripts correctly across Windows, macOS, and Linux.
- The tool allowlist is the chrome-devtools-mcp tool set (mutating tools included — the socket is same-uid
  private, and a TCP endpoint requires the per-user token); `take_heapsnapshot` and unknown names are refused
  without being forwarded.
- A failed `initialize` handshake stops the MCP child instead of leaving it (and the daemon) running.
- `THEME_FACTORY_CHROME_MCP_EXECUTABLE` overrides the MCP binary (used by the tests with a fake server).

## Installation

```bash
npm i -g chrome-devtools-mcp@1.9.0
```

Add it to your MCP client the way that client expects. For example, in Claude Code:

```bash
claude mcp add --scope user chrome-devtools -- npx -y chrome-devtools-mcp@1.9.0 --autoConnect
```

## Tool cheat-sheet (v1.9.0)

All page-scoped tools require `pageId` (from `list_pages`) because `--pageIdRouting` is on by default.

| Need | Tool |
|---|---|
| Find the APEX tab | `list_pages` → pick the `localhost:8181/ords/r/demo/ut/...` entry |
| Open / reload a page | `navigate_page {pageId, url}` / `navigate_page {pageId, type:"reload"}` |
| Accessibility tree with uids | `take_snapshot {pageId}` |
| Screenshot (whole page / element) | `take_screenshot {pageId, fullPage?, uid?}` |
| Runtime DOM / computed CSS / apex.env | `evaluate_script {pageId, function:"() => ..."}` |
| Console errors | `list_console_messages {pageId}` |
| Network failures | `list_network_requests {pageId}` |
| Responsive check | `resize_page {pageId, width, height}` or `emulate {pageId, ...}` |
| Click / type | `click {pageId, uid}` / `fill {pageId, uid, value}` |

### `evaluate_script` snippets for APEX

```js
// identify page + theme
() => ({ app: apex.env.APP_ID, page: apex.env.APP_PAGE_ID, v: apex.env.APEX_VERSION,
         body: document.body.className })

// which region owns an element, and its Static ID
() => { const el = document.querySelector('.t-Region'); const r = el.closest('.t-Region');
        return { id: r.id, classes: r.className, staticId: r.dataset.regionId ?? r.id }; }

// winning computed values for a selector
() => { const cs = getComputedStyle(document.querySelector('.t-Region-header'));
        return ['padding','background-color','border-radius','box-shadow'].map(p => [p, cs.getPropertyValue(p)]); }

// read Iris design tokens
() => Object.fromEntries(['--ut-palette-primary','--ut-border-radius-lg','--ut-shadow-md']
        .map(n => [n, getComputedStyle(document.documentElement).getPropertyValue(n).trim()]))

// prototype a CSS change (temporary — must be moved to static-files/css afterwards)
() => { const s = document.createElement('style'); s.id = 'proto'; s.textContent = '.app-x{padding:1rem}';
        document.head.append(s); return 'ok'; }
```

### Contrast audit (run before calling any theme or restyle "verified")

Every visible text node vs its effective background — the elements painted under the text's centre
(`elementsFromPoint`, using the first client rect's midpoint `getClientRects()[0]` when present for multi-line
inline elements, so a sibling fill counts; falling back to the ancestor chain when the text is off-screen or
excluded from hit-testing by `pointer-events: none`), translucent
layers composited with source-over maths (alpha preserved until an opaque layer, then the page canvas) — against the AA thresholds (4.5:1, or
3:1 for ≥ 24 px / bold ≥ 18.66 px). Sanity checks: 50 % red over 50 % blue over white must give `rgb(191,64,128)`;
a lone 50 % black on `<body>` over an unstyled canvas must give `rgb(128,128,128)` (not `rgb(64,64,64)` — that
number means `<body>`'s background got composited twice). Returns the failures with selector, colours, ratio.
Pass it as the `function` of `evaluate_script` after the page has settled (Cards/IG render asynchronously —
wait ~1.5 s or hook their events first). Expect Universal Theme's own `u-color-*` demo fills (p1304) to fail
under every style; anything else is yours.

```js
async () => {
  await new Promise(r => setTimeout(r, 1500));
  const parse = c => { if (!c) return null; const m = c.match(/[\d.]+/g); if (!m) return null; const s = /^color\(\s*srgb\b/i.test(c) ? 255 : 1; const [r,g,b,a] = m.map(Number); return { r: r*s, g: g*s, b: b*s, a: a === undefined ? 1 : a }; };
  const lum = ({r,g,b}) => { const f = v => { v /= 255; return v <= 0.03928 ? v/12.92 : ((v+0.055)/1.055)**2.4; }; return 0.2126*f(r)+0.7152*f(g)+0.0722*f(b); };
  // source-over: `top` composited over `under`, alpha preserved until an opaque layer is reached
  const over = (t, u) => { const a = t.a + u.a*(1-t.a); return a ? { r: (t.r*t.a + u.r*u.a*(1-t.a))/a, g: (t.g*t.a + u.g*u.a*(1-t.a))/a, b: (t.b*t.a + u.b*u.a*(1-t.a))/a, a } : { r: 0, g: 0, b: 0, a: 0 }; };
  const WHITE = { r: 255, g: 255, b: 255, a: 1 };
  const bgOf = el => { let e = el, acc = { r: 0, g: 0, b: 0, a: 0 }; while (e && e !== document.documentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { acc = over(acc, c); if (acc.a >= 0.999) return acc; } e = e.parentElement; } const html = parse(getComputedStyle(document.documentElement).backgroundColor); const canvas = (html && html.a > 0) ? over(html, WHITE) : WHITE; return over(acc, canvas); };
  // What is painted under the text: a sibling (the tree-nav label sits over a sibling .a-TreeView-row) is invisible to a
  // parent walk, so sample the stack at the text's centre (using getClientRects()[0] for multi-line inline elements);
  // off-screen or not hit-testable (e.g. pointer-events: none), fall back to bgOf.
  const bgAt = el => { const rects = typeof el.getClientRects === 'function' ? el.getClientRects() : null;
    const r = (rects && rects.length) ? rects[0] : el.getBoundingClientRect(), x = r.left + r.width/2, y = r.top + r.height/2;
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return bgOf(el);
    const stack = document.elementsFromPoint(x, y), i = stack.indexOf(el); if (i < 0) return bgOf(el);
    let acc = { r: 0, g: 0, b: 0, a: 0 };
    for (const e of stack.slice(i)) { if (e === document.documentElement) break; const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { acc = over(acc, c); if (acc.a >= 0.999) return acc; } }
    const html = parse(getComputedStyle(document.documentElement).backgroundColor); return over(acc, (html && html.a > 0) ? over(html, WHITE) : WHITE); };
  const cr = (a, b) => { const la = lum(a), lb = lum(b); return (Math.max(la,lb)+0.05)/(Math.min(la,lb)+0.05); };
  const bad = [], seen = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n, textNodesScanned = 0, svgTextScanned = 0;
  while ((n = w.nextNode())) {
    const t = n.textContent.trim(); if (t.length < 2) continue;
    const el = n.parentElement; if (!el || el.closest('#apexDevToolbar, script, style, [aria-hidden="true"], .u-VisuallyHidden')) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
    const r = el.getBoundingClientRect(); if (!r.width || !r.height || r.width <= 1 || r.height <= 1) continue;  // 1px = visually hidden
    const fg = parse(cs.color); if (!fg || fg.a === 0) continue; textNodesScanned++; const bg = bgAt(el); const ratio = cr(fg.a < 1 ? over(fg, bg) : fg, bg);
    const size = parseFloat(cs.fontSize), weight = parseInt(cs.fontWeight) || 400, need = (size >= 24 || (size >= 18.66 && weight >= 700)) ? 3 : 4.5;
    if (ratio < need) { const k = el.className + '|' + cs.color + '|' + t.slice(0, 20); if (seen.has(k)) continue; seen.add(k);
      bad.push({ text: t.slice(0, 40), sel: el.tagName.toLowerCase() + '.' + String(el.className).trim().split(/\s+/).slice(0, 3).join('.'), fg: cs.color, bg: `rgb(${Math.round(bg.r)}, ${Math.round(bg.g)}, ${Math.round(bg.b)})`, ratio: +ratio.toFixed(2), size }); }
  }
  // SVG text (Oracle JET charts, sparklines) is painted with `fill`, not CSS `color`, and its nodes are not
  // reached by a body text-node walk in a useful way — score them explicitly or a whole chart reads as clean.
  for (const t of document.querySelectorAll('svg text, svg tspan')) {
    const label = t.textContent.trim(); if (label.length < 1) continue;
    if (t.closest('[aria-hidden="true"], .u-VisuallyHidden')) continue;
    let box; try { box = t.getBoundingClientRect(); } catch (e) { continue; }
    if (!box.width || !box.height) continue;
    const cs = getComputedStyle(t);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
    const fg = parse(cs.fill || t.getAttribute('fill') || ''); if (!fg) continue;
    svgTextScanned++;
    const host = t.ownerSVGElement ? t.ownerSVGElement.parentElement : t.parentElement;
    const bg = bgOf(host || document.body);
    const ratio = cr(fg.a < 1 ? over(fg, bg) : fg, bg);
    const size = parseFloat(cs.fontSize) || 12, weight = parseInt(cs.fontWeight) || 400;
    const need = (size >= 24 || (size >= 18.66 && weight >= 700)) ? 3 : 4.5;
    if (ratio < need) { const k = 'svg|' + cs.fill + '|' + label.slice(0, 20); if (seen.has(k)) continue; seen.add(k);
      bad.push({ text: label.slice(0, 40), sel: 'svg ' + t.tagName.toLowerCase(), fg: cs.fill, bg: `rgb(${Math.round(bg.r)}, ${Math.round(bg.g)}, ${Math.round(bg.b)})`, ratio: +ratio.toFixed(2), size }); }
  }
  return { page: apex.env.APP_PAGE_ID, html: document.documentElement.className, scanned: textNodesScanned + svgTextScanned, textNodesScanned, svgTextScanned, failures: bad.length, sample: bad.slice(0, 25) };
}
```

Offline, the same maths for a palette (pick tints that pass): `.agents/knowledge/pitfalls.md` §1.7.

The sweep scores CSS `color` for HTML text **and** `fill` for `svg text`/`tspan` — added 2026-09-17 after an
run found Oracle JET chart labels failing at 1.46:1 while this snippet reported the page clean
(`tools/browser_check.py` extracts this exact block, so the two cannot drift).

**`failures: 0` on its own is not evidence.** A clean result and a scan that never reached the nodes look
identical, and both have happened here: the pre-2026-09-17 snippet could not see SVG text at all, and a probe
left pointing at the previous page returns `{svgTextNodes: 0, failures: 0}`. The return value carries `page`, `html`, `scanned`, `textNodesScanned`, and `svgTextScanned` for exactly this
reason — quote them, and when the claim is about a specific component (charts, a
grid, a dialog) also report how many of *its* nodes were scanned and check that the number is non-zero. Same
rule for the dialog case: run the audit **inside** the iframe document, or it silently scores the parent page.
See `.agents/knowledge/pitfalls.md` §4.3d.

**Attributing a failure: the bare-Iris A/B.** A ratio below AA does not mean the package caused it — Universal
Theme and APEX ship their own literal colours. Measure the same nodes three times in one script: with the
package class on `document.documentElement`, with it removed (~900 ms settle), then restored. Identical
numbers ⇒ the defect is UT/APEX-owned and no package change can fix it; different numbers ⇒ it is yours. This
is a DOM-only, tab-local change that a reload undoes, and it is the control that makes a "0 package-caused
failures" claim falsifiable.

### Working in the user's browser (etiquette)

- Open **your own tab** (`new_page {url, background:true}`) and close it when done; the user's tabs — and other
  agents' — keep their state.
- `emulate {pageId, viewport:"1440x900x1"}` (or `375x812x2,mobile,touch`) is per tab. `resize_page` resizes the
  shared Chrome window — avoid it.
- `localStorage` is shared by every tab of the origin: never navigate to `…#theme=<name>` for a capture (it
  rewrites the user's stored theme); swap `html.app-theme-*` in the DOM instead.
- Navigating to the current URL plus a hash is a same-document navigation — nothing reloads.
- For captures: hide `#apexDevToolbar` with a temporary `<style>`, blur the focused element, open the side nav
  with `t_Button_navControl`.
- Theme cover automation uses `scripts/theme.sh cover NAME --output PATH`. It runs theme checks before opening
  Chrome, creates a private background tab, verifies app/page identity, emulates 1280×700 per tab, refuses
  console/network errors, writes a 960 px JPEG atomically, and closes the tab in a `finally` path. Overwriting a
  curated cover requires both `--apply` and `--overwrite`; the command never writes `localStorage`.
- Page 406 Theme Lab is the preferred candidate surface because it contains native typography, forms, reports,
  IR/IG, calendar, JET chart, menus and overlays together. Validate at 1440, 1024, 768 and 375 px.

## Rules for this project (spec §13–14, §47, §49)

- **All browser access goes through the daemon**, every session, no exceptions:
  `python3 tools/chrome_devtools_client.py <tool> '<json-args>'`. Not a convenience — Chrome's remote-debugging
  consent is per connection, so calling a `chrome-devtools` MCP tool directly (or starting a second daemon)
  raises a prompt that only the person at the machine can accept, and unattended work stops dead there. A
  second `--autoConnect` instance can also take the connection and never answer (pitfalls §4.3c). If the
  daemon is not running, ask the user to start it while they are present rather than falling back to direct
  calls.
- DevTools is for **inspect, prototype, verify** — never the place where a change lives.
- After every significant change: reload → `list_console_messages` → screenshot → compare → fix source.
- Test refreshable regions after refresh (spec §32) and at ≥ 3 viewport widths (spec §45).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `list_pages` hangs > 60 s | Remote debugging toggle off in `chrome://inspect/#remote-debugging`, or Chrome not running. Check `DevToolsActivePort` exists. |
| Connects to an empty browser | `--autoConnect` missing → it launched its own profile. Fix the client config. |
| `Required at pageId` | Pass `pageId` from `list_pages` on every page-scoped call. |
| Wrong Chrome channel | Add `--channel=beta|dev|canary` to match the running Chrome. |
| `element.click()` on a menu item does nothing | The APEX menu widget listens to mouse events; use `click {pageId, uid}` from a `take_snapshot`. |
| A colour has no matching rule with `style.color` | The rule sets a **custom property** (`--a-…`) or lives in an `@import`ed sheet — check `style.getPropertyValue('--…')` and walk `rule.styleSheet.cssRules`. |
| Cards render empty / hooks miss them | Cards regions load after DOM-ready; wait, or hook `tablemodelviewpagechange` on `document`. |
