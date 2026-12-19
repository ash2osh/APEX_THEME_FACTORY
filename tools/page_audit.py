#!/usr/bin/env python3
"""Page-by-page audit of an APEX app in the browser, through the browser daemon (Firefox by default).

For every page of the app, in each of the given themes, it records the page status, error alerts, console
errors and failed requests of this app, the contrast failures per theme, and horizontal overflow at a phone
width. Results are written one JSON object per page (JSON Lines).

Dialog pages (modal, non-modal, drawer) are opened the way a visitor opens them: from the normal page that links to
them, through that page's own opener, and every check runs inside the dialog frame. A dialog reachable only from
another dialog (a wizard step) is opened along that chain. The record keeps `openedFrom` and `route`. The audit tab is
found again by its window name before each page, because tab indexes shift when a tab in front of it closes.

--attach audits an app on another server in a tab where you are already signed in, without ever typing a URL into
that tab (typing f?p or friendly URLs can end the APEX session). Each page is fetched with the tab's own session and
shown in a full-tab iframe via srcdoc with an injected <base href>, which also gets past X-Frame-Options DENY; widths
are the iframe's width. Dialogs are opened by a real click on the parent page's link, since the dialog URL needs the
dialogCs checksum that only the link adds; APEX opens them in the top window, where the checks then run. Without a
local export give the pages with --pages and dialogs as --dialogs DIALOG:PARENT,... The tab is left as it was.

    python3 tools/page_audit.py --attach --label prod-like --base https://apex.example.com/ords/r/ws/app \
        --pages 1,10,20 --dialogs 21:20 --themes linen,citrus-pop --out scratch/consumer.jsonl

A page whose URL changed on load (a redirect) is measured again after REDIRECT_SETTLE_S: it measured differently
2.5 s after load. The later numbers are kept; `redirect` records where it went and the first failure counts.

--inject-css loads the current theme stylesheets from this repository into each page. Use it on an app whose
own copy of the theme CSS is older than this checkout (the 26.2 copy of app 102 is one).

    python3 tools/page_audit.py --label 26.2 --base http://localhost:8181/ords/r/demo/ut --inject-css \\
        --themes velvet-signal,solarized-dark,linen --out scratch/audit-262.jsonl
"""
import argparse
import base64
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lib.theme_factory.apexlang_parser import _fence_ranges, _find_matching_brace, _iter_blocks  # noqa: E402
from tools.browser_check import LiveBrowserMatrix, _contrast_function, _json_result, _text  # noqa: E402
from tools.browser_client import BrowserClient  # noqa: E402
from tools.phone_frame import DESKTOP_MIN_WIDTH, PHONE_CLOSE_JS, phone_open_js, phone_run_js  # noqa: E402

PAGE_FILE_RE = re.compile(r"^p(\d+)-.*\.apx$")
THEME_CSS_DIR = ROOT / "applications/ut/shared-components/static-files/css/themes"
CSS_SERVER_PORT = 8765

PAGE_INFO_JS = """() => ({
  title: document.title,
  apexPage: (typeof apex !== 'undefined' && apex.env) ? apex.env.APP_PAGE_ID : null,
  notFound: /Page not found|Application not found/i.test(document.body ? document.body.innerText.slice(0, 4000) : ''),
  alerts: Array.from(document.querySelectorAll('.t-Alert--danger, .t-Alert--error, .a-Alert--error, .apex-error'))
    .map(e => e.innerText.trim().replace(/\\s+/g, ' ').slice(0, 200)).slice(0, 5),
  themeClasses: document.documentElement.className.split(' ').filter(c => c.startsWith('app-theme-')),
  svgText: document.querySelectorAll('svg text').length
})"""

OVERFLOW_JS = """() => {
  const right = innerWidth + 1;
  const wide = Array.from(document.querySelectorAll('body *'))
    .filter(e => e.getBoundingClientRect().right > right && e.getBoundingClientRect().width > 0)
    .slice(0, 3).map(e => e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).slice(0, 2).join('.'));
  return { width: innerWidth, scrollWidth: document.documentElement.scrollWidth,
           overflow: document.documentElement.scrollWidth > right, wide: wide,
           themes: Array.from(document.documentElement.classList).filter(c => c.startsWith('app-theme-')) };
}"""

GRID_TOOLBAR_JS = """() => {
  const toolbar = document.querySelector('.a-IG-header > .a-Toolbar');
  if (!toolbar || !toolbar.checkVisibility({visibilityProperty: true, opacityProperty: true})) return {};
  const {width, height} = toolbar.getBoundingClientRect();
  return {width, height};
}"""


def check_grid_toolbar(client, page_id, phone=False):
    probe = phone_run_js(GRID_TOOLBAR_JS) if phone else GRID_TOOLBAR_JS
    result = _json_result(client.call_tool("evaluate_script", {"pageId": page_id, "function": probe}))
    if not result or not result.get("width") or not result.get("height"):
        raise ValueError("Page 1410 is missing its visible .a-IG-header > .a-Toolbar")
    return result


def page_ids(pages_dir: Path) -> List[int]:
    found = {int(m.group(1)) for path in pages_dir.iterdir() if (m := PAGE_FILE_RE.match(path.name))}
    return sorted(page for page in found if page != 0)


DIALOG_MODE_RE = re.compile(r"^\s*pageMode:\s*(modalDialog|nonModalDialog|drawer)\b", re.MULTILINE)
ALIAS_RE = re.compile(r"^\s*alias:\s*(\S+)", re.MULTILINE)
TARGET_PAGE_RE = re.compile(r"^\s*page:\s*(\d+)\s*$", re.MULTILINE)
BUTTON_NAME_RE = re.compile(r"^\s*buttonName:\s*(\S+)", re.MULTILINE)
WHEN_BUTTON_RE = re.compile(r'^\s*whenButtonPressed:\s*@("[^"\n]+"|\S+)', re.MULTILINE)
AUDIT_TAB_NAME = "theme-factory-audit"
AUDIT_FRAME_ID = "tf-audit-frame"
REDIRECT_SETTLE_S = 2.5

