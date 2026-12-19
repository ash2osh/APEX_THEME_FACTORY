"""tools/consumer_css_lint.py: consumer-app CSS that follows the themes (docs/CONSUMER_CSS.md)."""

from pathlib import Path
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout

from tools.consumer_css_lint import lint_text, main, parse_rules

GOOD = """
/* brand look, only without a theme */
html:not([class*="app-theme-"]) {
    --brand-c-0b5cad: #0b5cad;
    --brand-c-ffffff: #ffffff;
}
.my-header { background: var(--brand-c-0b5cad, var(--tf-primary)); color: var(--brand-c-ffffff, var(--tf-on-primary)); }
.status-late { background: #fde2e1; color: #7a1712; }   /* fixed status tint, fixed text */
.my-cards { --a-cv-border-radius: 4px; --a-cv-badge-background-color: transparent; }
@media (max-width: 640px) {
    .my-header { padding: 0; }
}
/* theme-only overrides */
html[class*="app-theme-"] .my-header { box-shadow: none; }
html.app-theme-citrus-pop .my-header { color: #000000; }
"""


class ConsumerCssLintTests(unittest.TestCase):
    def codes(self, css: str) -> list[str]:
        return [finding.code for finding in lint_text(css)]

    def test_the_documented_pattern_is_clean(self):
        self.assertEqual(lint_text(GOOD), [])

    def test_brand_token_outside_the_brand_scope_is_an_error(self):
        findings = lint_text(":root { --brand-c-0b5cad: #0b5cad; }")
        self.assertEqual([(f.code, f.severity) for f in findings], [("BRAND_TOKEN_SCOPE", "error")])

    def test_literal_colour_outside_the_brand_scope(self):
        self.assertEqual(self.codes(".nav a { color: #0b5cad; }"), ["LITERAL_COLOR"])
        self.assertEqual(self.codes('html:not([class*="app-theme-"]) .nav a { color: #0b5cad; }'), [])
        self.assertEqual(self.codes(".nav a { color: var(--brand-c-0b5cad, #0b5cad); }"), [])

    def test_white_on_a_themed_fill(self):
        self.assertEqual(self.codes(".pill { background: var(--tf-primary); color: #fff; }"), ["LITERAL_COLOR", "WHITE_ON_FILL"])

    def test_internal_token(self):
        self.assertEqual(self.codes(".side a { color: var(--app-text-chrome); }"), ["INTERNAL_TOKEN"])
        self.assertEqual(self.codes(".side a { color: var(--tf-sidebar-text); }"), [])

    def test_card_outer_level(self):
        self.assertEqual(self.codes(".my-cards li.a-CardView-item { border: 0; border-radius: 12px; }"),
                         ["CARD_OUTER_LEVEL", "CARD_OUTER_LEVEL"])
        self.assertEqual(self.codes(".my-cards .a-CardView-badgeValue { background: var(--tf-success); }"),
                         ["CARD_OUTER_LEVEL"])
        self.assertEqual(self.codes(".my-cards .a-CardView-item .a-CardView-title { font-weight: 700; }"), [])
        self.assertEqual(self.codes('html:not([class*="app-theme-"]) li.a-CardView-item { border: 0; }'), [])

    def test_review_findings(self):
        cases = {
            ":root { --my-primary: #0b5cad; } .h { background: var(--my-primary); }": ["LITERAL_COLOR"],
            ".a-CardView-items { border: 1px solid var(--tf-border); }": [],
            "html:not(.app-theme-citrus-pop) .h { color: #123456; }": ["LITERAL_COLOR"],
            'html:not([class*="app-theme"]) { --brand-c-111111: #111; }': [],
            ".x { background: url(white-paper.png); }": [],
            ".x { color: red; }": ["LITERAL_COLOR"],
            ".x { background-image: linear-gradient(#123, #456); }": ["LITERAL_COLOR"],
            ".x { border-inline-start: 2px solid #123; }": ["LITERAL_COLOR"],
            "@scope (.card) { .t { color: #123; } }": ["LITERAL_COLOR"],
            ".p { background: var(--tf-primary); color: #fff !important; }": ["LITERAL_COLOR", "WHITE_ON_FILL"],
            ".p { background: var(--tf-primary); color: rgb(255 255 255); }": ["LITERAL_COLOR", "WHITE_ON_FILL"],
            ':root { --font: "Linen Sans"; } .x { white-space: nowrap; color: var(--tf-text); }': [],
        }
        for css, expected in cases.items():
            with self.subTest(css=css):
                self.assertEqual(sorted(self.codes(css)), expected)

    def test_a_brace_inside_a_string_does_not_swallow_the_next_rule(self):
        findings = lint_text('.a { content: "{"; }\n.b { color: #123; }')
        self.assertEqual([(f.code, f.line) for f in findings], [("LITERAL_COLOR", 2)])

    def test_line_numbers_and_nested_media(self):
        rules = parse_rules("a { color: red; }\n@media print {\n  .x {\n    color: blue;\n  }\n}\n")
        self.assertEqual([(r.selector, r.line) for r in rules], [("a", 1), (".x", 3)])
        finding = lint_text("\n\n.x {\n  color: #123456;\n}")[0]
        self.assertEqual(finding.line, 4)

    def test_workstream_1_consumer_lint_fixes(self):
        cases = {
            # fixed_tint suppresses only color/background*, not border-color, outline-color, or custom properties
            ".status { background: #fde2e1; color: #7a1712; border-color: #e0b0af; outline-color: #e0b0af; --tint: #fde2e1; }":
                ["LITERAL_COLOR", "LITERAL_COLOR", "LITERAL_COLOR"],
            # relative color syntax derived from var() is allowed; from literal is flagged
            ".x { background: rgb(from var(--tf-primary) r g b / 0.2); }": [],
            ".x { background: rgb(from #0b5cad r g b / 0.2); }": ["LITERAL_COLOR"],
            # semicolon inside unquoted url(data:...) does not split declarations
            ".x { background: url(data:image/svg+xml;utf8,<svg/>) no-repeat; color: #123456; }": ["LITERAL_COLOR"],
            # native CSS nesting keeps outer and inner scopes separate
            ".status { background: #fde2e1; color: #7a1712; & .icon { color: #ff0000; } }": ["LITERAL_COLOR"],
            "html.app-theme-demo { color: #000; } .outer { & .inner { color: #123; } }": ["LITERAL_COLOR"],
            # WHITE_ON_FILL supports hsl(0, 0%, 100%) and background-image: linear-gradient(var(...))
            ".p { background-image: linear-gradient(var(--tf-primary), var(--tf-primary-hover)); color: hsl(0, 0%, 100%); }":
                ["LITERAL_COLOR", "WHITE_ON_FILL"],
            # tightened THEME_SCOPE rejects bare html.app-theme-
            "html.app-theme- .x { color: #123456; }": ["LITERAL_COLOR"],
            # --tf-* literal redefinitions outside brand/theme-only scopes are warned
            ":root { --tf-primary: #123456; }": ["LITERAL_COLOR"],
            # .a-CardView-item inside :is() / :where()
            ".c :is(li.a-CardView-item, .other) { border: 1px solid var(--tf-border); }": ["CARD_OUTER_LEVEL"],
            ".c :where(.a-CardView-badgeValue) { background: var(--tf-success); }": ["CARD_OUTER_LEVEL"],
            # unquoted font-name custom properties avoid named-color false positives
            ":root { --font-body: Linen Sans, Crimson Text, serif; }": [],
            ":root { --font-color: red; }": ["LITERAL_COLOR"],
        }
        for css, expected in cases.items():
            with self.subTest(css=css):
                self.assertEqual(sorted(self.codes(css)), sorted(expected))

    def test_cli_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as folder:
            good, bad = Path(folder, "good.css"), Path(folder, "bad.css")
            good.write_text(GOOD, encoding="utf-8")
            bad.write_text(":root { --brand-c-1: #111; }\n.a { color: #222; }", encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main([str(good)]), 0)
            self.assertIn("CONSUMER_CSS status=PASS", out.getvalue())
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(bad)]), 1)
            warn = Path(folder, "warn.css")
            warn.write_text(".a { color: #222; }", encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(warn)]), 0)
                self.assertEqual(main([str(warn), "--strict"]), 1)
            with redirect_stdout(io.StringIO()) as out:
                main([str(bad), "--json"])
            self.assertEqual(json.loads(out.getvalue())["errors"], 1)


if __name__ == "__main__":
    unittest.main()


class AppFacingApiTests(unittest.TestCase):
    """docs/CONSUMER_CSS.md lists the --tf-* API; the foundation declares exactly that, on :root and body."""

    def test_documented_api_matches_the_foundation(self):
        import re
        root = Path(__file__).resolve().parent.parent
        doc = (root / "docs/CONSUMER_CSS.md").read_text(encoding="utf-8")
        table = doc.split("| Variable | Role |", 1)[1].split("\n\n", 1)[0]
        documented = set()
        for cell in re.findall(r"^\| ([^|]+) \|", table, re.MULTILINE):
            names = re.findall(r"`(--tf-[\w-]+)`", cell)
            documented.update(names)
            for suffix in re.findall(r"`(-[a-z][\w-]*)`", cell):   # `--tf-sidebar-text` / `-muted` / `-selected`
                documented.add(names[0] + suffix)
        foundation = (root / "static-files/css/foundation/tokens.css").read_text(encoding="utf-8")
        block = foundation.split(":root,\nbody {", 1)[1].split("}", 1)[0]
        declared = set(re.findall(r"(--tf-[\w-]+)\s*:", block))
        self.assertEqual(documented, declared)
        self.assertIn("--tf-api-version: 1;", block)
