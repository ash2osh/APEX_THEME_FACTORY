"""theme.sh check reads the colours a theme ships (css/tokens.css), not only its recipe."""

from pathlib import Path
import shutil
import tempfile
import unittest

from lib.theme_factory.archive import build_package_from_root
from lib.theme_factory.checks import _theme_pair_issues, _token_issues
from lib.theme_factory.recipe import load_recipe

REPO_ROOT = Path(__file__).resolve().parent.parent
TOKENS = """html.app-theme-demo {
    --demo-ink: #111111;
    --app-surface-page: #ffffff;
    --app-surface-card: #fff;
    --app-surface-chrome: #ffffff;
    --app-text-primary: var(--demo-ink);
    --app-text-secondary: rgb(85, 85, 85);
    --app-text-on-accent: #ffffff;
    --app-color-primary: #0B5CAD;
    --app-color-danger: #B42318;
}
"""


class TokenCheckTests(unittest.TestCase):
    def theme(self, tokens: str) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        (root / "css").mkdir()
        (root / "css/tokens.css").write_text(tokens, encoding="utf-8")
        return root

    def codes(self, tokens: str, recipe=None) -> list[str]:
        root = self.theme(tokens)
        return [issue.code for issue in _token_issues(root, root, recipe)]

    def test_passing_tokens_in_any_colour_notation(self):
        self.assertEqual(self.codes(TOKENS), [])

    def test_low_contrast_text_is_an_error(self):
        issues = self.codes(TOKENS.replace("rgb(85, 85, 85)", "#bbbbbb"))
        self.assertEqual(issues.count("TOKEN_CONTRAST"), 2)  # secondary on page and on card

    def test_aliases_of_iris_are_reported_not_failed(self):
        self.assertEqual(self.codes(TOKENS.replace("#0B5CAD", "var(--ut-palette-primary)")), ["TOKENS_UNRESOLVED"])

    def test_a_theme_that_aliases_iris_throughout_stays_quiet(self):
        aliased = "\n".join(line if ":" not in line or line.strip().startswith("--demo") else
                             line.split(":")[0] + ": var(--ut-component-text-default-color);"
                             for line in TOKENS.splitlines())
        self.assertEqual(self.codes(aliased), [])

    def test_recipe_that_disagrees_with_the_shipped_tokens_is_drift(self):
        recipe = load_recipe(REPO_ROOT / "sample-themes/carbon-volt/theme.recipe.json")
        tokens = (REPO_ROOT / "sample-themes/carbon-volt/css/tokens.css").read_text(encoding="utf-8")
        self.assertNotIn("RECIPE_DRIFT", self.codes(tokens, recipe))
        self.assertIn("RECIPE_DRIFT", self.codes(tokens.replace("--app-text-primary:     var(--cv-base2)",
                                                                "--app-text-primary:     var(--cv-base3)"), recipe))


SHELL = """.app-theme-demo .apex-theme-iris .t-Body-nav .t-TreeNav {
    --a-treeview-node-selected-background-color: rgba(0, 127, 120, .11);
    --a-treeview-node-selected-text-color: var(--app-text-chrome-selected, var(--app-color-primary));
}
"""