# A collapsed side nav hides every side-menu label from the contrast scan (it found nothing there on app 102 p500
# while the selected Citrus Pop label was 2.3:1). Open it in this page only, the way theme42.js marks it open
# (body js-navExpanded, nav visibility inherit, aria-hidden false), without its toggle: the visitor's stored nav preference stays.
NAV_OPEN_JS = r"""async () => {
  const body = document.body, nav = document.querySelector('.t-Body-nav');
  if (!nav || !body.classList.contains('js-navCollapsed')) return { opened: false, collapsed: false };
  body.dataset.tfNavClass = body.className; nav.dataset.tfNavStyle = nav.getAttribute('style') || '';
  body.classList.remove('js-navCollapsed', 'js-navCollapsed--hidden', 'js-navCollapsed--icons');
  body.classList.add('js-navExpanded');
  nav.style.visibility = 'inherit'; nav.style.overflow = 'inherit';
  // Collapsing also sets aria-hidden="true" on the nav container(s), and the scan skips hidden content.
  const label = document.querySelector('.t-TreeNav .a-TreeView-label');
  let hidden = label && label.closest('[aria-hidden="true"]');
  while (hidden) {
    hidden.setAttribute('data-tf-nav-hidden', '');
    hidden.setAttribute('aria-hidden', 'false');
    hidden = hidden.parentElement ? hidden.parentElement.closest('[aria-hidden="true"]') : null;
  }
  await new Promise(r => setTimeout(r, 800));
  const labels = Array.from(document.querySelectorAll('.t-TreeNav .a-TreeView-label'))
    .filter(e => e.getBoundingClientRect().width > 1).length;
  return { opened: true, collapsed: true, navWidth: nav.getBoundingClientRect().width, labels };
}"""
NAV_RESTORE_JS = r"""() => {
  const body = document.body, nav = document.querySelector('.t-Body-nav');
  if (body.dataset.tfNavClass === undefined) return { restored: false };
  body.className = body.dataset.tfNavClass; delete body.dataset.tfNavClass;
  for (const e of document.querySelectorAll('[data-tf-nav-hidden]')) { e.setAttribute('aria-hidden', 'true'); e.removeAttribute('data-tf-nav-hidden'); }
  if (nav) { const style = nav.dataset.tfNavStyle; if (style) nav.setAttribute('style', style); else nav.removeAttribute('style');
             delete nav.dataset.tfNavStyle; }
  return { restored: true };
}"""


def _iter_branch_blocks(text: str):
    """Yield bodies of top-level `branch ( ... )` (or `branch <id> ( ... )`) blocks, skipping fences."""
    pattern = re.compile(r'^[ \t]*branch(?:[ \t]+(?:"[^"\n]+"|[^\s(]+))?[ \t]*\(', re.MULTILINE)
    fences = _fence_ranges(text)
    position = 0
    while True:
        match = pattern.search(text, position)
        if not match:
            return
        fence_hit = next((end for start, end in fences if start <= match.start() < end), None)
        if fence_hit is not None:
            position = fence_hit
            continue
        close = _find_matching_brace(text, match.end() - 1)
        if close == -1:
            return
        yield text[match.start():close + 1]
        position = close + 1


def _submit_targets(text: str) -> Dict[int, str]:
    """Pages a branch goes to after a button submits this page, with that button's request name."""
    buttons, submits = {}, {}
    for _start, _end, name, body in _iter_blocks(text, "button"):
        found = BUTTON_NAME_RE.search(body)
        buttons[name] = found.group(1) if found else name.upper()
    for body in _iter_branch_blocks(text):
        when = WHEN_BUTTON_RE.search(body)
        if when:
            button_id = when.group(1).strip('"')
            if button_id in buttons:
                for target in TARGET_PAGE_RE.findall(body):
                    submits.setdefault(int(target), buttons[button_id])
    return submits


def page_sources(pages_dir: Path) -> Dict[int, Dict]:
    """Per page: its alias, whether it is a dialog page, and the pages its links and buttons target."""
    pages: Dict[int, Dict] = {}
    for path in pages_dir.iterdir():
        match = PAGE_FILE_RE.match(path.name)
        if not match:
            continue
        text = path.read_text(encoding="utf-8")
        alias = ALIAS_RE.search(text)
        pages[int(match.group(1))] = {
            "alias": alias.group(1).lower() if alias else "",
            "dialog": bool(DIALOG_MODE_RE.search(text)),
            "targets": {int(t) for t in TARGET_PAGE_RE.findall(text)},
            "submits": _submit_targets(text),
        }
    return pages


def dialog_routes(pages: Dict[int, Dict]) -> Dict[int, List[int]]:
    """For each dialog page, the shortest chain of pages that opens it: a normal page, then dialog pages.

    A dialog page opened directly renders "cannot be rendered successfully" (pitfalls 4.13), so the audit opens it
    from a page that links to it, as a visitor would. A dialog reachable only from another dialog (a wizard step)
    is opened through that dialog. Ties go to the lowest page number, so the route is stable.
    """
    parents: Dict[int, List[int]] = {}
    for number, info in pages.items():
        for target in info["targets"]:
            if target != number and target in pages:
                parents.setdefault(target, []).append(number)
    routes: Dict[int, List[int]] = {}
    for number in sorted(n for n, info in pages.items() if info["dialog"]):
        queue, seen = [[number]], {number}
        while queue:
            chain = queue.pop(0)
            found = False
            for parent in sorted(parents.get(chain[0], [])):
                if parent in seen or parent == 0:
                    continue
                if not pages[parent]["dialog"]:
                    routes[number] = [parent] + chain
                    found = True
                    break
                seen.add(parent)
                queue.append([parent] + chain)
            if found:
                break
    return routes


DIALOG_FRAME_JS = ("const tfDialogFrame = () => { const frames = Array.from(document.querySelectorAll('.ui-dialog iframe'))"
                   ".filter(f => f.offsetParent !== null); return frames.length ? frames[frames.length - 1] : null; };")

JS_UNESCAPE_HELPER = (
    r"const unescapeJs = s => s.replace(/\\(u[0-9a-fA-F]{4}|u\{[0-9a-fA-F]+\}|x[0-9a-fA-F]{2}|['\"\\bfnrtv0])/g, (_, e) => {"
    r" if (e[0] === 'u') return String.fromCodePoint(parseInt(e[1] === '{' ? e.slice(2, -1) : e.slice(1), 16));"
    r" if (e[0] === 'x') return String.fromCharCode(parseInt(e.slice(1), 16));"
    r" return { b: '\b', f: '\f', n: '\n', r: '\r', t: '\t', v: '\v', '0': '\0' }[e] ?? e; });"
    r" const decodeOnce = s => s.replace(/(?:%[0-9a-fA-F]{2})+/g, seq => { try { return decodeURIComponent(seq); } catch (e) { return seq; } });"
)


def dialog_open_js(number: int, alias: str, wait_ms: int = 8000, submit: str = "") -> str:
    """From the current context (the open dialog, else the page), open page `number` the way its link does.

    The opener is the page's own `apex.navigation.redirect('#action$a-dialog-open?...pageId=N...')` call (it carries
    the dialog checksum) or, inside a dialog, a link or redirect to the page's alias. Resolves once page `number` is
    loaded in a dialog frame. With no link, `submit` names the button request whose branch goes to the page (a wizard
    step's Next): the context page is submitted with it. `wait_ms` stays under the daemon's 10 s limit for one call.
    """
    return f"""async () => {{
  {DIALOG_FRAME_JS}
  {JS_UNESCAPE_HELPER}
  const frame = tfDialogFrame(); const ctx = frame ? frame.contentWindow : window; const doc = ctx.document;
  const found = [];
  const redirectRe = /apex\\.navigation\\.redirect\\(\\s*(?:'((?:[^'\\\\]|\\\\.)*)'|"((?:[^"\\\\]|\\\\.)*)")/g;
  for (const s of doc.scripts) {{
    for (const m of s.textContent.matchAll(redirectRe)) {{
      found.push(unescapeJs(m[1] !== undefined ? m[1] : m[2]));
    }}
  }}
  for (const e of doc.querySelectorAll('[href]')) found.push(e.getAttribute('href'));
  const byId = new RegExp('[?&]pageId={number}(&|$)');
  const byAlias = new RegExp('/' + {json.dumps(re.escape(alias))} + '([?#]|$)', 'i');
  const decode = v => decodeOnce(decodeOnce(String(v || '')));
  const hit = found.find(v => byId.test(v)) || found.find(v => v && byAlias.test(decode(v)));
  const submit = {json.dumps(submit)};
  if (!hit && !submit) return {{ error: 'no link to page {number} on page ' + (ctx.apex && ctx.apex.env ? ctx.apex.env.APP_PAGE_ID : '?') }};
  if (hit) ctx.apex.navigation.redirect(hit); else ctx.apex.submit(submit);
  const until = Date.now() + {wait_ms};
  while (Date.now() < until) {{
    await new Promise(r => setTimeout(r, 250));
    const f = tfDialogFrame();
    try {{
      const w = f && f.contentWindow;
      if (w && w.apex && w.apex.env && String(w.apex.env.APP_PAGE_ID) === '{number}' && w.document.readyState === 'complete') {{
        await new Promise(r => setTimeout(r, 1500));
        return {{ opened: {number}, from: ctx.apex && ctx.apex.env ? ctx.apex.env.APP_PAGE_ID : null }};
      }}
    }} catch (e) {{}}
  }}
  return {{ error: 'page {number} did not open in a dialog' }};
}}"""


