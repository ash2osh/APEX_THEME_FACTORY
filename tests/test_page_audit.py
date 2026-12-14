import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.browser_check import _contrast_function
from tools.page_audit import (
    dialog_click_js, dialog_open_js, dialog_routes, dialog_run_js, frame_load_js, frame_run_js, frame_width_js,
    NAV_OPEN_JS, NAV_RESTORE_JS, contrast_with_nav_open, main, measure_contrast, page_sources, parse_dialogs, path_changed, requested_page, with_session,
)

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "applications/ut/pages"


def _page(number, alias, mode=None, targets=()):
    lines = [f"page {number} (", f"    alias: {alias}"]
    if mode:
        lines.append(f"    pageMode: {mode}")
    for target in targets:
        lines += ["    target: {", f"        page: {target}", "    }"]
    return "\n".join(lines + [")"]) + "\n"


class DialogRouteTests(unittest.TestCase):
    def routes_for(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                (Path(tmp) / name).write_text(text, encoding="utf-8")
            return dialog_routes(page_sources(Path(tmp)))

    def test_dialog_opens_from_the_lowest_normal_parent(self):
        routes = self.routes_for({
            "p00020-b.apx": _page(20, "B", targets=[30]),
            "p00010-a.apx": _page(10, "A", targets=[30]),
            "p00030-d.apx": _page(30, "D", mode="modalDialog"),
        })
        self.assertEqual(routes, {30: [10, 30]})

    def test_dialog_reached_only_through_another_dialog_follows_the_chain(self):
        routes = self.routes_for({
            "p00010-a.apx": _page(10, "A", targets=[20]),
            "p00020-s1.apx": _page(20, "S1", mode="modalDialog", targets=[30]),
            "p00030-s2.apx": _page(30, "S2", mode="modalDialog", targets=[20, 40]),
            "p00040-s3.apx": _page(40, "S3", mode="drawer", targets=[30]),
        })
        self.assertEqual(routes, {20: [10, 20], 30: [10, 20, 30], 40: [10, 20, 30, 40]})

    def test_unlinked_dialog_and_global_page_have_no_route(self):
        routes = self.routes_for({
            "p00000-global.apx": _page(0, "GLOBAL", targets=[30]),
            "p00030-d.apx": _page(30, "D", mode="modalDialog"),
        })
        self.assertEqual(routes, {})

    def test_branch_after_a_button_is_a_submit_step(self):
        text = "\n".join([
            "page 20 (", "    alias: S1", "    pageMode: modalDialog", "",
            "    button next (", "        buttonName: NEXT", "        label: Next", "    )", "",
            "    branch (", "        behavior {", "            target: {", "                page: 30", "            }",
            "        }", "        serverSideCondition {", "            whenButtonPressed: @next", "        }", "    )",
            ")", ""])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "p00020-s1.apx").write_text(text, encoding="utf-8")
            self.assertEqual(page_sources(Path(tmp))[20]["submits"], {30: "NEXT"})

    def test_app_102_wizard_steps_submit_with_next(self):
        sources = page_sources(PAGES)
        self.assertEqual(sources[1920]["submits"].get(1921), "NEXT")
        self.assertEqual(sources[1921]["submits"].get(1922), "NEXT")

    def test_app_102_dialog_pages_all_have_a_route(self):
        sources = page_sources(PAGES)
        routes = dialog_routes(sources)
        dialogs = sorted(n for n, info in sources.items() if info["dialog"])
        self.assertTrue(dialogs)
        self.assertEqual(sorted(routes), dialogs)
        for number, chain in routes.items():
            self.assertFalse(sources[chain[0]]["dialog"], f"{number} must start from a normal page: {chain}")
            self.assertEqual(chain[-1], number)
        self.assertEqual(routes[1111], [1100, 1111])
        self.assertEqual(routes[1922], [1208, 1920, 1921, 1922])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class DialogScriptTests(unittest.TestCase):
    OPENER = ("apex.navigation.redirect('#action$a-dialog-open?url=\\u00252Fords\\u00252Fr\\u00252Fdemo\\u00252Fut"
              "\\u00252Fmodal-dialog-demo\\u00253Fclear\\u00253DRP\\u0026appId=102\\u0026pageId=1912"
              "\\u0026tmpl=modal-dialog');")

    def run_node(self, script):
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def fake_page_script(self, opener_js, wanted, alias, alias_href=""):
        return f"""
const redirected = [];
const frameWin = {{ apex: {{ env: {{ APP_PAGE_ID: '{wanted}' }} }}, document: {{ readyState: 'complete' }} }};
let opened = false;
global.window = {{ apex: {{ env: {{ APP_PAGE_ID: '1910' }}, navigation: {{ redirect: v => {{ redirected.push(v); opened = true; }} }} }} }};
window.document = {{
  scripts: [{{ textContent: {json.dumps(opener_js)} }}],
  querySelectorAll: sel => sel === '[href]'
    ? ({json.dumps(alias_href)} ? [{{ getAttribute: () => {json.dumps(alias_href)} }}] : [])
    : (opened ? [{{ offsetParent: {{}}, contentWindow: frameWin }}] : [])
}};
global.document = window.document;
global.setTimeout = (fn) => fn();
const f = {dialog_open_js(wanted, alias, wait_ms=2000)};
f().then(r => console.log(JSON.stringify({{ r, redirected }})));
"""

    def test_opener_is_found_by_page_id_and_decoded(self):
        out = self.run_node(self.fake_page_script(self.OPENER, 1912, "modal-dialog-demo"))
        self.assertEqual(out["r"]["opened"], 1912)
        self.assertEqual(len(out["redirected"]), 1)
        self.assertTrue(out["redirected"][0].startswith("#action$a-dialog-open?url=%2Fords"))
        self.assertIn("&pageId=1912&", out["redirected"][0])

    def test_link_to_another_page_is_not_used(self):
        out = self.run_node(self.fake_page_script(self.OPENER, 1913, "modal-dialog-demo-fixed-size"))
        self.assertIn("no link to page 1913", out["r"]["error"])
        self.assertEqual(out["redirected"], [])

    def test_alias_link_inside_a_dialog_is_used(self):
        out = self.run_node(self.fake_page_script("", 1921, "step-2", alias_href="/ords/r/demo/ut/step-2?session=1"))
        self.assertEqual(out["r"]["opened"], 1921)
        self.assertEqual(out["redirected"], ["/ords/r/demo/ut/step-2?session=1"])

    def test_dialog_run_wraps_a_check_for_the_frame_realm(self):
        script = f"""
const frameWin = {{ eval: src => eval(src) }};
global.document = {{ querySelectorAll: () => [{{ offsetParent: {{}}, contentWindow: frameWin }}] }};
const f = {dialog_run_js("() => ({ ran: 'inside' })")};
f().then(r => console.log(JSON.stringify(r)));
"""
        self.assertEqual(self.run_node(script), {"ran": "inside"})


