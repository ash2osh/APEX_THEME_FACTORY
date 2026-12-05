import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.page_audit import dialog_open_js, dialog_routes, dialog_run_js, page_sources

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


if __name__ == "__main__":
    unittest.main()