DIALOG_SRC_JS = f"() => {{ {DIALOG_FRAME_JS} const f = tfDialogFrame(); return {{ src: f ? f.src : null }}; }}"


def dialog_run_js(source: str) -> str:
    """Run a page check (an arrow-function source) inside the open dialog frame, in the frame's own realm."""
    return f"""async () => {{
  {DIALOG_FRAME_JS}
  const frame = tfDialogFrame();
  if (!frame) return {{ error: 'no dialog open' }};
  const check = frame.contentWindow.eval('(' + {json.dumps(source)} + ')');
  return await check();
}}"""


def _same(source: str) -> str:
    return source


def path_changed(requested: str, final: str) -> bool:
    """A redirect: the page ended on another path (a session or request query alone is not one)."""
    return bool(final) and urlsplit(requested).path.rstrip("/") != urlsplit(final).path.rstrip("/")


def parse_dialogs(spec: str):
    """--dialogs "21=edit-order:20,22:21" -> ({21: [20, 21], 22: [20, 21, 22]}, {21: "edit-order"}).

    Each dialog's chain from its normal page, and the page aliases given (a friendly-URL link names the alias,
    not the page number)."""
    parents: Dict[int, int] = {}
    aliases: Dict[int, str] = {}
    for item in filter(None, (part.strip() for part in spec.split(","))):
        dialog, _, parent = item.partition(":")
        dialog, _, alias = dialog.partition("=")
        if not dialog.isdigit() or not parent.isdigit():
            raise ValueError(f"--dialogs takes DIALOG[=alias]:PARENT page numbers, got {item!r}")
        parents[int(dialog)] = int(parent)
        if alias:
            aliases[int(dialog)] = alias.lower()
    routes: Dict[int, List[int]] = {}
    for dialog in parents:
        chain, seen = [dialog], {dialog}
        while chain[0] in parents:
            parent = parents[chain[0]]
            if parent in seen:
                raise ValueError(f"--dialogs has a loop through page {parent}")
            seen.add(parent)
            chain.insert(0, parent)
        routes[dialog] = chain
    return routes, aliases


FRAME_JS = (f"const tfAuditFrame = () => document.getElementById({json.dumps(AUDIT_FRAME_ID)});")


FRAME_LOAD_TEMPLATE = r"""async () => {
  __FRAME_JS__
  const res = await fetch(__URL__, { credentials: 'same-origin', redirect: 'follow' });
  if (!res.ok) {
    return { error: 'HTTP ' + res.status + ' loading page', status: res.status, finalUrl: res.url,
             redirected: res.redirected, page: null };
  }
  let html = await res.text();
  const escAttr = v => String(v).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const decodeEntities = v => String(v)
    .replace(/&#x([0-9a-fA-F]+);/g, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(parseInt(d, 10)))
    .replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  // Mask HTML comments and <script> blocks with equal-length spaces so offsets match the original HTML.
  const masked = html.replace(/<!--[\s\S]*?-->|<script\b[^>]*>[\s\S]*?<\/script>/gi, m => ' '.repeat(m.length));
  // APEX pages carry <base href="/ords/">, relative to the page: make it absolute (srcdoc has no URL of its own).
  // A page without one gets the fetched URL as its base.
  const baseRe = /<base\b[^>]*?\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))/i;
  const bm = baseRe.exec(masked);
  if (bm) {
    const rawHref = bm[1] !== undefined ? bm[1] : (bm[2] !== undefined ? bm[2] : bm[3]);
    let absHref = res.url;
    try { absHref = new URL(decodeEntities(rawHref), res.url).href; } catch (e) {}
    const origTag = html.slice(bm.index, bm.index + bm[0].length);
    const attrRe = /(\bhref\s*=\s*)(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+)/i;
    const newTag = origTag.replace(attrRe, (_, prefix) => prefix + '"' + escAttr(absHref) + '"');
    html = html.slice(0, bm.index) + newTag + html.slice(bm.index + bm[0].length);
  } else {
    const base = '<base href="' + escAttr(res.url) + '">';
    const hm = /<head(?:\s[^>]*)?>/i.exec(masked);
    html = hm ? html.slice(0, hm.index + hm[0].length) + base + html.slice(hm.index + hm[0].length) : base + html;
  }
  let f = tfAuditFrame();
  if (!f) {
    f = document.createElement('iframe'); f.id = __FRAME_ID__;
    f.setAttribute('style', 'position:fixed;top:0;left:0;width:100vw;height:100vh;border:0;z-index:2147483646;background:#fff');
    document.body.appendChild(f);
  }
  f.style.width = '100vw';
  await new Promise(r => {
    let done = false, timer;
    const finish = () => { if (!done) { done = true; if (timer !== undefined) clearTimeout(timer); f.onload = null; r(); } };
    timer = setTimeout(finish, __WAIT__);
    f.onload = finish;
    f.srcdoc = html;
  });
  const until = Date.now() + __WAIT__;
  let page = null;
  while (Date.now() < until) {
    try {
      const w = f.contentWindow;
      if (w && w.apex && w.apex.env && w.document.readyState === 'complete') {
        page = w.apex.env.APP_PAGE_ID;
        break;
      }
    } catch (e) {}
    await new Promise(r => setTimeout(r, 250));
  }
  await new Promise(r => setTimeout(r, 1500));
  try {
    const w = f.contentWindow;
    if (w && w.apex && w.apex.env) page = w.apex.env.APP_PAGE_ID;
  } catch (e) {}
  return { status: res.status, finalUrl: res.url, redirected: res.redirected, page };
}"""


def frame_load_js(url: str, wait_ms: int = 8000) -> str:
    """Fetch `url` with the tab's own session and show it in the full-tab audit iframe (srcdoc).

    srcdoc is same-origin with the tab, so the page's scripts and cookies work, and X-Frame-Options does not apply.
    The page's own <base href> (APEX: "/ords/") is made absolute; a page without one gets the fetched URL.
    """
    return (FRAME_LOAD_TEMPLATE.replace("__FRAME_JS__", FRAME_JS).replace("__URL__", json.dumps(url))
            .replace("__FRAME_ID__", json.dumps(AUDIT_FRAME_ID)).replace("__WAIT__", str(int(wait_ms))))