class AttachModeTests(unittest.TestCase):
    """--attach: a consumer app on another server, audited in the tab where the user is signed in."""

    def test_dialogs_by_hand(self):
        routes, aliases = parse_dialogs("21=Edit-Order:20,22:21")
        self.assertEqual(routes, {21: [20, 21], 22: [20, 21, 22]})
        self.assertEqual(aliases, {21: "edit-order"})
        with self.assertRaises(ValueError):
            parse_dialogs("21-20")
        with self.assertRaises(ValueError):
            parse_dialogs("21:22,22:21")

    def test_redirect_is_a_change_of_path_not_of_query(self):
        self.assertFalse(path_changed("https://h/ords/r/w/app/10", "https://h/ords/r/w/app/10?session=5"))
        self.assertTrue(path_changed("https://h/ords/r/w/app/10", "https://h/ords/r/w/app/home?session=5"))
        self.assertFalse(path_changed("https://h/ords/r/w/app/10", ""))

    def test_session_is_carried_on_the_url(self):
        self.assertEqual(with_session("https://h/a/10", "123"), "https://h/a/10?session=123")
        self.assertEqual(with_session("https://h/a/10?x=1", "123"), "https://h/a/10?x=1&session=123")
        self.assertEqual(with_session("https://h/a/10", None), "https://h/a/10")

    def test_page_is_fetched_with_the_session_into_a_srcdoc_frame(self):
        js = frame_load_js("https://h/a/10?session=1")
        for needed in ("fetch(", "credentials: 'same-origin'", "srcdoc", "<base href=", "res.redirected"):
            self.assertIn(needed, js)
        self.assertNotIn("location.href =", js)   # the signed-in tab itself is never navigated
        self.assertIn("'375px'".replace("'", '"'), frame_width_js(375))

    def test_frame_run_executes_in_the_frame_realm(self):
        script = f"""
const frameWin = {{ eval: src => eval(src) }};
global.document = {{ getElementById: () => ({{ contentWindow: frameWin }}) }};
const f = {frame_run_js("() => ({ ran: 'frame' })")};
f().then(r => console.log(JSON.stringify(r)));
"""
        self.assertEqual(DialogScriptTests.run_node(self, script), {"ran": "frame"})

    def click_script(self, href, wanted, alias, scripts="[]"):
        return f"""
const clicked = [];
const dialogWin = {{ apex: {{ env: {{ APP_PAGE_ID: '{wanted}' }} }}, document: {{ readyState: 'complete' }} }};
let opened = false;
const link = {{ getAttribute: n => n === 'href' ? {json.dumps(href)} : null, click: () => {{ clicked.push(true); opened = true; }} }};
const frameDoc = {{ querySelectorAll: () => [link], scripts: SCRIPTS, getElementById: id => id === 'B42' ? link : null }};
const frameWin = {{ apex: {{ env: {{ APP_PAGE_ID: '20' }} }}, document: frameDoc }};
global.window = {{}};
global.document = {{
  getElementById: () => ({{ contentWindow: frameWin }}),
  querySelectorAll: sel => (sel.includes('ui-dialog') && opened) ? [{{ offsetParent: {{}}, contentWindow: dialogWin }}] : []
}};
global.setTimeout = (fn) => fn();
const f = {dialog_click_js(wanted, alias, wait_ms=2000)};
f().then(r => console.log(JSON.stringify({{ r, clicked: clicked.length }})));
""".replace("SCRIPTS", scripts)

    def test_dialog_opens_by_a_click_on_its_link(self):
        href = ("javascript:apex.navigation.dialog('\\u002Fords\\u002Fr\\u002Fw\\u002Fapp\\u002Fedit-order"
                "?session=1\\u0026dialogCs=abc',{title:'Edit'},'t-Dialog-page--standard',$('#R1'));")
        out = DialogScriptTests.run_node(self, self.click_script(href, 21, "edit-order"))
        self.assertEqual(out, {"r": {"opened": 21, "from": "20", "by": "click"}, "clicked": 1})

    def test_no_matching_link_is_reported_not_clicked(self):
        out = DialogScriptTests.run_node(self, self.click_script("/ords/r/w/app/other", 21, "edit-order"))
        self.assertIn("no link to dialog page 21", out["r"]["error"])
        self.assertEqual(out["clicked"], 0)

    def test_dialog_opens_from_legacy_and_friendly_links_without_an_alias(self):
        # A hand-given --dialogs 21:20 has no alias: the page number must be found in real link shapes.
        for href in ("f?p=100:21:777::NO::P21_ID:5",
                     "/ords/r/w/app/edit-order?p21_id=5&amp;clear=21&amp;session=1",
                     "javascript:apex.navigation.dialog('\\u002Fords\\u002Fr\\u002Fw\\u002Fapp\\u002Fedit"
                     "?clear=RP,21\\u0026session=1\\u0026dialogCs=x');"):
            with self.subTest(href=href[:40]):
                out = DialogScriptTests.run_node(self, self.click_script(href, 21, ""))
                self.assertEqual(out, {"r": {"opened": 21, "from": "20", "by": "click"}, "clicked": 1})
        for href in ("f?p=100:210:777", "/ords/r/w/app/x?clear=211"):
            with self.subTest(href=href):
                out = DialogScriptTests.run_node(self, self.click_script(href, 21, ""))
                self.assertEqual(out["clicked"], 0)

    def test_dialog_opened_from_a_script_clicks_its_trigger_element(self):
        # Page 1910 of app 102: a button opens 1912 through apex.navigation.redirect('#action$a-dialog-open?...').
        opener = ("apex.navigation.redirect('#action$a-dialog-open?url=\\u00252Fords\\u00252Fr\\u00252Fdemo"
                  "\\u00252Fut\\u00252Fmodal-dialog-demo\\u00253Fclear\\u00253DRP\\u0026appId=102"
                  "\\u0026pageId=21\\u0026trgEl=\\u002523B42');")
        out = DialogScriptTests.run_node(self, self.click_script("#", 21, "", scripts=json.dumps([{"textContent": opener}])))
        self.assertEqual(out, {"r": {"opened": 21, "from": "20", "by": "click"}, "clicked": 1})

    def test_requested_page_number(self):
        self.assertEqual(requested_page("https://h/ords/r/w/app/21?session=1"), 21)
        self.assertIsNone(requested_page("https://h/ords/r/w/app/home?session=1"))

    def test_no_signed_in_tab_leaves_no_css_server_running(self):
        from unittest import mock
        import tools.page_audit as audit
        with mock.patch.object(audit, "BrowserClient"), \
                mock.patch.object(audit, "find_signed_in_tab", side_effect=RuntimeError("no tab")), \
                mock.patch.object(audit, "start_css_server") as server, tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                main(["--attach", "--label", "t", "--base", "https://h/ords/r/w/app", "--pages", "1",
                      "--inject-css", "--out", str(Path(folder) / "o.jsonl")])
        server.assert_not_called()

    def test_attached_page_that_lands_elsewhere_is_an_error(self):
        from unittest import mock
        import tools.page_audit as audit

        class Browser:
            host = row_started_ms = None
            def __init__(self, *_):
                pass
            def evaluate(self, function, timeout=None):
                return {"status": 200, "finalUrl": "https://h/ords/r/w/app/login", "redirected": True, "page": "9999"}
        with mock.patch.object(audit, "LiveBrowserMatrix", Browser):
            with self.assertRaisesRegex(RuntimeError, "landed on page 9999, not 21"):
                audit.audit_page_attached(None, 1, "https://h/ords/r/w/app/21?session=1", "h", ["linen"], [], [375])