class ThemePairContrastTests(unittest.TestCase):
    """theme.sh check: the --tf-* API pairs (foundation + theme tokens) and the selected side-menu labels."""

    def issues(self, tokens: str, shell: str = ""):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        (root / "css/apex").mkdir(parents=True)
        (root / "css/tokens.css").write_text(tokens, encoding="utf-8")
        if shell:
            (root / "css/apex/shell.css").write_text(shell, encoding="utf-8")
        return _theme_pair_issues(REPO_ROOT, root)   # REPO_ROOT supplies the real foundation

    def errors(self, tokens: str, shell: str = "") -> list[str]:
        return [issue.message.split(" on ")[0] for issue in self.issues(tokens, shell) if issue.severity == "error"]

    CHROME = "html.app-theme-demo {\n    --app-surface-chrome: #073B3A;\n    --app-color-primary: #007F78;\n%s}\n"

    def test_primary_label_on_the_dark_side_bar_fails(self):
        # Citrus Pop before the fix: teal on its dark side bar under an 11% teal shade, 2.31:1.
        self.assertIn("--a-treeview-node-selected-text-color", self.errors(self.CHROME % "", SHELL))

    def test_a_chrome_selected_token_fixes_it(self):
        errors = self.errors(self.CHROME % "    --app-text-chrome-selected: #5FD4C9;\n", SHELL)
        self.assertNotIn("--a-treeview-node-selected-text-color", errors)
        self.assertNotIn("--tf-sidebar-text-selected", errors)

    def test_palette_fill_with_white_text_fails(self):
        tokens = ("html.app-theme-demo {\n    --ut-palette-warning: #FF6B35;\n"
                  "    --ut-palette-warning-contrast: #ffffff;\n}\n")
        self.assertIn("--tf-on-warning", self.errors(tokens))
        self.assertNotIn("--tf-on-warning", self.errors(tokens.replace("#ffffff", "#000000")))

    def test_side_bar_text_is_checked(self):
        tokens = "html.app-theme-demo {\n    --app-surface-chrome: #1A1A26;\n    --app-text-chrome-muted: #4A4A5A;\n}\n"
        self.assertIn("--tf-sidebar-text-muted", self.errors(tokens))

    def test_pairs_that_alias_iris_are_reported_not_dropped(self):
        tokens = ("html.app-theme-demo {\n    --app-surface-chrome: #1A1A26;\n    --app-text-chrome: #FFFFFF;\n"
                  "    --ut-palette-primary-contrast: #fff;\n}\n")
        issues = self.issues(tokens)
        self.assertEqual([(i.severity, i.code) for i in issues], [("info", "THEME_PAIRS_UNRESOLVED")])
        self.assertIn("--tf-on-primary on --tf-primary", issues[0].message)
        self.assertNotIn("alias Iris", issues[0].message)

    def test_translucent_backgrounds_are_unresolved(self):
        from lib.theme_factory.checks import theme_pair_contrast
        tokens = (
            "html.app-theme-demo {\n"
            "    --app-surface-page: rgba(255, 255, 255, 0.5);\n"
            "    --app-surface-chrome: #073B3A80;\n"
            "    --app-text-primary: #111111;\n"
            "}\n"
        )
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        (root / "css/apex").mkdir(parents=True)
        (root / "css/tokens.css").write_text(tokens, encoding="utf-8")
        (root / "css/apex/shell.css").write_text(SHELL, encoding="utf-8")
        _measured, unresolved = theme_pair_contrast(root, REPO_ROOT)
        self.assertIn(("--tf-text", "--tf-surface-page"), unresolved)
        self.assertIn(("--a-treeview-node-selected-text-color",
                       "--a-treeview-node-selected-background-color over --app-surface-chrome"), unresolved)

    def test_rgba_handles_4_digit_hex_and_malformed_alpha(self):
        from lib.theme_factory.checks import _rgba
        self.assertEqual(_rgba("#ffff", {}), (1.0, 1.0, 1.0, 1.0))
        translucent = _rgba("#0008", {})
        self.assertIsNotNone(translucent)
        self.assertAlmostEqual(translucent[3], 0x88 / 255, places=4)
        self.assertIsNone(_rgba("rgb(255 255 255 / abc)", {}))
        self.assertIsNone(_rgba("rgba(255, 255, 255, notanumber)", {}))

    def test_optional_semicolon_and_shell_treenav_scoping(self):
        tokens = (
            "html.app-theme-demo {\n"
            "    --app-surface-chrome: #073B3A;\n"
            "    --app-color-primary: #007F78\n"
            "}\n"
        )
        shell = (
            ".app-theme-demo .apex-theme-iris .t-Body-nav .t-TreeNav {\n"
            "    --a-treeview-node-selected-background-color: rgba(0, 127, 120, .11);\n"
            "    --a-treeview-node-selected-text-color: var(--app-color-primary)\n"
            "}\n"
            ".unrelated-widget {\n"
            "    --a-treeview-node-selected-text-color: #ffffff;\n"
            "}\n"
        )
        self.assertIn("--a-treeview-node-selected-text-color", self.errors(tokens, shell))

    def test_a_theme_that_aliases_iris_throughout_stays_quiet(self):
        self.assertEqual(self.issues("html.app-theme-demo {\n    --ut-palette-primary-contrast: #fff;\n}\n"), [])

    def test_every_sample_theme_passes(self):
        for theme in sorted((REPO_ROOT / "sample-themes").glob("*/theme.json")):
            with self.subTest(theme=theme.parent.name):
                self.assertEqual([i.message for i in _theme_pair_issues(REPO_ROOT, theme.parent)
                                  if i.severity != "info"], [])

    def test_only_linen_leaves_pairs_to_the_live_audit(self):
        from lib.theme_factory.checks import theme_pair_contrast
        partial, aliased = set(), set()
        for theme in (REPO_ROOT / "sample-themes").glob("*/theme.json"):
            measured, unresolved = theme_pair_contrast(theme.parent, REPO_ROOT)
            if unresolved:
                (partial if measured else aliased).add(theme.parent.name)
        self.assertEqual((partial, aliased), (set(), {"linen"}))


class ReducedMotionTests(unittest.TestCase):
    def test_every_package_carries_the_reduced_motion_guard(self):
        foundation = (REPO_ROOT / "static-files/css/foundation/tokens.css").read_text(encoding="utf-8")
        self.assertIn("@media (prefers-reduced-motion: reduce)", foundation)
        self.assertIn(':root:root[class*="app-theme-"]', foundation)
        with tempfile.TemporaryDirectory() as out:
            package = build_package_from_root(REPO_ROOT, REPO_ROOT / "sample-themes/citrus-pop", Path(out), "test")
            import zipfile
            with zipfile.ZipFile(package) as archive:
                css = archive.read(next(n for n in archive.namelist() if n.endswith("/theme.css"))).decode("utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)

    def test_theme_motion_goes_through_the_tokens(self):
        for css in (REPO_ROOT / "sample-themes").glob("*/css/**/*.css"):
            text = css.read_text(encoding="utf-8")
            with self.subTest(file=css.relative_to(REPO_ROOT).as_posix()):
                # property declarations only (not the --app-hover-transform token itself)
                self.assertNotRegex(text, r"(?<![-\w])transition:[^;]*\b\d*\.?\d+m?s\b")  # literal durations
                self.assertNotRegex(text, r"(?<![-\w])transform:\s*translate")                # literal hover moves


if __name__ == "__main__":
    unittest.main()