def frame_run_js(source: str) -> str:
    """Run a page check (an arrow-function source) inside the audit iframe, in the frame's own realm."""
    return f"""async () => {{
  {FRAME_JS}
  const frame = tfAuditFrame();
  if (!frame) return {{ error: 'no audit frame' }};
  const check = frame.contentWindow.eval('(' + {json.dumps(source)} + ')');
  return await check();
}}"""


def frame_width_js(width: Optional[int], settle_ms: int = 800) -> str:
    """Set the audit iframe to `width` px (None = the full tab), so the page's media queries see that width."""
    value = "100vw" if width is None else f"{int(width)}px"
    return (f"async () => {{ {FRAME_JS} const f = tfAuditFrame(); if (!f) return {{ error: 'no audit frame' }};"
            f" f.style.width = {json.dumps(value)}; await new Promise(r => setTimeout(r, {settle_ms}));"
            " return { width: f.contentWindow.innerWidth }; }")


def frame_close_js() -> str:
    return f"() => {{ {FRAME_JS} const f = tfAuditFrame(); if (f) f.remove(); return true; }}"


def dialog_link_pattern(number: int) -> str:
    """A JS RegExp source that finds page `number` in a decoded link: pageId=N, p_page_id=N, f?p=APP:N (legacy URLs),
    or clear=N / clear=RP,N (friendly URLs) only when the link does not explicitly target a different page number."""
    n = int(number)
    explicit = rf"(?:[?&](?:pageId|p_page_id)=|f\?p=[^:&'\"]+:){n}(?!\d)"
    other_target = rf"(?:[?&](?:pageId|p_page_id)=(?!{n}(?!\d))\d+|f\?p=[^:&'\"]+:(?!{n}(?!\d))\d+)"
    other_path = rf"/(?!{n}(?=[?&#]|$))\d+(?=[?&#])"
    clear_match = rf"[?&]clear=(?:[\w$]*,)*{n}(?!\d)"
    return rf"{explicit}|^(?![\s\S]*(?:{other_target}|{other_path}))[\s\S]*{clear_match}"


DIALOG_CLICK_TEMPLATE = r"""async () => {
  __DIALOG_FRAME_JS__ __FRAME_JS__ __JS_UNESCAPE_HELPER__
  const open = tfDialogFrame(), frame = tfAuditFrame();
  const ctx = open ? open.contentWindow : (frame ? frame.contentWindow : window); const doc = ctx.document;
  const decode = v => decodeOnce(decodeOnce(String(v || '').split('\\u002F').join('/').split('\\u0026').join('&').replace(/&amp;/g, '&')));
  const byId = new RegExp(__BY_ID__);
  const byAlias = new RegExp('/' + __ALIAS_RE__ + '([?#\x27"]|$)', 'i');
  const hits = text => byId.test(text) || (__HAS_ALIAS__ && byAlias.test(text));
  const isUsable = el => {
    if (!el || el.disabled) return false;
    if (typeof el.getAttribute === 'function' && el.getAttribute('aria-disabled') === 'true') return false;
    if (typeof el.getBoundingClientRect === 'function') {
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) return false;
    } else if (el.offsetParent === null) {
      return false;
    }
    return true;
  };
  let target = Array.from(doc.querySelectorAll('a[href], button, [onclick], [data-link]')).find(e =>
    hits(decode([e.getAttribute('href'), e.getAttribute('onclick'), e.getAttribute('data-link')].filter(Boolean).join(' '))));
  let opener = null;
  if (!target) {
    // A button or dynamic action opens it from a script: apex.navigation.redirect('#action$a-dialog-open?...').
    // That call carries the dialog checksum; its trgEl names the element the visitor clicks.
    const redirectRe = /apex\.navigation\.redirect\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")/g;
    for (const s of doc.scripts) {
      for (const m of s.textContent.matchAll(redirectRe)) {
        const raw = unescapeJs(m[1] !== undefined ? m[1] : m[2]);
        const decoded = decode(raw);
        if (!hits(decoded)) continue;
        const trg = /[?&]trgEl=([^&]+)/.exec(decoded);
        let cand = null;
        if (trg) {
          const sel = trg[1];
          if (typeof doc.querySelector === 'function') {
            try { cand = doc.querySelector(sel); } catch (e) {}
          }
          if (!cand && typeof doc.getElementById === 'function') {
            cand = doc.getElementById(sel.replace(/^#/, ''));
          }
        }
        target = isUsable(cand) ? cand : null;
        opener = raw;
        break;
      }
      if (opener) break;
    }
  }
  if (!target && !opener) return { error: 'no link to dialog page __NUMBER__ on page ' + (ctx.apex && ctx.apex.env ? ctx.apex.env.APP_PAGE_ID : '?') };
  if (target) target.click(); else ctx.apex.navigation.redirect(opener);
  const until = Date.now() + __WAIT__;
  while (Date.now() < until) {
    await new Promise(r => setTimeout(r, 250));
    try {
      const w = tfDialogFrame() && tfDialogFrame().contentWindow;
      if (w && w.apex && w.apex.env && String(w.apex.env.APP_PAGE_ID) === '__NUMBER__' && w.document.readyState === 'complete') {
        await new Promise(r => setTimeout(r, 1500));
        return { opened: __NUMBER__, from: ctx.apex && ctx.apex.env ? ctx.apex.env.APP_PAGE_ID : null, by: target ? 'click' : 'opener' };
      }
    } catch (e) {}
  }
  return { error: 'dialog page __NUMBER__ did not open after the click' };
}"""


def dialog_click_js(number: int, alias: str, wait_ms: int = 8000) -> str:
    """Open dialog page `number` by a real click on what opens it.

    The link lives in the open dialog, else the audit iframe, else the tab: an element whose href/onclick names the
    page, or the trgEl of a script's apex.navigation.redirect('#action$a-dialog-open...') (a button). Both carry the
    dialogCs checksum only APEX adds. APEX opens the dialog in the top window (the tab), so that is where the wait looks.
    """
    return (DIALOG_CLICK_TEMPLATE.replace("__DIALOG_FRAME_JS__", DIALOG_FRAME_JS).replace("__FRAME_JS__", FRAME_JS)
            .replace("__JS_UNESCAPE_HELPER__", JS_UNESCAPE_HELPER)
            .replace("__BY_ID__", json.dumps(dialog_link_pattern(number)))
            .replace("__ALIAS_RE__", json.dumps(re.escape(alias))).replace("__HAS_ALIAS__", json.dumps(bool(alias)))
            .replace("__NUMBER__", str(int(number))).replace("__WAIT__", str(int(wait_ms))))