class RedirectRemeasureTests(unittest.TestCase):
    class Browser:
        def __init__(self):
            self.contrast_calls = 0
            self.calls = []

        def call(self, name, **arguments):
            self.calls.append(arguments["function"])

        def evaluate(self, function, timeout=None):
            self.contrast_calls += 1
            return {"failures": 3 if self.contrast_calls <= 1 else 0}

    def test_redirected_page_is_measured_again_and_the_later_numbers_kept(self):
        browser, record = self.Browser(), {}
        contrast = measure_contrast(browser, ["linen"], redirected_to="https://h/a/home", record=record, settle_s=0)
        self.assertEqual(contrast, {"linen": {"failures": 0}})
        self.assertEqual(record["redirect"]["firstFailures"], {"linen": 3})
        self.assertEqual(browser.contrast_calls, 2)

    def test_page_without_redirect_is_measured_once(self):
        browser, record = self.Browser(), {}
        measure_contrast(browser, ["linen"], record=record, settle_s=0)
        self.assertEqual(browser.contrast_calls, 1)
        self.assertNotIn("redirect", record)


class ContrastBackgroundTests(unittest.TestCase):
    """The tree-nav label sits over a sibling row: the audit samples what is painted there, not only ancestors."""

    def test_sibling_fill_under_the_text_is_used(self):
        snippet = _contrast_function()
        script = """
const style = { row: 'rgb(6, 66, 65)', nav: 'rgb(7, 59, 58)', label: 'rgba(0, 0, 0, 0)' };
const mk = (name, parent) => ({ name, parentElement: parent, className: name, tagName: 'SPAN',
  closest: () => null, getBoundingClientRect: () => ({ left: 10, top: 10, width: 80, height: 20 }) });
const html = { name: 'html' }; const body = mk('body', html); const nav = mk('nav', body);
const row = mk('row', nav); const label = mk('label', nav);
global.innerWidth = 1000; global.innerHeight = 800;
global.apex = { env: { APP_PAGE_ID: 1 } };
global.NodeFilter = { SHOW_TEXT: 4 };
const text = { textContent: 'Dashboard', parentElement: label };
global.document = { documentElement: html, body,
  createTreeWalker: () => { let done = false; return { nextNode: () => done ? null : (done = true, text) }; },
  querySelectorAll: () => [], elementsFromPoint: () => [label, row, nav, body, html] };
global.getComputedStyle = e => ({ backgroundColor: e === html ? 'rgba(0, 0, 0, 0)' : (style[e.name] || 'rgba(0, 0, 0, 0)'),
  color: 'rgb(0, 127, 120)', display: 'block', visibility: 'visible', opacity: '1', fontSize: '14px', fontWeight: '400' });
global.setTimeout = fn => fn();
const f = SNIPPET;
f().then(r => console.log(JSON.stringify(r)));
""".replace("SNIPPET", snippet)
        out = DialogScriptTests.run_node(self, script)
        self.assertEqual(out["failures"], 1)
        self.assertEqual(out["sample"][0]["bg"], "rgb(6, 66, 65)")   # the sibling row, not the nav behind it


