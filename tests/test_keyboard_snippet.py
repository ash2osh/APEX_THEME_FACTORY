"""The release smoke's switcher keyboard check (tools/browser_check.py KEYBOARD_SNIPPET), run under Node."""
import json
import shutil
import subprocess
import unittest

from tools.browser_check import KEYBOARD_SNIPPET


def _run(radios, choices):
    script = f"""
const radios = {json.dumps(radios)}.map(([text, checked]) => ({{
  textContent: text, getAttribute: name => name === 'aria-checked' ? String(checked) : null }}));
const menu = {{ querySelectorAll: () => radios }};
const button = {{ focus() {{}}, click() {{}}, dispatchEvent() {{}},
  getAttribute: name => ({{ 'data-menu': 'm', 'aria-label': 'Theme', 'aria-haspopup': 'menu' }})[name] }};
global.KeyboardEvent = function () {{}};
global.getComputedStyle = () => ({{ display: 'block' }});
global.setTimeout = fn => fn();
global.document = {{ querySelector: () => button, getElementById: () => menu, dispatchEvent() {{}} }};
global.window = {{ ApexThemeFactory: {json.dumps(choices)} === null ? undefined
  : {{ choices: () => {json.dumps(choices)}.map(label => ({{ label }})) }} }};
const f = {KEYBOARD_SNIPPET};
f().then(r => console.log(JSON.stringify(r)));
"""
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class KeyboardSnippetTests(unittest.TestCase):
    MENU = [["Carbon Volt", True], ["Iris", False], ["App default", True], ["On", False], ["Off", False]]

    def test_pattern_submenu_selection_does_not_count_as_a_second_theme(self):
        out = _run(self.MENU, ["Carbon Volt", "Iris"])
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["checked"], ["Carbon Volt"])

    def test_no_selected_theme_fails(self):
        menu = [["Carbon Volt", False], ["Iris", False], ["App default", True]]
        self.assertFalse(_run(menu, ["Carbon Volt", "Iris"])["ok"])

    def test_without_the_runtime_every_radio_counts(self):
        self.assertFalse(_run(self.MENU, None)["ok"])


if __name__ == "__main__":
    unittest.main()