DIALOG_CLOSE_JS = (
    "() => { for (const d of Array.from(document.querySelectorAll('.ui-dialog')).reverse()) {"
    " const b = d.querySelector('.ui-dialog-titlebar-close');"
    " if (b) { try { b.click(); continue; } catch (e) {} }"
    " const c = d.querySelector('.ui-dialog-content');"
    " try { if (c && typeof apex !== 'undefined' && apex.jQuery) { apex.jQuery(c).dialog('close'); continue; } } catch (e) {}"
    " try { d.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', keyCode: 27, bubbles: true })); } catch (e) {}"
    " } return true; }"
)


def mark_audit_tab(client: BrowserClient, page_id: int) -> None:
    client.call_tool("evaluate_script", {"pageId": page_id,
                                         "function": f"() => {{ window.name = {json.dumps(AUDIT_TAB_NAME)}; return true; }}"})


def locate_audit_tab(client: BrowserClient, origin: str, current: int) -> int:
    """Find the audit tab again by its window name: tab indexes shift when a tab in front of it closes."""
    tabs = []
    for line in _text(client.call_tool("list_pages", {})).splitlines():
        match = re.match(r"^(\d+): .*?(https?://[^\s)]+)", line.strip())
        if match and match.group(2).startswith(origin):
            tabs.append(int(match.group(1)))
    for index in sorted(tabs, key=lambda i: i != current):
        try:
            name = _json_result(client.call_tool("evaluate_script", {"pageId": index, "function": "() => ({name: window.name})"}))
        except Exception:
            continue
        if name.get("name") == AUDIT_TAB_NAME:
            return index
    raise RuntimeError("The audit tab is gone (no tab named %s)" % AUDIT_TAB_NAME)


def inject_css_js(urls: List[str]) -> str:
    return """async () => {
      for (const url of %s) {
        await new Promise((resolve, reject) => {
          const link = document.createElement('link');
          link.rel = 'stylesheet';
          link.href = url;
          link.onload = resolve;
          link.onerror = () => reject(new Error('Failed to load stylesheet: ' + url));
          document.head.appendChild(link);
        });
      }
      return { loaded: true };
    }""" % json.dumps(urls)



BARE = "bare"   # the control: stock Iris with no theme package class


def theme_swap_js(theme: str, settle_ms: int = 2000) -> str:
    """Show one theme by swapping the html class (the same way the runtime does), then let the CSS settle.

    `bare` removes the package class entirely: the stock Universal Theme look, used as the control for findings.
    """
    suffix = "" if theme == BARE else f" + ' app-theme-{theme}'"
    return ("async () => { const orig = document.documentElement.dataset.tfOrig || document.documentElement.className;"
            " document.documentElement.dataset.tfOrig = orig;"
            " document.documentElement.className = orig.split(/\\s+/).filter(c => !c.startsWith('app-theme-')).join(' ')"
            + suffix + ";"
            f" await new Promise(r => setTimeout(r, {settle_ms})); return document.documentElement.className; }}")


def theme_restore_js() -> str:
    return ("() => { const orig = document.documentElement.dataset.tfOrig; if (orig) { document.documentElement.className = orig;"
            " delete document.documentElement.dataset.tfOrig; } return true; }")


def chart_theme_js(theme: str) -> str:
    """Choose a theme the way the runtime does (it stores the choice and reloads, so JET draws the charts in it)."""
    choice = "iris" if theme == BARE else theme   # the runtime's own name for stock Iris
    return f"() => {{ window.ApexThemeFactory.use({json.dumps(choice)}); return true; }}"


def stored_choice_js() -> str:
    return ("() => { try { return localStorage.getItem('apex.themeFactory.' + apex.env.APP_ID); } catch (e) { return null; } }")


def restore_choice_js(stored) -> str:
    key = "'apex.themeFactory.' + apex.env.APP_ID"
    if stored is None:
        return f"() => {{ try {{ localStorage.removeItem({key}); }} catch (e) {{}} return true; }}"
    return f"() => {{ try {{ localStorage.setItem({key}, {json.dumps(stored)}); }} catch (e) {{}} return true; }}"


def chart_contrast(client: BrowserClient, page_id: int, url: str, themes: List[str]) -> Dict:
    """Per theme: the runtime reloads the page in that theme, then the contrast audit runs on the drawn charts."""
    stored = _json_result(client.call_tool("evaluate_script", {"pageId": page_id, "function": stored_choice_js()}))
    result: Dict = {}
    browser = LiveBrowserMatrix(client, page_id)
    try:
        for theme in themes:
            client.call_tool("evaluate_script", {"pageId": page_id, "function": chart_theme_js(theme)})
            time.sleep(4.0)
            info = _json_result(client.call_tool("evaluate_script", {"pageId": page_id, "function": PAGE_INFO_JS}))
            audit = browser.evaluate(_contrast_function(), timeout=30000)
            result[theme] = {"failures": audit.get("failures"), "text": audit.get("textNodesScanned"),
                             "svg": audit.get("svgTextScanned"), "scanned": audit.get("scanned"),
                             "sample": audit.get("sample", [])[:4],
                             "themeAfterReload": info.get("themeClasses")}
    finally:
        client.call_tool("evaluate_script", {"pageId": page_id, "function": restore_choice_js(stored)})
        client.call_tool("navigate_page", {"pageId": page_id, "url": url})
        time.sleep(2.5)
    return result


def measure_contrast(browser, themes: List[str], wrap=_same, redirected_to: str = "", record: Optional[Dict] = None,
                     settle_s: float = REDIRECT_SETTLE_S) -> Dict:
    """Contrast per theme. After a redirect the page is measured again once it has settled: the later numbers are
    kept, and record["redirect"] keeps where it went and the first failure counts."""
    def once() -> Dict:
        result = {}
        try:
            for theme in themes:
                swapped = browser.call("evaluate_script", function=wrap(theme_swap_js(theme)))
                if isinstance(swapped, dict) and swapped.get("isError"):
                    raise RuntimeError(f"Failed to swap theme to {theme!r}: {_text(swapped)}")
                result[theme] = browser.evaluate(wrap(_contrast_function()), timeout=30000)
        finally:
            browser.call("evaluate_script", function=wrap(theme_restore_js()))
        return result

    contrast = once()
    if redirected_to:
        first = {theme: (value or {}).get("failures") for theme, value in contrast.items()}
        time.sleep(settle_s)
        contrast = once()
        if record is not None:
            record["redirect"] = {"to": redirected_to, "firstFailures": first, "settleSeconds": settle_s}
    return contrast


def contrast_with_nav_open(browser, themes: List[str], wrap, record: Dict, in_dialog: bool, redirected_to: str = "") -> Dict:
    """measure_contrast with a collapsed side nav opened for the scan, then put back before the layout checks.
    record["nav"] says whether it was opened and how many side-menu labels were then on screen."""
    if in_dialog:   # a dialog has no side nav of its own
        return measure_contrast(browser, themes, wrap, redirected_to=redirected_to, record=record)
    record["nav"] = browser.evaluate(wrap(NAV_OPEN_JS)) or {}
    try:
        return measure_contrast(browser, themes, wrap, redirected_to=redirected_to, record=record)
    finally:
        if record["nav"].get("opened"):
            browser.evaluate(wrap(NAV_RESTORE_JS))