class CollapsedNavTests(unittest.TestCase):
    """A collapsed side nav hides the side-menu labels from the scan: open it in the page, then put it back."""

    def run_nav(self, body_class):
        script = """
const classes = new Set(BODY.split(' '));
const body = { dataset: {}, classList: { contains: c => classes.has(c), remove: (...c) => c.forEach(x => classes.delete(x)),
               add: c => classes.add(c) } };
Object.defineProperty(body, 'className', { get: () => [...classes].join(' '),
  set: v => { classes.clear(); v.split(' ').forEach(c => classes.add(c)); } });
const attrs = { style: 'visibility: hidden;' };
const nav = { dataset: {}, style: {}, getAttribute: n => attrs[n] ?? null, setAttribute: (n, v) => { attrs[n] = v; },
              removeAttribute: n => { delete attrs[n]; }, getBoundingClientRect: () => ({ width: 240 }) };
const navAttrs = { 'aria-hidden': 'true' };
const container = { setAttribute: (n, v) => { navAttrs[n] = v; }, removeAttribute: n => { delete navAttrs[n]; } };
const label = { closest: () => navAttrs['aria-hidden'] === 'true' ? container : null };
global.document = { body, querySelector: sel => sel.includes('a-TreeView-label') ? label : nav,
  querySelectorAll: sel => sel === '[data-tf-nav-hidden]' ? ('data-tf-nav-hidden' in navAttrs ? [container] : [])
                                                         : [{ getBoundingClientRect: () => ({ width: 120 }) }] };
global.setTimeout = fn => fn();
const open = OPEN, restore = RESTORE;
open().then(o => { const during = body.className; const ariaDuring = navAttrs['aria-hidden']; const r = restore();
  console.log(JSON.stringify({ o, during, after: body.className, style: attrs.style, r, ariaDuring, ariaAfter: navAttrs['aria-hidden'] })); });
""".replace("BODY", json.dumps(body_class)).replace("OPEN", NAV_OPEN_JS).replace("RESTORE", NAV_RESTORE_JS)
        return DialogScriptTests.run_node(self, script)

    def test_collapsed_nav_is_opened_then_put_back(self):
        start = "t-PageBody js-navCollapsed js-navCollapsed--hidden t-PageBody--hideLeft"
        out = self.run_nav(start)
        self.assertEqual(out["o"], {"opened": True, "collapsed": True, "navWidth": 240, "labels": 1})
        self.assertIn("js-navExpanded", out["during"])
        self.assertNotIn("js-navCollapsed", out["during"])
        self.assertEqual(out["after"], start)
        self.assertEqual(out["style"], "visibility: hidden;")
        self.assertEqual((out["ariaDuring"], out["ariaAfter"]), ("false", "true"))

    def test_open_nav_is_left_alone(self):
        out = self.run_nav("t-PageBody js-navExpanded")
        self.assertEqual(out["o"], {"opened": False, "collapsed": False})
        self.assertEqual(out["r"], {"restored": False})

    class Browser:
        def __init__(self):
            self.log = []

        def call(self, name, **arguments):
            self.log.append("swap")

        def evaluate(self, function, timeout=None):
            if function == NAV_OPEN_JS:
                self.log.append("open")
                return {"opened": True}
            if function == NAV_RESTORE_JS:
                self.log.append("restore")
                return {"restored": True}
            self.log.append("scan")
            return {"failures": 1}

    def test_scan_runs_with_the_nav_open_and_restores_it(self):
        browser, record = self.Browser(), {}
        contrast_with_nav_open(browser, ["citrus-pop"], lambda source: source, record, in_dialog=False)
        self.assertEqual(browser.log[0], "open")
        self.assertEqual(browser.log[-1], "restore")
        self.assertIn("scan", browser.log)
        self.assertEqual(record["nav"], {"opened": True})

    def test_dialog_has_no_nav_to_open(self):
        browser, record = self.Browser(), {}
        contrast_with_nav_open(browser, ["citrus-pop"], lambda source: source, record, in_dialog=True)
        self.assertNotIn("open", browser.log)
        self.assertNotIn("nav", record)


if __name__ == "__main__":
    unittest.main()
