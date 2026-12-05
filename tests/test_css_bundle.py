from pathlib import Path
import tempfile
import unittest

from lib.theme_factory.css_bundle import (
    build_app_bundle,
    build_theme_css,
    flatten_css,
    render_font_css,
    URL_RE,
    rewrite_relative_urls,
)
from lib.theme_factory.manifest import FontFace, FontRole, ThemeManifest


class CssBundleTests(unittest.TestCase):
    def test_flattens_each_local_import_once_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.css").write_text('@import "b.css";\n.a { color: red; }\n', encoding="utf-8")
            (root / "b.css").write_text(".b { color: blue; }\n", encoding="utf-8")
            self.assertEqual(
                flatten_css(root / "a.css", (root,)),
                ".b { color: blue; }\n.a { color: red; }\n",
            )

    def test_rejects_remote_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.css").write_text('@import url("https://fonts.example/x.css");\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "remote CSS imports are forbidden"):
                flatten_css(root / "a.css", (root,))

    def test_rejects_protocol_relative_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.css").write_text('@import "//cdn.example.com/x.css";\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "remote CSS imports are forbidden"):
                flatten_css(root / "a.css", (root,))

    def test_rejects_data_url_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.css").write_text('@import url("data:text/css;base64,AAA");\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "data: URL CSS imports are forbidden"):
                flatten_css(root / "a.css", (root,))

    def test_flattens_unquoted_url_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "entry.css").write_text(
                "@import url(other.css);\n.entry { color: blue; }\n",
                encoding="utf-8",
            )
            (root / "other.css").write_text(".other { color: red; }\n", encoding="utf-8")

            flattened = flatten_css(root / "entry.css", (root,))

            self.assertNotIn("@import", flattened)
            self.assertEqual(
                flattened,
                ".other { color: red; }\n.entry { color: blue; }\n",
            )

    def test_rejects_unrecognized_import_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "entry.css").write_text(
                "@import layer(theme);\n.entry { color: blue; }\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "unresolved CSS import"):
                flatten_css(root / "entry.css", (root,))

    def test_import_text_inside_comment_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = '/*\n@import "missing.css";\n*/\n.entry { color: blue; }\n'
            (root / "entry.css").write_text(original, encoding="utf-8")

            self.assertEqual(flatten_css(root / "entry.css", (root,)), original)

    def test_detects_import_cycles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.css").write_text('@import "b.css";\n', encoding="utf-8")
            (root / "b.css").write_text('@import "a.css";\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CSS import cycle detected"):
                flatten_css(root / "a.css", (root,))

    def test_rejects_duplicate_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "common.css").write_text(".common {}\n", encoding="utf-8")
            (root / "a.css").write_text('@import "common.css";\n', encoding="utf-8")
            (root / "b.css").write_text('@import "common.css";\n', encoding="utf-8")
            (root / "entry.css").write_text('@import "a.css";\n@import "b.css";\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate CSS import"):
                flatten_css(root / "entry.css", (root,))

    def test_rejects_root_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "app"
            root.mkdir()
            outside = Path(tmp) / "secret.css"
            outside.write_text(".secret {}\n", encoding="utf-8")
            (root / "entry.css").write_text('@import "../secret.css";\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "escapes allowed roots"):
                flatten_css(root / "entry.css", (root,))

    def test_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "entry.css").write_text('@import "missing.css";\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CSS file not found"):
                flatten_css(root / "entry.css", (root,))

    def test_no_font_output_emits_no_font_face(self):
        manifest = ThemeManifest(
            schema_version=1,
            name="linen",
            title="Linen",
            version="1.0.0",
            tagline="Linen canvas",
            class_name="app-theme-linen",
            navigation_menu_style=None,
            fonts={},
            stylesheet=Path("theme.css"),
            runtime=Path("theme-factory-runtime.js"),
            cover=Path("preview/cover.jpg"),
        )
        self.assertEqual(render_font_css(manifest), "")

    def test_render_font_css_all_three_roles(self):
        body_face1 = FontFace(file=Path("fonts/body-400.woff2"), weight=400, style="normal")
        body_face2 = FontFace(file=Path("fonts/body-700.woff2"), weight=700, style="normal")
        head_face = FontFace(file=Path("fonts/heading-700.woff2"), weight=700, style="normal")
        mono_face = FontFace(file=Path("fonts/mono-400.woff2"), weight=400, style="normal")

        manifest = ThemeManifest(
            schema_version=1,
            name="custom-theme",
            title="Custom Theme",
            version="1.0.0",
            tagline="Tagline",
            class_name="app-theme-custom-theme",
            navigation_menu_style=None,
            fonts={
                "body": FontRole(
                    family="Custom Body",
                    fallback=("Oracle Sans", "sans-serif"),
                    license=Path("licenses/body.txt"),
                    faces=(body_face1, body_face2),
                ),
                "heading": FontRole(
                    family="Custom Heading",
                    fallback=("Oracle Sans", "sans-serif"),
                    license=Path("licenses/head.txt"),
                    faces=(head_face,),
                ),
                "mono": FontRole(
                    family="Custom Mono",
                    fallback=("monospace",),
                    license=Path("licenses/mono.txt"),
                    faces=(mono_face,),
                ),
            },
            stylesheet=Path("theme.css"),
            runtime=Path("theme-factory-runtime.js"),
            cover=Path("preview/cover.jpg"),
        )
        css = render_font_css(manifest)
        self.assertIn('@font-face', css)
        self.assertIn('"ThemeFactory-custom-theme-body"', css)
        self.assertIn('"ThemeFactory-custom-theme-heading"', css)
        self.assertIn('"ThemeFactory-custom-theme-mono"', css)
        self.assertIn('font-display: swap;', css)
        self.assertIn('src: url("./fonts/body-400.woff2") format("woff2");', css)
        self.assertIn('--app-font-family-body:', css)
        self.assertIn('--app-font-family-heading:', css)
        self.assertIn('--app-font-family-mono:', css)
        self.assertIn('html.app-theme-custom-theme .t-HeroRegion-title', css)
        # Ensure icon font isolation
        self.assertNotIn('.fa', css)
        self.assertNotIn('.t-Icon', css)

    def test_build_theme_css_golden_order(self):
        repo_root = Path(__file__).resolve().parent.parent
        theme_root = repo_root / "sample-themes/linen"

        manifest = ThemeManifest(
            schema_version=1,
            name="linen",
            title="Linen",
            version="1.0.0",
            tagline="Light linen canvas",
            class_name="app-theme-linen",
            navigation_menu_style="t-TreeNav--styleB",
            fonts={},
            stylesheet=Path("theme.css"),
            runtime=Path("theme-factory-runtime.js"),
            cover=Path("preview/cover.jpg"),
        )
        built = build_theme_css(repo_root, theme_root, manifest, "test-commit-hash")

        # Verify exact order:
        # 1. Banner
        # 2. Shared Foundation (tokens, reset, typography, utilities)
        # 3. Theme Package Styles
        banner_idx = built.find("Theme: linen")
        foundation_idx = built.find("Shared Foundation")
        theme_idx = built.find("Theme Package Styles")

        self.assertNotEqual(banner_idx, -1)
        self.assertNotEqual(foundation_idx, -1)
        self.assertNotEqual(theme_idx, -1)
        self.assertTrue(banner_idx < foundation_idx < theme_idx)
        self.assertIn("Source commit: test-commit-hash", built)


if __name__ == "__main__":
    unittest.main()


class AppBundleTests(unittest.TestCase):
    """build_app_bundle: one stylesheet, same order as app.css, every relative url() rebased to css/."""

    APP_CSS = (
        "/* header */\n"
        '@import "foundation/a.css";\n'
        '@import "pages/p.css";\n'
        "/* @themes:start */\n"
        '@import "themes/t1/theme.css";\n'
        '@import "themes/t2/theme.css";\n'
        "/* @themes:end */\n"
    )

    def make_tree(self, root: Path) -> Path:
        css = root / "css"
        (css / "foundation").mkdir(parents=True)
        (css / "pages").mkdir(parents=True)
        (css / "foundation/a.css").write_text(".foundation { color: red; }\n", encoding="utf-8")
        (css / "pages/p.css").write_text(".page { background: url(../img/bg.png); }\n", encoding="utf-8")
        return css

    def test_bundle_has_no_import_and_keeps_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            css = self.make_tree(Path(tmp))
            bundle = build_app_bundle(css, self.APP_CSS, {
                "t1": ".t1 { color: blue; }\n",
                "t2": ".t2 { color: green; }\n",
            })
            self.assertNotIn("@import", bundle)
            order = [bundle.index(token) for token in (".foundation", ".page", ".t1", ".t2", "@themes:end")]
            self.assertEqual(order, sorted(order))

    def test_theme_relative_urls_are_rebased_under_the_theme_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            css = self.make_tree(Path(tmp))
            font = '@font-face { src: url("./fonts/body.woff2") format("woff2"); }\n'
            art = '.hero::after { background-image: url("./artwork/hero.jpg"); }\n'
            bundle = build_app_bundle(css, self.APP_CSS, {"t1": font + art, "t2": "/* none */\n"})
            self.assertIn('url("themes/t1/fonts/body.woff2")', bundle)
            self.assertIn('url("themes/t1/artwork/hero.jpg")', bundle)
            self.assertNotIn("./fonts/", bundle)

    def test_foundation_and_page_urls_are_rebased_from_their_own_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            css = self.make_tree(Path(tmp))
            bundle = build_app_bundle(css, self.APP_CSS, {"t1": "", "t2": ""})
            self.assertIn("url(img/bg.png)", bundle)  # pages/p.css -> ../img/bg.png, normalised from css/

    def test_rewrite_leaves_absolute_and_data_urls_alone(self):
        text = '.a { background: url("data:image/png;base64,AA") url(https://x.example/a.png) url(/abs.png) url(#frag) url(\'./b.png\'); }'
        out = rewrite_relative_urls(text, "themes/t")
        self.assertIn("url(\"data:image/png;base64,AA\")", out)
        self.assertIn("url(https://x.example/a.png)", out)
        self.assertIn("url(/abs.png)", out)
        self.assertIn("url(#frag)", out)
        self.assertIn("url('themes/t/b.png')", out)

    def test_bundle_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            css = self.make_tree(Path(tmp))
            first = build_app_bundle(css, self.APP_CSS, {"t1": "a{}\n", "t2": "b{}\n"})
            second = build_app_bundle(css, self.APP_CSS, {"t1": "a{}\n", "t2": "b{}\n"})
            self.assertEqual(first, second)


class AppBundleExportTests(unittest.TestCase):
    """The bundle as shipped in the app 102 export: it must load from css/ with no @import and no dead url()."""

    REPO = Path(__file__).resolve().parent.parent
    EXPORT_CSS = REPO / "applications/ut/shared-components/static-files/css"

    def test_shipped_bundle_has_no_import(self):
        bundle = (self.EXPORT_CSS / "app.bundle.css").read_text(encoding="utf-8")
        self.assertNotIn("@import", bundle)

    def test_every_relative_url_in_the_bundle_exists_under_css(self):
        bundle = (self.EXPORT_CSS / "app.bundle.css").read_text(encoding="utf-8")
        targets = [m.group("u") for m in URL_RE.finditer(bundle)]
        relative = [t for t in targets if not t.startswith(("data:", "http:", "https:", "//", "/", "#"))]
        self.assertTrue(relative, "expected the theme fonts and artwork to be referenced")
        missing = [t for t in relative if not (self.EXPORT_CSS / t).is_file()]
        self.assertEqual(missing, [])

    def test_application_loads_the_bundle_not_the_import_chain(self):
        application = (self.REPO / "applications/ut/application.apx").read_text(encoding="utf-8")
        self.assertIn("fileUrls: #APP_FILES#css/app.bundle.css", application)
        self.assertNotIn("#APP_FILES#css/app.css", application)