def measure_theme_layouts(browser, themes, width, in_frame, wrap=_same, in_dialog=False):
    def run(source):
        source = wrap(source)
        return browser.call("evaluate_script", function=phone_run_js(source) if in_frame else source)

    layouts = {}
    try:
        for theme in themes:
            run(theme_swap_js(theme))
            layout = _json_result(run(OVERFLOW_JS))
            expected = [] if theme == BARE else [f"app-theme-{theme}"]
            # A dialog is narrower than the page that holds it, so only its theme is checked there.
            if (not in_dialog and layout["width"] != width) or layout["themes"] != expected:
                raise ValueError(f"Expected {theme} at {width}px, measured {layout}")
            layouts[theme] = layout
    finally:
        run(theme_restore_js())
    return layouts


def audit_page(client: BrowserClient, page_id: int, url: str, host: str, themes: List[str],
               css_urls: List[str], widths: List[int], shots: Optional[Path] = None, label: str = "",
               chart_reload_themes: Optional[List[str]] = None, require_grid_toolbar: bool = False,
               route: Optional[List[Dict]] = None) -> Dict:
    """Audit one page. With `route` (a dialog page), `url` is the normal page that opens it and `route` lists the
    dialog pages to open from there, each {"page": N, "alias": a}; every check then runs inside the last dialog."""
    browser = LiveBrowserMatrix(client, page_id)
    browser.host = host
    browser.row_started_ms = time.time() * 1000
    client.call_tool("navigate_page", {"pageId": page_id, "url": url})
    time.sleep(2.5)
    number = route[-1]["page"] if route else int(url.rsplit("/", 1)[-1])
    wrap = dialog_run_js if route else _same

    dialog_src = ""

    record: Dict = {"page": number, "url": url}
    if route:
        record["openedFrom"] = int(url.rsplit("/", 1)[-1])
        record["route"] = [step["page"] for step in route]
        for step in route:
            opened = browser.evaluate(dialog_open_js(step["page"], step["alias"], submit=step.get("submit", "")),
                                      timeout=30000)
            if not isinstance(opened, dict) or opened.get("error"):
                raise RuntimeError(f"Opening dialog page {step['page']}: {opened}")
        # APEX opens a dialog in the topmost APEX window, so a phone frame cannot hold one. The open dialog's own URL
        # carries its dialog checksum: loaded into the phone frame it renders the dialog content at phone width.
        dialog_src = browser.evaluate(DIALOG_SRC_JS).get("src") or ""
        if not dialog_src:
            raise RuntimeError(f"Dialog page {number} opened without a frame URL")
    if css_urls:
        browser.evaluate(wrap(inject_css_js(css_urls)), timeout=30000)
        time.sleep(0.5)
    record.update(_json_result(client.call_tool("evaluate_script", {"pageId": page_id, "function": wrap(PAGE_INFO_JS)})))
    if require_grid_toolbar:
        record["gridToolbar"] = check_grid_toolbar(client, page_id)
    final = "" if route else (browser.evaluate("() => ({href: location.href})") or {}).get("href", "")
    record["contrast"] = contrast_with_nav_open(browser, themes, wrap, record, bool(route),
                                               redirected_to=final if path_changed(url, final) else "")
    record["console"] = browser.console_errors()
    record["failed"] = browser.failed_requests(app_only=True)
    seen_console = set(record["console"])
    seen_failed = set(record["failed"])
    for width in widths:
        if width >= DESKTOP_MIN_WIDTH:
            client.call_tool("emulate", {"pageId": page_id, "viewport": f"{width}x900x1"})
            viewport = browser.evaluate(OVERFLOW_JS)
            if viewport["width"] == width:
                if route:
                    viewport = browser.evaluate(wrap(OVERFLOW_JS))
                record[f"overflow_{width}"] = viewport
                viewport["byTheme"] = measure_theme_layouts(browser, themes, width, False, wrap, bool(route))
                if require_grid_toolbar:
                    record[f"gridToolbar_{width}"] = check_grid_toolbar(client, page_id)
                if shots is not None:
                    record[f"screenshot_{width}"] = save_screenshot(
                        client, page_id, shots / f"{label}-p{number}-{width}.png")
                continue
        # A frame also covers desktop requests wider than the host display.
        browser.row_started_ms = time.time() * 1000
        record[f"overflow_{width}"] = browser.evaluate(phone_open_js(width, url=dialog_src), timeout=30000)
        try:
            if css_urls:
                browser.evaluate(phone_run_js(inject_css_js(css_urls)), timeout=30000)
            record[f"overflow_{width}"]["byTheme"] = measure_theme_layouts(browser, themes, width, True)
            if require_grid_toolbar:
                record[f"gridToolbar_{width}"] = check_grid_toolbar(client, page_id, phone=True)
            if shots is not None:
                record[f"screenshot_{width}"] = save_screenshot(
                    client, page_id, shots / f"{label}-p{number}-{width}.png")
        finally:
            client.call_tool("evaluate_script", {"pageId": page_id, "function": PHONE_CLOSE_JS})
        for key, lines, seen in (("console", browser.console_errors(), seen_console),
                                 ("failed", browser.failed_requests(app_only=True), seen_failed)):
            for line in lines:
                if route and "prior to initialization" in line:
                    continue   # the dialog's content asks its (absent) jQuery UI dialog to resize: a frame artifact
                if client.backend.key == "firefox" or line not in seen:
                    record[key].append(f"frame {width}px: {line}")
                    seen.add(line)
    if record.get("svgText") and chart_reload_themes and not route:   # a reload would close the dialog
        record["chartContrast"] = chart_contrast(client, page_id, url, chart_reload_themes)
    return record


