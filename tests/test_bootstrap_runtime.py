"""Runs the Page 0 bootstrap that ships in applications/ut under Node, with a hand-written fake window.

The script is taken from the APEXLang source itself (the `theme` region), so these tests cover what an app
actually serves, not a copy. No npm packages: Node's own runtime and the fakes below are all that is used.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

NODE_BIN = shutil.which("node") or shutil.which("node.exe")
PAGE_ZERO = Path(__file__).resolve().parent.parent / "applications/ut/pages/p00000-global-page.apx"
APP_ID = 102
KEY = f"apex.themeFactory.{APP_ID}"

# Fakes: a storage object that can be told to throw, a documentElement with a real array-backed classList
# (Array.prototype.slice.call needs an array-like), and a window that holds the storage and location.
FAKE_DOM = r"""
const storage = __STORAGE__;
const throwing = __THROWS__;
const classList = [];
classList.add = (c) => { if (classList.indexOf(c) === -1) classList.push(c); };
classList.remove = (c) => { const i = classList.indexOf(c); if (i !== -1) classList.splice(i, 1); };
const documentElement = { classList, dataset: {} };
const doc = { documentElement };
const boom = () => { throw new Error("Storage is disabled"); };
const localStorage = {
  getItem: (k) => { if (throwing) boom(); return Object.prototype.hasOwnProperty.call(storage, k) ? storage[k] : null; },
  setItem: (k, v) => { if (throwing) boom(); storage[k] = String(v); },
  removeItem: (k) => { if (throwing) boom(); delete storage[k]; }
};
const win = { location: { hash: __HASH__ }, localStorage };
globalThis.window = win;
globalThis.document = doc;
"""

FAKE_RESULT = r"""
console.log(JSON.stringify({
  storage,
  classes: classList.slice(),
  current: documentElement.dataset.appThemeCurrent,
  defaultTheme: documentElement.dataset.appThemeDefault,
  patterns: documentElement.dataset.appPatterns,
  config: window.APEX_THEME_FACTORY_CONFIG
}));
"""


def extract_bootstrap(apx_text: str, region: str = "theme") -> str:
    """The JavaScript inside <script>...</script> of one bootstrap region, with the APEX substitution filled in."""
    start = apx_text.index(f"    region {region} (")
    end = apx_text.index("\n    )\n", start)
    block = apx_text[start:end]
    script = block[block.index("<script>") + len("<script>"):block.index("</script>")]
    return script.replace("&APP_ID.", str(APP_ID))


class BootstrapRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not NODE_BIN:
            raise unittest.SkipTest("node is not installed")
        cls.apx = PAGE_ZERO.read_text(encoding="utf-8")
        cls.script = extract_bootstrap(cls.apx)
        # the config the page actually declares (default theme, theme list) drives the expectations below
        cls.config = cls.run_script(cls.script, {})["config"]
        cls.default = cls.config["defaultTheme"]
        cls.themes = [t["name"] for t in cls.config["themes"]]
        cls.other = next(name for name in cls.themes if name != cls.default)

    @staticmethod
    def run_script(script: str, storage: dict, hash_str: str = "", throws: bool = False) -> dict:
        runner = (
            FAKE_DOM.replace("__STORAGE__", json.dumps(storage))
            .replace("__THROWS__", "true" if throws else "false")
            .replace("__HASH__", json.dumps(hash_str))
            + script + FAKE_RESULT
        )
        res = subprocess.run([NODE_BIN, "-e", runner], capture_output=True, text=True, check=False, timeout=30)
        if res.returncode != 0:
            raise AssertionError(f"bootstrap threw under node:\n{res.stderr}")
        return json.loads(res.stdout)

    def assertDefaultApplied(self, result: dict):
        self.assertEqual(result["current"], self.default)
        expected = [] if self.default == "iris" else [f"app-theme-{self.default}"]
        self.assertEqual(result["classes"], expected)

    def test_default_theme_when_nothing_is_stored(self):
        result = self.run_script(self.script, {})
        self.assertDefaultApplied(result)
        self.assertEqual(result["storage"], {})
        self.assertEqual(result["defaultTheme"], self.default)

    def test_valid_hash_theme_is_stored_and_applied(self):
        result = self.run_script(self.script, {}, hash_str=f"#theme={self.other}")
        self.assertEqual(result["current"], self.other)
        self.assertEqual(result["storage"].get(KEY), self.other)
        self.assertEqual(result["classes"], [f"app-theme-{self.other}"])

    def test_hash_default_clears_a_stored_choice(self):
        result = self.run_script(self.script, {KEY: self.other}, hash_str="#theme=default")
        self.assertNotIn(KEY, result["storage"])
        self.assertDefaultApplied(result)

    def test_stored_iris_applies_no_theme_class(self):
        result = self.run_script(self.script, {KEY: "iris"})
        self.assertEqual(result["current"], "iris")
        self.assertEqual(result["classes"], [])

    def test_unknown_stored_theme_is_removed_and_default_applied(self):
        result = self.run_script(self.script, {KEY: "no-such-theme"})
        self.assertNotIn(KEY, result["storage"])
        self.assertDefaultApplied(result)

    def test_storage_that_throws_falls_back_to_default_without_error(self):
        # run_script raises AssertionError if the bootstrap throws, so reaching the assertions is the check
        result = self.run_script(self.script, {KEY: self.other}, throws=True)
        self.assertDefaultApplied(result)
        # Even when localStorage is blocked, an explicit #theme= hash still applies for the current load
        result = self.run_script(self.script, {}, hash_str=f"#theme={self.other}", throws=True)
        self.assertEqual(result["current"], self.other)
        self.assertIn(f"app-theme-{self.other}", result["classes"])

    def test_switcher_disabled_ignores_storage_and_hash(self):
        disabled = re.sub(r"switcherEnabled: true", "switcherEnabled: false", self.script, count=1)
        self.assertNotEqual(disabled, self.script)
        result = self.run_script(disabled, {KEY: self.other})
        self.assertDefaultApplied(result)
        self.assertEqual(result["storage"], {KEY: self.other})  # left exactly as found
        result = self.run_script(disabled, {}, hash_str=f"#theme={self.other}")
        self.assertDefaultApplied(result)
        self.assertEqual(result["storage"], {})

    def test_stored_pattern_preference_sets_the_dataset(self):
        result = self.run_script(self.script, {f"{KEY}.patterns": "off"})
        self.assertEqual(result["patterns"], "off")
        result = self.run_script(self.script, {f"{KEY}.patterns": "bogus"})
        self.assertEqual(result["patterns"], "on" if self.config["backgroundPatterns"] else "off")

    def test_dialog_region_carries_the_same_bootstrap(self):
        dialog = extract_bootstrap(self.apx, region="theme_dialog")
        self.assertEqual(dialog, self.script)


class ServerSeedBootstrapTests(unittest.TestCase):
    """The optional server-side preference: a signed-in user's saved choice wins over the browser store."""

    THEMES = '[{"name": "linen", "title": "Linen", "className": "app-theme-linen"}, ' \
             '{"name": "cobalt-press", "title": "Cobalt Press", "className": "app-theme-cobalt-press"}]'

    def html(self, server_value: str, hash_str: str = "", storage: dict | None = None, server: bool = True,
             user: str = "SCOTT") -> dict:
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html
        html = build_bootstrap_html("linen", True, self.THEMES, hash_links=True, server_preference=server)
        # APEX substitutes the user and the Per User item at render time (!JS escaping); the test stands in for that
        html = html.replace("&APP_USER!JS.", user).replace("&P0_THEME_FACTORY_THEME!JS.", server_value)
        script = html[html.index("<script>") + len("<script>"):html.rindex("</script>")].replace("&APP_ID.", "102")
        return BootstrapRuntimeTests.run_script(script, storage or {}, hash_str=hash_str)

    KEY = f"apex.themeFactory.{APP_ID}"

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_server_value_fills_an_empty_browser_store(self):
        result = self.html("cobalt-press")
        self.assertEqual(result["current"], "cobalt-press")
        self.assertEqual(result["storage"].get(self.KEY), "cobalt-press")

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_server_value_wins_over_a_stale_browser_choice(self):
        result = self.html("cobalt-press", storage={self.KEY: "linen"})
        self.assertEqual(result["current"], "cobalt-press")
        self.assertEqual(result["storage"].get(self.KEY), "cobalt-press")

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_server_default_clears_the_browser_choice(self):
        result = self.html("default", storage={self.KEY: "cobalt-press"})
        self.assertEqual(result["current"], "linen")
        self.assertNotIn(self.KEY, result["storage"])

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_empty_server_value_leaves_the_browser_choice(self):
        # the public user, or a session before sign-in: the item is empty and the browser store decides
        result = self.html("", storage={self.KEY: "cobalt-press"})
        self.assertEqual(result["current"], "cobalt-press")

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_the_public_users_value_is_never_used(self):
        # every anonymous visitor is "nobody", so a value stored for that user would be shared by all of them
        result = self.html("cobalt-press", storage={self.KEY: "linen"}, user="nobody")
        self.assertEqual(result["current"], "linen")
        self.assertEqual(result["storage"].get(self.KEY), "linen")

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_invalid_server_values_are_ignored(self):
        # the browser can store any text in the item; only "default", "iris" and installed names are used
        for value in ("nope", "Cobalt Press", "COBALT-PRESS"):
            result = self.html(value)
            self.assertEqual(result["current"], "linen", value)
            self.assertNotIn(self.KEY, result["storage"], value)

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_a_hash_link_still_wins_and_is_marked_for_saving(self):
        result = self.html("cobalt-press", hash_str="#theme=default")
        self.assertEqual(result["current"], "linen")
        self.assertNotIn(self.KEY, result["storage"])
        self.assertEqual(result["config"]["hashTheme"], "default")
        none = self.html("cobalt-press", hash_str="#theme=none")
        self.assertEqual((none["current"], none["config"]["hashTheme"]), ("iris", "iris"))
        unknown = self.html("cobalt-press", hash_str="#theme=typo")
        self.assertEqual(unknown["current"], "cobalt-press")
        self.assertNotIn("hashTheme", unknown["config"])

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_without_the_flag_a_hash_link_is_not_marked_for_saving(self):
        result = self.html("", hash_str="#theme=cobalt-press", server=False)
        self.assertEqual(result["current"], "cobalt-press")
        self.assertNotIn("hashTheme", result["config"])

    def test_default_off_has_no_server_lines_or_seed_code(self):
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html
        html = build_bootstrap_html("linen", True, self.THEMES, hash_links=True)
        self.assertNotIn("serverPreference", html)
        self.assertNotIn("serverTheme", html)
        self.assertNotIn("config.hashTheme", html)
        self.assertEqual(html, build_bootstrap_html("linen", True, self.THEMES, hash_links=True, server_preference=False))


if __name__ == "__main__":
    unittest.main()
