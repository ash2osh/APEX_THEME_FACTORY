"""A custom Universal Theme style built on Iris is accepted like stock Iris, and --default-theme picks the default."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest

from lib.theme_factory.apexlang import apply_patch, inspect_export, plan_install
from lib.theme_factory.apexlang_state import read_install_state, resolve_theme_style
from lib.theme_factory.errors import PackageError

PACKAGE = Path("tests/fixtures/packages/valid-basic")

CUSTOM_THEME = """theme universal-theme (
    name: Universal Theme
    themeNumber: 42
    baseTheme: ut-26.1
    style {
        currentThemeStyle: @%(alias)s
    }

    style %(alias)s (
        name: %(alias)s
        css {
            fileUrls: #APP_FILES#brand#MIN#.css
        }
        themeRollerAttributes {
            inputParameterFileUrls: #THEME_FILES#less/theme/%(less)s.less
            outputCssFileUrl: #THEME_DB_FILES#123.css
        }
    )
)
"""


def custom_theme(alias="brand-iris", less="Iris"):
    return CUSTOM_THEME % {"alias": alias, "less": less}


class ResolveThemeStyleTests(unittest.TestCase):
    def test_stock_iris(self):
        self.assertEqual(resolve_theme_style("style {\n currentThemeStyle: @/iris\n}"), ("iris", None))

    def test_stock_vita_is_not_iris(self):
        self.assertEqual(resolve_theme_style("style {\n currentThemeStyle: @/vita\n}"), ("vita", None))

    def test_custom_style_on_iris(self):
        self.assertEqual(resolve_theme_style(custom_theme()), ("iris", "brand-iris"))

    def test_custom_style_on_vita_is_refused(self):
        self.assertEqual(resolve_theme_style(custom_theme(less="Vita")), ("", "brand-iris"))

    def test_custom_style_without_its_block_is_refused(self):
        text = "style {\n currentThemeStyle: @missing\n}\nstyle other (\n inputParameterFileUrls: #THEME_FILES#less/theme/Iris.less\n)"
        self.assertEqual(resolve_theme_style(text), ("", "missing"))

    def test_comments_are_stripped_before_matching(self):
        text = (
            "// currentThemeStyle: @/iris\n"
            "style {\n"
            "    // currentThemeStyle: @/iris\n"
            "    currentThemeStyle: @brand-vita\n"
            "}\n"
            "style brand-vita (\n"
            "    // inputParameterFileUrls: #THEME_FILES#less/theme/Iris.less\n"
            "    inputParameterFileUrls: #THEME_FILES#less/theme/Vita.less\n"
            ")\n"
        )
        self.assertEqual(resolve_theme_style(text), ("", "brand-vita"))

    def test_current_theme_style_scoped_to_top_level_style_block(self):
        text = (
            "style other (\n"
            "    currentThemeStyle: @/iris\n"
            ")\n"
            "style {\n"
            "    currentThemeStyle: @/vita\n"
            "}\n"
        )
        self.assertEqual(resolve_theme_style(text), ("vita", None))

    def test_rejects_iris_less_suffix_variants(self):
        for suffix in (".bak", "-custom"):
            with self.subTest(suffix=suffix):
                text = custom_theme(less=f"Iris.less{suffix}").replace(".less.less", ".less")
                self.assertEqual(resolve_theme_style(text), ("", "brand-iris"))

    def test_quoted_alias_quoted_url_and_multi_entry_input_urls(self):
        text = (
            'style {\n'
            '    currentThemeStyle: @"brand-iris"\n'
            '}\n'
            'style "brand-iris" (\n'
            '    themeRollerAttributes {\n'
            '        inputParameterFileUrls: [\n'
            '            "#THEME_FILES#less/theme/extra.less"\n'
            '            "#THEME_FILES#less/theme/Iris.less"\n'
            '        ]\n'
            '    }\n'
            ')\n'
        )
        self.assertEqual(resolve_theme_style(text), ("iris", "brand-iris"))


class CustomIrisInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def fixture(self, theme_text=None):
        root = self.tmp / "app"
        shutil.copytree(Path("tests/fixtures/apexlang/minimal"), root)
        if theme_text is not None:
            (root / "shared-components/themes/universal-theme/theme.apx").write_text(theme_text, encoding="utf-8")
        return root

    def test_inspect_accepts_custom_iris_style(self):
        target = inspect_export(self.fixture(custom_theme()))
        self.assertEqual(target.style, "iris")
        self.assertEqual(target.style_alias, "brand-iris")

    def test_inspect_refuses_custom_vita_style(self):
        with self.assertRaises(PackageError) as ctx:
            inspect_export(self.fixture(custom_theme(less="Vita")))
        self.assertEqual(ctx.exception.exit_code, 3)
        self.assertIn("brand-iris", str(ctx.exception))

    def test_install_on_custom_style_keeps_the_style(self):
        root = self.fixture(custom_theme())
        apply_patch(plan_install(root, PACKAGE, "preserve"))
        theme = (root / "shared-components/themes/universal-theme/theme.apx").read_text(encoding="utf-8")
        self.assertIn("currentThemeStyle: @brand-iris", theme)
        self.assertEqual(inspect_export(root).style_alias, "brand-iris")

    def test_default_theme_iris_keeps_the_app_style_as_default(self):
        root = self.fixture(custom_theme())
        apply_patch(plan_install(root, PACKAGE, "preserve", default_theme="iris"))
        packages, default, _ = read_install_state(root)
        self.assertEqual(default, "iris")
        self.assertEqual(len(packages), 1)

    def test_default_theme_omitted_is_the_package(self):
        root = self.fixture()
        apply_patch(plan_install(root, PACKAGE, "preserve"))
        name = json.loads((PACKAGE / "theme.json").read_text(encoding="utf-8"))["name"]
        self.assertEqual(read_install_state(root)[1], name)

    def test_unknown_default_theme_is_refused(self):
        with self.assertRaises(PackageError):
            plan_install(self.fixture(), PACKAGE, "preserve", default_theme="not-installed")


class DescribeTests(unittest.TestCase):
    def test_summary_names_the_chosen_default(self):
        from types import SimpleNamespace
        from lib.theme_factory.install import _describe
        items = [SimpleNamespace(name="linen", version="1.0.0"), SimpleNamespace(name="citrus-pop", version="1.0.0")]
        self.assertIn("(default 'citrus-pop')", _describe(items))
        self.assertIn("(default 'iris')", _describe(items, "iris"))
        self.assertNotIn("default", _describe(items[:1]))
        self.assertIn("(default 'iris')", _describe(items[:1], "iris"))


if __name__ == "__main__":
    unittest.main()