def audit_page_attached(client: BrowserClient, page_id: int, url: str, host: str, themes: List[str],
                        css_urls: List[str], widths: List[int], route: Optional[List[Dict]] = None) -> Dict:
    """Audit one page inside the signed-in tab (--attach): fetched into the audit iframe, never navigated to.

    With `route`, `url` is the normal page and each dialog in `route` is opened by a click on its link; the checks
    then run in the last dialog, at its own width.
    """
    browser = LiveBrowserMatrix(client, page_id)
    browser.host = host
    browser.row_started_ms = time.time() * 1000
    loaded = browser.evaluate(frame_load_js(url), timeout=30000)
    if not isinstance(loaded, dict) or loaded.get("error") or not loaded.get("page"):
        raise RuntimeError(f"Loading {url} into the audit frame: {loaded}")
    landed = int(loaded["page"])
    requested = requested_page(url)
    if requested is not None and landed != requested:
        # A redirect to login, home or an error page: those numbers must not be recorded as this page's.
        raise RuntimeError(f"{url} landed on page {landed}, not {requested} (redirected to {loaded.get('finalUrl')})")
    number = route[-1]["page"] if route else landed
    record: Dict = {"page": number, "url": url, "status": loaded.get("status"), "attached": True}
    wrap = frame_run_js
    try:
        if route:
            record["openedFrom"] = int(loaded["page"])
            record["route"] = [step["page"] for step in route]
            for step in route:
                opened = browser.evaluate(dialog_click_js(step["page"], step["alias"]), timeout=30000)
                if not isinstance(opened, dict) or opened.get("error"):
                    raise RuntimeError(f"Opening dialog page {step['page']}: {opened}")
            wrap = dialog_run_js
        if css_urls:
            browser.evaluate(wrap(inject_css_js(css_urls)), timeout=30000)
        record.update(browser.evaluate(wrap(PAGE_INFO_JS)))
        redirected = "" if route else (loaded.get("finalUrl") if loaded.get("redirected")
                                       and path_changed(url, loaded.get("finalUrl", "")) else "")
        record["contrast"] = contrast_with_nav_open(browser, themes, wrap, record, bool(route), redirected_to=redirected)
        if route:
            layouts = {}
            try:
                for theme in themes:
                    swapped = browser.call("evaluate_script", function=wrap(theme_swap_js(theme)))
                    if isinstance(swapped, dict) and swapped.get("isError"):
                        raise RuntimeError(f"Failed to swap theme to {theme!r}: {_text(swapped)}")
                    layout = browser.evaluate(wrap(OVERFLOW_JS))
                    expected = [] if theme == BARE else [f"app-theme-{theme}"]
                    if layout.get("themes") != expected:
                        raise ValueError(f"Expected {theme} in dialog, measured {layout}")
                    layouts[theme] = layout
            finally:
                browser.call("evaluate_script", function=wrap(theme_restore_js()))
            dialog_overflow = dict(browser.evaluate(wrap(OVERFLOW_JS)) or {})
            dialog_overflow["byTheme"] = layouts
            record["overflow_dialog"] = dialog_overflow
        else:
            for width in widths:
                applied = browser.evaluate(frame_width_js(width))
                layouts = {}
                try:
                    for theme in themes:
                        swapped = browser.call("evaluate_script", function=wrap(theme_swap_js(theme)))
                        if isinstance(swapped, dict) and swapped.get("isError"):
                            raise RuntimeError(f"Failed to swap theme to {theme!r}: {_text(swapped)}")
                        layout = browser.evaluate(wrap(OVERFLOW_JS))
                        expected = [] if theme == BARE else [f"app-theme-{theme}"]
                        if layout.get("width") != width or layout.get("themes") != expected:
                            raise ValueError(f"Expected {theme} at {width}px, measured {layout}")
                        layouts[theme] = layout
                finally:
                    browser.call("evaluate_script", function=wrap(theme_restore_js()))
                record[f"overflow_{width}"] = {"width": (applied or {}).get("width"), "byTheme": layouts}
            browser.evaluate(frame_width_js(None))
    finally:
        if route:
            browser.call("evaluate_script", function=DIALOG_CLOSE_JS)
    record["console"] = browser.console_errors()
    record["failed"] = browser.failed_requests(app_only=True)
    return record


def find_signed_in_tab(client: BrowserClient, origin: str, wanted: Optional[int] = None) -> int:
    """The tab to attach to: `wanted`, or the first tab on the app's origin that has a running APEX session."""
    tabs = []
    for line in _text(client.call_tool("list_pages", {})).splitlines():
        match = re.match(r"^(\d+): .*?(https?://[^\s)]+)", line.strip())
        if match and "{0.scheme}://{0.netloc}".format(urlsplit(match.group(2))) == origin:
            tabs.append(int(match.group(1)))
    for index in ([wanted] if wanted is not None else tabs):
        try:
            env = _json_result(client.call_tool("evaluate_script", {"pageId": index, "function": SESSION_JS}))
        except Exception:
            continue
        if env.get("session"):
            return index
    raise RuntimeError(f"No signed-in tab on {origin}: sign in to the app in the browser first"
                       + (f" (tab {wanted} has no APEX session)" if wanted is not None else ""))


SESSION_JS = ("() => ({ session: (typeof apex !== 'undefined' && apex.env) ? apex.env.APP_SESSION : null,"
              " app: (typeof apex !== 'undefined' && apex.env) ? apex.env.APP_ID : null })")


def requested_page(url: str) -> Optional[int]:
    """The page number in a .../<number>[?...] URL; None for an alias URL, whose number is not known here."""
    last = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
    return int(last) if last.isdigit() else None


def with_session(url: str, session: str) -> str:
    return f"{url}{'&' if '?' in url else '?'}session={session}" if session else url


def save_screenshot(client: BrowserClient, page_id: int, path: Path, full_page: bool = True) -> str:
    """Write the page's screenshot (PNG, from the browser) to `path`; returns the path or a note on failure."""
    result = client.call_tool("take_screenshot", {"pageId": page_id, "fullPage": full_page})
    for block in result.get("content", []):
        if isinstance(block, dict) and block.get("type") == "image" and block.get("data"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(block["data"]))
            return str(path)
    return "no image in the browser reply"


CSS_SERVER_CODE = """
import functools, http.server, sys
class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Fonts referenced by an injected stylesheet are cross-origin: Firefox refuses them without CORS.
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()
    def log_message(self, *args):
        pass
port, directory = int(sys.argv[1]), sys.argv[2]
http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=directory)).serve_forever()
"""


def start_css_server(port: int = CSS_SERVER_PORT) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-c", CSS_SERVER_CODE, str(port), str(THEME_CSS_DIR)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", required=True, help="APEX version label written into each record, e.g. 26.2")
    parser.add_argument("--base", required=True, help="app base URL, e.g. http://localhost:8181/ords/r/demo/ut")
    parser.add_argument("--themes", default="velvet-signal,solarized-dark,linen")
    parser.add_argument("--pages", default="", help="comma list of page numbers; default every page of the app")
    parser.add_argument("--widths", default="375", help="phone widths for the overflow check")
    parser.add_argument("--inject-css", action="store_true", help="load this checkout's theme CSS into each page")
    parser.add_argument("--css-port", type=int, default=CSS_SERVER_PORT, help="port for --inject-css; audits running side by side need their own")
    parser.add_argument("--app-dir", default=str(ROOT / "applications/ut"))
    parser.add_argument("--out", required=True)
    parser.add_argument("--resume", action="store_true", help="skip pages already recorded in --out and append")
    parser.add_argument("--screenshots", default="", help="directory for a full-page PNG per page and width")
    parser.add_argument("--chart-reload", action="store_true",
                        help="on pages that draw SVG charts, also check each theme after a reload (JET paints once)")
    parser.add_argument("--attach", action="store_true",
                        help="audit in the tab where you are signed in (another server); the tab is never navigated")
    parser.add_argument("--tab", type=int, default=None, help="with --attach: the tab index (default: first signed-in tab)")
    parser.add_argument("--dialogs", default="",
                        help="dialog pages as DIALOG[=alias]:PARENT,... (default: read from the --app-dir export)")
    args = parser.parse_args(argv)
    if args.attach and (args.chart_reload or args.screenshots):
        parser.error("--attach cannot use --chart-reload (it stores a theme choice and reloads) or --screenshots")
    if args.attach:
        return main_attached(args)

    themes = [t for t in args.themes.split(",") if t]
    pages = [int(p) for p in args.pages.split(",") if p] or page_ids(Path(args.app_dir) / "pages")
    if not pages:
        print("No pages found to audit.", flush=True)
        return 1
    widths = [int(w) for w in args.widths.split(",") if w]
    host = urlsplit(args.base).netloc
    css_urls = [f"http://127.0.0.1:{args.css_port}/{t}/theme.css" for t in themes if t != BARE] if args.inject_css else []
    server = None
    client = None
    page_id = None
    audit_failed = False
    check_grid = (Path(args.app_dir) / "pages/p01410-interactive-grid.apx").is_file()
    sources = page_sources(Path(args.app_dir) / "pages")
    routes = dialog_routes(sources)
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(args.base))
    try:
        client = BrowserClient()
        server = start_css_server(args.css_port) if args.inject_css else None
        time.sleep(1.0 if server else 0)
        opened = client.call_tool("new_page", {"url": f"{args.base}/{pages[0]}", "background": True})
        selected = re.findall(r"^(\d+): .*\[selected\]$", _text(opened), re.MULTILINE)
        if len(selected) != 1:
            raise RuntimeError("Browser did not identify the newly opened audit tab")
        page_id = int(selected[0])
        mark_audit_tab(client, page_id)
        done = set()
        if args.resume and Path(args.out).exists():
            with open(args.out, encoding="utf-8") as recorded:
                for line in recorded:
                    if line.strip():
                        item = json.loads(line)
                        if check_grid and item["url"] == f"{args.base}/1410":
                            if not item.get("gridToolbar") or any(
                                not item.get(f"gridToolbar_{w}") for w in widths
                            ):
                                continue
                        if "error" not in item and all(
                            set(themes) <= item.get(f"overflow_{w}", {}).get("byTheme", {}).keys() for w in widths
                        ):
                            done.add(item["url"])
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "a" if args.resume else "w", encoding="utf-8") as out:
            for number in pages:
                url = f"{args.base}/{number}"
                if url in done:
                    continue
                route = None
                if sources.get(number, {}).get("dialog"):
                    chain = routes.get(number)
                    if not chain:
                        record = {"page": number, "url": url, "version": args.label,
                                  "skipped": "dialog page with no normal page linking to it"}
                        out.write(json.dumps(record, ensure_ascii=False) + "\n")
                        out.flush()
                        print(f"{args.label} page {number}: SKIPPED {record['skipped']}", flush=True)
                        continue
                    route = [{"page": n, "alias": sources[n]["alias"],
                              "submit": sources[prev]["submits"].get(n, "")}
                             for prev, n in zip(chain, chain[1:], strict=False)]
                    page_url = f"{args.base}/{chain[0]}"
                else:
                    page_url = url
                record = None
                for attempt in (1, 2):
                    try:
                        page_id = locate_audit_tab(client, origin, page_id)
                        record = audit_page(client, page_id, page_url, host, themes, css_urls, widths,
                                            Path(args.screenshots) if args.screenshots else None, args.label,
                                            themes if args.chart_reload else None,
                                            require_grid_toolbar=check_grid and number == 1410, route=route)
                        record["url"] = url
                        break
                    except Exception as exc:  # one broken page must not stop the audit; record it and go on
                        record = {"page": number, "url": url, "error": f"attempt {attempt}: {str(exc)[:300]}"}
                        time.sleep(3)
                record["version"] = args.label
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                if "error" in record:
                    audit_failed = True
                    print(f"{args.label} page {number}: ERROR {record['error'][:120]}", flush=True)
                    continue
                via = f" (opened from {record['openedFrom']})" if record.get("openedFrom") else ""
                overflow = {w: [t for t, layout in record[f"overflow_{w}"]["byTheme"].items()
                                if layout["overflow"]] for w in widths}
                print(f"{args.label} page {number}{via}: contrast={ {t: v.get('failures') for t, v in record['contrast'].items()} } "
                      f"console={len(record['console'])} failed={len(record['failed'])} "
                      f"overflow={overflow}", flush=True)
    finally:
        if page_id is not None and client is not None:
            try:
                client.call_tool("close_page", {"pageId": page_id})
            except Exception:
                pass
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except Exception:
                server.kill()
    return int(audit_failed)


def main_attached(args) -> int:
    """--attach: every page through the signed-in tab's own session, in an iframe that is removed at the end."""
    themes = [t for t in args.themes.split(",") if t]
    pages_dir = Path(args.app_dir) / "pages"
    sources = page_sources(pages_dir) if pages_dir.is_dir() else {}
    if args.dialogs:   # given by hand: the export (if any) is not this app's, so take no dialog flags from it
        routes, aliases = parse_dialogs(args.dialogs)
        sources = {}
    else:
        routes, aliases = dialog_routes(sources), {}
    pages = [int(p) for p in args.pages.split(",") if p] or (page_ids(pages_dir) if pages_dir.is_dir() else [])
    if not pages:
        print("No pages to audit: give --pages (and --dialogs) for an app without a local export.", flush=True)
        return 1
    widths = [int(w) for w in args.widths.split(",") if w]
    host = urlsplit(args.base).netloc
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(args.base))
    css_urls = [f"http://127.0.0.1:{args.css_port}/{t}/theme.css" for t in themes if t != BARE] if args.inject_css else []
    client = BrowserClient()
    server = None
    page_id = None
    audit_failed = False
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    try:
        page_id = find_signed_in_tab(client, origin, args.tab)
        session = (_json_result(client.call_tool("evaluate_script", {"pageId": page_id, "function": SESSION_JS})) or {}).get("session")
        server = start_css_server(args.css_port) if args.inject_css else None
        with open(args.out, "w", encoding="utf-8") as out:
            for number in pages:
                url = f"{args.base}/{number}"
                chain = routes.get(number)
                route = None
                if chain:
                    route = [{"page": n, "alias": aliases.get(n) or sources.get(n, {}).get("alias", "")} for n in chain[1:]]
                    page_url = f"{args.base}/{chain[0]}"
                elif sources.get(number, {}).get("dialog"):
                    record = {"page": number, "url": url, "version": args.label,
                              "skipped": "dialog page with no normal page linking to it"}
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    print(f"{args.label} page {number}: SKIPPED {record['skipped']}", flush=True)
                    continue
                else:
                    page_url = url
                try:
                    record = audit_page_attached(client, page_id, with_session(page_url, session), host, themes,
                                                 css_urls, widths, route=route)
                    record["url"] = url
                except Exception as exc:  # one broken page must not stop the audit
                    record = {"page": number, "url": url, "error": str(exc)[:300]}
                record["version"] = args.label
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                if "error" in record:
                    audit_failed = True
                    print(f"{args.label} page {number}: ERROR {record['error'][:120]}", flush=True)
                    continue
                via = f" (opened from {record['openedFrom']})" if record.get("openedFrom") else ""
                again = " remeasured after redirect" if record.get("redirect") else ""
                print(f"{args.label} page {number}{via}: contrast={ {t: v.get('failures') for t, v in record['contrast'].items()} }"
                      f"{again} console={len(record['console'])} failed={len(record['failed'])}", flush=True)
    finally:
        if page_id is not None:
            try:
                client.call_tool("evaluate_script", {"pageId": page_id, "function": DIALOG_CLOSE_JS})
                client.call_tool("evaluate_script", {"pageId": page_id, "function": frame_close_js()})
            except Exception:
                pass
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except Exception:
                server.kill()
    return int(audit_failed)


if __name__ == "__main__":
    sys.exit(main())
