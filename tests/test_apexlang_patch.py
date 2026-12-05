from pathlib import Path
import json
import shutil
import tempfile
import unittest

from lib.theme_factory.apexlang import (
    read_navigation_menu_style,
    remove_navigation_menu_style,
    apply_patch,
    canonical_digest,
    inspect_export,
    plan_install,
)
from lib.theme_factory.errors import PackageError


class NavigationStyleTests(unittest.TestCase):
    APP = "app X (\n    navigationMenu {\n        templateOptions: [\n            #DEFAULT#\n            %s\n        ]\n    }\n)\n"

    def test_read_and_remove_touch_only_the_navigation_menu_style(self):
        app = self.APP % "t-TreeNav--styleA"
        self.assertEqual(read_navigation_menu_style(app), "t-TreeNav--styleA")
        removed = remove_navigation_menu_style(app)
        self.assertIsNone(read_navigation_menu_style(removed))
        self.assertIn("#DEFAULT#", removed)
        self.assertIsNone(read_navigation_menu_style("app X (\n)\n"))


class ApexLangCompatibilityTests(unittest.TestCase):
    def test_public_surface_remains_available_from_facade(self):
        import lib.theme_factory.apexlang as apexlang

        public = {
            "InstalledPackage", "TargetExport", "InstallPatch", "strip_bootstrap_regions",
            "strip_switcher_entries", "list_is_static", "insert_switcher_entries",
            "build_bootstrap_html", "build_bootstrap_regions", "build_switcher_entries",
            "inspect_export", "read_registry_document", "read_install_state",
            "verify_package_ownership", "verify_runtime_ownership", "canonical_digest",
            "plan_install", "set_file_urls", "apply_navigation_menu_style",
            "theme_factory_projection", "apply_patch",
        }
        self.assertTrue(public.issubset(set(dir(apexlang))))


class ApexLangPatchTests(unittest.TestCase):
    def fixture_copy(self, name: str) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(Path("tests/fixtures/apexlang") / name, tmp / "app")
        return tmp / "app"

    def test_reads_supported_theme_boundary(self):
        target = inspect_export(self.fixture_copy("minimal"))
        self.assertEqual(
            (target.theme_number, target.base_theme, target.style),
            (42, "ut-26.1", "iris"),
        )

    def test_first_install_preserves_unregistered_manual_package(self):
        root = self.fixture_copy("with-existing-assets")
        css = root / "shared-components/static-files/theme-factory/packages/valid-basic/1.0.0/theme.css"
        css.parent.mkdir(parents=True)
        css.write_text("/* existing manually installed stylesheet */")
        with self.assertRaisesRegex(PackageError, "no installer ownership record"):
            plan_install(root, Path("tests/fixtures/packages/valid-basic"))
        self.assertEqual(css.read_text(), "/* existing manually installed stylesheet */")

    def test_install_preserves_existing_urls(self):
        root = self.fixture_copy("with-existing-assets")
        patch = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")
        app_rel = Path("application.apx")
        self.assertIn(app_rel, patch.after_files)
        self.assertIn("#APP_FILES#existing.css", patch.after_files[app_rel])
        self.assertIn("theme-factory/packages/valid-basic/1.0.0/theme.css", patch.after_files[app_rel])

    def test_ambiguous_css_block_fails(self):
        root = self.fixture_copy("ambiguous-css-block")
        with self.assertRaises(PackageError) as ctx:
            inspect_export(root)
        self.assertIn("multiple css {} blocks", str(ctx.exception))

    def test_no_page_zero_creates_page_zero_and_registers(self):
        root = self.fixture_copy("no-global-page")
        patch = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")
        app_rel = Path("application.apx")
        p0_rel = Path("pages/p00000-global-page.apx")
        self.assertIn("globalPage: 0", patch.after_files[app_rel])
        self.assertIn(p0_rel, patch.after_files)
        self.assertIn("Theme Factory Bootstrap", patch.after_files[p0_rel])

    def test_switcher_enable_and_disable_transitions(self):
        root = self.fixture_copy("with-existing-assets")
        # 1. Enable switcher
        patch_enable = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "enable")
        apply_patch(patch_enable)

        app_text = (root / "application.apx").read_text(encoding="utf-8")
        self.assertIn("theme-factory-runtime.js", app_text)
        nav_text = (root / "shared-components/navigation/lists/navigation-bar.apx").read_text(encoding="utf-8")
        self.assertIn("theme-factory-managed-switcher", nav_text)
        self.assertIn("theme-factory-choice-valid-basic", nav_text)
        self.assertIn("theme-factory-choice-iris", nav_text)

        # 2. Disable switcher
        patch_disable = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "disable")
        apply_patch(patch_disable)

        app_text2 = (root / "application.apx").read_text(encoding="utf-8")
        self.assertNotIn("theme-factory-runtime.js", app_text2)
        nav_text2 = (root / "shared-components/navigation/lists/navigation-bar.apx").read_text(encoding="utf-8")
        self.assertNotIn("theme-factory-managed-switcher", nav_text2)

    def test_server_preference_flag_on_kept_and_off(self):
        root = self.fixture_copy("with-existing-assets")
        package = Path("tests/fixtures/packages/valid-basic")
        p0 = root / "pages/p00000-global-page.apx"
        registry = root / "shared-components/static-files/theme-factory/runtime/registry.json"

        apply_patch(plan_install(root, package, "enable"))
        self.assertNotIn("P0_THEME_FACTORY_THEME", p0.read_text(encoding="utf-8"))  # off by default

        apply_patch(plan_install(root, package, "preserve", server_preference=True))
        on = p0.read_text(encoding="utf-8")
        self.assertEqual(on.count("pageItem P0_THEME_FACTORY_THEME ("), 1)
        self.assertIn("storage: user", on)
        self.assertTrue(json.loads(registry.read_text(encoding="utf-8"))["serverPreference"])

        apply_patch(plan_install(root, package, "preserve"))  # omitted: the registry keeps it on
        self.assertEqual(p0.read_text(encoding="utf-8").count("pageItem P0_THEME_FACTORY_THEME ("), 1)

        apply_patch(plan_install(root, package, "preserve", server_preference=False))
        self.assertNotIn("P0_THEME_FACTORY_THEME", p0.read_text(encoding="utf-8"))
        self.assertNotIn("serverPreference", json.loads(registry.read_text(encoding="utf-8")))

    def test_reinstall_idempotence(self):
        root = self.fixture_copy("minimal")
        patch1 = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")
        apply_patch(patch1)

        digest1 = canonical_digest(root)
        patch2 = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")
        apply_patch(patch2)
        digest2 = canonical_digest(root)

        self.assertEqual(digest1, digest2)

    def test_invalid_registry_fails_closed(self):
        root = self.fixture_copy("minimal")
        registry = root / "shared-components/static-files/theme-factory/runtime/registry.json"
        registry.parent.mkdir(parents=True)
        registry.write_text("{not-json", encoding="utf-8")

        with self.assertRaises(PackageError) as context:
            plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")

        self.assertIn("registry", str(context.exception).lower())

    def test_upgrade_refuses_tampered_owned_file(self):
        root = self.fixture_copy("minimal")
        first = plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")
        apply_patch(first)
        installed_css = root / "shared-components/static-files/theme-factory/packages/valid-basic/1.0.0/theme.css"
        installed_css.write_text("tampered", encoding="utf-8")

        with self.assertRaises(PackageError) as context:
            plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")

        self.assertIn("ownership", str(context.exception).lower())

    def test_reinstall_refuses_tampered_runtime_file(self):
        root = self.fixture_copy("minimal")
        apply_patch(plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve"))
        runtime = root / "shared-components/static-files/theme-factory/runtime/theme-factory-runtime.js"
        runtime.write_text("tampered", encoding="utf-8")

        with self.assertRaises(PackageError) as context:
            plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")

        self.assertIn("runtime ownership", str(context.exception).lower())

    def test_upgrade_deletes_prior_owned_version(self):
        root = self.fixture_copy("minimal")
        package = Path(tempfile.mkdtemp()) / "valid-basic"
        self.addCleanup(shutil.rmtree, package.parent)
        shutil.copytree(Path("tests/fixtures/packages/valid-basic"), package)
        apply_patch(plan_install(root, package, "preserve"))
        manifest = json.loads((package / "theme.json").read_text(encoding="utf-8"))
        manifest["version"] = "2.0.0"
        (package / "theme.json").write_text(json.dumps(manifest), encoding="utf-8")

        upgrade = plan_install(root, package, "preserve")
        old_version = root / "shared-components/static-files/theme-factory/packages/valid-basic/1.0.0"
        self.assertIn(old_version, upgrade.staged_deletions)

    def test_unmarked_managed_region_name_is_a_collision(self):
        root = self.fixture_copy("minimal")
        page_zero = root / "pages/p00000-global-page.apx"
        page_zero.write_text(
            page_zero.read_text(encoding="utf-8").replace(
                "\n)", "\n    region theme_factory_bootstrap ( name: User Region )\n)"
            ),
            encoding="utf-8",
        )

        with self.assertRaises(PackageError) as context:
            plan_install(root, Path("tests/fixtures/packages/valid-basic"), "preserve")

        self.assertIn("collision", str(context.exception).lower())

    def test_canonical_digest_stability_ignores_export_date(self):
        root = self.fixture_copy("minimal")
        d1 = canonical_digest(root)
        (root / "export.info").write_text("exportDate: 2026-09-15T12:00:00\n", encoding="utf-8")
        d2 = canonical_digest(root)
        self.assertEqual(d1, d2)

    def test_canonical_digest_detects_semantic_whitespace_changes(self):
        root = self.fixture_copy("minimal")
        before = canonical_digest(root)
        application = root / "application.apx"
        application.write_text(application.read_text(encoding="utf-8").replace("    name:", "        name:", 1), encoding="utf-8")
        self.assertNotEqual(before, canonical_digest(root))

    def test_canonical_digest_does_not_ignore_date_like_source_lines(self):
        root = self.fixture_copy("minimal")
        before = canonical_digest(root)
        application = root / "application.apx"
        application.write_text(application.read_text(encoding="utf-8") + "\n-- Date: <img src=x>\n", encoding="utf-8")
        self.assertNotEqual(before, canonical_digest(root))


class RuntimeEscapingTests(unittest.TestCase):
    """Package and registry text reaches an inline <script> and APEXLang; it must not escape either."""

    def test_script_json_cannot_close_the_script_or_form_a_substitution(self):
        from lib.theme_factory.apexlang_runtime import script_json
        rendered = script_json([{"title": "</script>&APP_USER."}])
        self.assertNotIn("<", rendered)
        self.assertNotIn("&", rendered)
        self.assertEqual(json.loads(rendered), [{"title": "</script>&APP_USER."}])

    def test_bootstrap_refuses_unsafe_default_theme(self):
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html
        self.assertIn('defaultTheme: "iris"', build_bootstrap_html("iris", False, "[]"))
        with self.assertRaises(PackageError):
            build_bootstrap_html('x";alert(1);//', False, "[]")

    def test_bootstrap_opt_in_features(self):
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html
        html = build_bootstrap_html("linen", True, "[]", hash_links=True)
        self.assertIn("theme=([a-z0-9-]{1,40})", html)
        # the pre-release "app.theme" key migration was removed from the generator: nothing reads it any more
        self.assertNotIn("app.theme", html)
        self.assertNotIn("legacy", html)

    def write_registry(self, payload: dict) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        registry = tmp / "shared-components/static-files/theme-factory/runtime/registry.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps(payload), encoding="utf-8")
        return tmp

    def registry_theme(self, **overrides) -> dict:
        theme = {"name": "linen", "title": "Linen", "version": "1.1.0", "className": "app-theme-linen",
                 "stylesheetUrl": "#APP_FILES#theme-factory/packages/linen/1.1.0/theme.css", "files": {}}
        theme.update(overrides)
        return theme

    def test_registry_default_must_be_iris_or_an_installed_theme(self):
        from lib.theme_factory.apexlang import read_install_state
        ok = self.write_registry({"themes": [self.registry_theme()], "defaultTheme": "linen"})
        self.assertEqual(read_install_state(ok)[1], "linen")
        for default in ('linen";alert(1);//', "cobalt-press"):
            bad = self.write_registry({"themes": [self.registry_theme()], "defaultTheme": default})
            with self.assertRaises(PackageError, msg=default):
                read_install_state(bad)

    def test_registry_title_is_validated(self):
        from lib.theme_factory.apexlang import read_install_state
        bad = self.write_registry({"themes": [self.registry_theme(title="Linen\n    )")], "defaultTheme": "linen"})
        with self.assertRaises(PackageError):
            read_install_state(bad)


if __name__ == "__main__":
    unittest.main()


class RealShapeTargetTests(unittest.TestCase):
    """Targets shaped like real SQLcl 26.2 exports (lists.apx, comment-free re-exports)."""

    PACKAGE = Path("tests/fixtures/packages/valid-basic")

    def fixture_copy(self, name: str = "real-shape") -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(Path("tests/fixtures/apexlang") / name, tmp / "app")
        return tmp / "app"

    def install_and_reexport(self, root: Path, mode: str = "preserve") -> None:
        from tests.fixtures.bin.apexlang_roundtrip import simulate_export
        apply_patch(plan_install(root, self.PACKAGE, mode))
        simulate_export(root)

    def test_reinstall_after_real_reexport_owns_its_regions(self):
        root = self.fixture_copy()
        self.install_and_reexport(root)
        page_zero = root / "pages/p00000-global-page.apx"
        self.assertNotIn("APEX_THEME_FACTORY_MANAGED:BEGIN", page_zero.read_text(encoding="utf-8"))

        patch = plan_install(root, self.PACKAGE, "preserve")
        after = patch.after_files[Path("pages/p00000-global-page.apx")]
        self.assertEqual(after.count("region theme_factory_bootstrap ("), 1)
        self.assertEqual(after.count("region theme_factory_bootstrap_dialog ("), 1)
        self.assertIn("region business-global-banner (", after)

    def test_unrelated_region_named_like_ours_is_still_a_collision(self):
        root = self.fixture_copy()
        page_zero = root / "pages/p00000-global-page.apx"
        page_zero.write_text(
            page_zero.read_text(encoding="utf-8").replace(
                "\n)\n", "\n    region theme_factory_bootstrap (\n        name: Theme Factory Bootstrap\n        type: staticContent\n        source {\n            htmlCode: <p>user content</p>\n        }\n    )\n)\n"
            ),
            encoding="utf-8",
        )
        with self.assertRaises(PackageError) as context:
            plan_install(root, self.PACKAGE, "preserve")
        self.assertIn("collision", str(context.exception).lower())

    def test_switcher_entries_land_in_lists_apx_with_valid_grammar(self):
        root = self.fixture_copy()
        patch = plan_install(root, self.PACKAGE, "enable")
        lists = patch.after_files[Path("shared-components/lists.apx")]
        self.assertIn("entry theme-factory-switcher-parent (", lists)
        self.assertIn("entry theme-factory-choice-valid-basic (", lists)
        self.assertIn("entry theme-factory-choice-iris (", lists)
        self.assertIn("parentEntry: @theme-factory-switcher-parent", lists)
        self.assertIn("2: theme-factory-managed-switcher", lists)
        self.assertNotIn("cssClasses", lists)
        self.assertNotIn("APEX_THEME_FACTORY_MANAGED", lists)
        # entries must be inside the navigation-bar list, not the navigation menu
        nav_bar_start = lists.index("list navigation-bar (")
        nav_menu_start = lists.index("list navigation-menu (")
        parent_pos = lists.index("entry theme-factory-switcher-parent (")
        self.assertTrue(nav_bar_start < parent_pos and (parent_pos < nav_menu_start or nav_menu_start < nav_bar_start))

    def test_switcher_creates_javascript_block_when_absent(self):
        root = self.fixture_copy()
        patch = plan_install(root, self.PACKAGE, "enable")
        app = patch.after_files[Path("application.apx")]
        self.assertIn("#APP_FILES#theme-factory/runtime/theme-factory-runtime.js", app)
        self.assertEqual(app.count("javaScript {"), 1)

    def test_switcher_entries_survive_reexport_and_are_regenerated_once(self):
        root = self.fixture_copy()
        self.install_and_reexport(root, "enable")
        patch = plan_install(root, self.PACKAGE, "enable")
        lists = patch.after_files[Path("shared-components/lists.apx")]
        self.assertEqual(lists.count("entry theme-factory-switcher-parent ("), 1)
        self.assertEqual(lists.count("entry theme-factory-choice-iris ("), 1)

    def test_disable_after_enable_removes_switcher_entries_and_runtime_url(self):
        root = self.fixture_copy()
        self.install_and_reexport(root, "enable")
        patch = plan_install(root, self.PACKAGE, "disable")
        self.assertNotIn("theme-factory-", patch.after_files[Path("shared-components/lists.apx")])
        self.assertNotIn("theme-factory-runtime.js", patch.after_files[Path("application.apx")])

    def test_switcher_refuses_sql_query_navigation_bar(self):
        root = self.fixture_copy()
        lists = root / "shared-components/lists.apx"
        text = lists.read_text(encoding="utf-8")
        head, tail = text.split("list navigation-bar (\n    name: Navigation Bar\n", 1)
        body_end = tail.index("\n)\n")
        text = head + "list navigation-bar (\n    name: Navigation Bar\n    source {\n        type: sqlQuery\n        sqlQuery:\n            ```sql\n            select 1 from dual\n            ```\n    }\n" + tail[body_end:]
        lists.write_text(text, encoding="utf-8")
        with self.assertRaises(PackageError) as context:
            plan_install(root, self.PACKAGE, "enable")
        self.assertIn("MANUAL-INSTALL.md", str(context.exception))

    def test_theme_file_is_resolved_from_current_theme(self):
        root = self.fixture_copy()
        legacy = root / "shared-components/themes/legacy/theme.apx"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("theme legacy (\n    name: Legacy\n    themeNumber: 1\n    baseTheme: ut-24.2\n)\n", encoding="utf-8")
        target = inspect_export(root)
        self.assertEqual(target.theme_number, 42)

    def test_ambiguous_theme_without_current_theme_is_refused(self):
        root = self.fixture_copy()
        legacy = root / "shared-components/themes/legacy/theme.apx"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("theme legacy (\n    name: Legacy\n    themeNumber: 42\n    baseTheme: ut-26.1\n)\n", encoding="utf-8")
        app = root / "application.apx"
        app.write_text(app.read_text(encoding="utf-8").replace("        currentTheme: @universal-theme\n", ""), encoding="utf-8")
        with self.assertRaises(PackageError) as context:
            inspect_export(root)
        self.assertIn("theme", str(context.exception).lower())

    def styled_package(self) -> Path:
        package = Path(tempfile.mkdtemp()) / "valid-basic"
        self.addCleanup(shutil.rmtree, package.parent)
        shutil.copytree(self.PACKAGE, package)
        manifest = json.loads((package / "theme.json").read_text(encoding="utf-8"))
        manifest["templateOptions"] = {"navigationMenuStyle": "t-TreeNav--styleB"}
        (package / "theme.json").write_text(json.dumps(manifest), encoding="utf-8")
        return package

    def test_navigation_menu_style_from_manifest_replaces_existing_style(self):
        root = self.fixture_copy()
        patch = plan_install(root, self.styled_package(), "preserve")
        app = patch.after_files[Path("application.apx")]
        self.assertIn("t-TreeNav--styleB", app)
        self.assertNotIn("t-TreeNav--styleA", app)
        self.assertIn("js-defaultCollapsed", app)

    def test_navigation_menu_style_is_skipped_without_side_navigation_template(self):
        root = self.fixture_copy()
        app_file = root / "application.apx"
        app_file.write_text(
            app_file.read_text(encoding="utf-8").replace("listTemplate: @/side-navigation-menu", "listTemplate: @/top-navigation-menu"),
            encoding="utf-8",
        )
        patch = plan_install(root, self.styled_package(), "preserve")
        self.assertIn("t-TreeNav--styleA", patch.after_files[Path("application.apx")])

    def test_projection_is_stable_across_real_reexport(self):
        from lib.theme_factory.apexlang import theme_factory_projection
        from tests.fixtures.bin.apexlang_roundtrip import simulate_export
        root = self.fixture_copy()
        apply_patch(plan_install(root, self.PACKAGE, "enable"))
        staged = theme_factory_projection(root)
        simulate_export(root)
        self.assertEqual(staged, theme_factory_projection(root))
        self.assertIn("valid-basic", json.dumps(staged))

    def test_projection_detects_unrelated_static_file_change(self):
        from lib.theme_factory.apexlang import theme_factory_projection
        root = self.fixture_copy()
        apply_patch(plan_install(root, self.PACKAGE, "preserve"))
        before = theme_factory_projection(root)
        (root / "shared-components/static-files/css/business-brand.css").write_text("changed", encoding="utf-8")
        self.assertNotEqual(before, theme_factory_projection(root))

    def test_source_theme_directory_is_refused_without_writing_into_it(self):
        root = self.fixture_copy()
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent)
        source = parent / "valid-basic"  # load_manifest requires the directory to carry the theme name
        source.mkdir()
        shutil.copy(self.PACKAGE / "theme.json", source / "theme.json")
        with self.assertRaises(PackageError) as context:
            plan_install(root, source, "preserve")
        self.assertIn("theme.css", str(context.exception))
        self.assertFalse((source / "theme.css").exists())


class EmptyApplicationTargetTests(unittest.TestCase):
    """A consumer with no CSS/JS URLs, no static files and no Global Page (real minimal consumer 9010)."""

    PACKAGE = Path("tests/fixtures/packages/valid-basic")

    def fixture_copy(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(Path("tests/fixtures/apexlang/empty-app"), tmp / "app")
        return tmp / "app"

    def lint(self, root: Path) -> list:
        import subprocess, sys
        result = subprocess.run([sys.executable, "tests/fixtures/bin/apexlang_lint.py", str(root)], capture_output=True, text=True)
        return [] if result.returncode == 0 else result.stdout.splitlines()

    def test_disabling_the_switcher_removes_an_otherwise_empty_javascript_block(self):
        from tests.fixtures.bin.apexlang_roundtrip import simulate_export
        root = self.fixture_copy()
        apply_patch(plan_install(root, self.PACKAGE, "enable"))
        simulate_export(root)
        apply_patch(plan_install(root, self.PACKAGE, "disable"))
        app = (root / "application.apx").read_text(encoding="utf-8")
        self.assertNotIn("javaScript {", app)
        self.assertNotIn("fileUrls: []", app)
        self.assertEqual(self.lint(root), [])

    def test_uninstalling_the_only_package_leaves_no_empty_blocks_or_dangling_file_entries(self):
        from tests.fixtures.bin.apexlang_roundtrip import simulate_export
        from lib.theme_factory.uninstall import plan_and_apply_uninstall
        root = self.fixture_copy()
        apply_patch(plan_install(root, self.PACKAGE, "enable"))
        simulate_export(root)  # theme entries now sit at line 1 of static-files.apx
        plan_and_apply_uninstall(root, "valid-basic")
        app = (root / "application.apx").read_text(encoding="utf-8")
        self.assertNotIn("css {", app)
        self.assertNotIn("javaScript {", app)
        # pitfall 3.4: a component file with no components must be deleted, not left empty
        self.assertFalse((root / "shared-components/static-files.apx").exists())
        self.assertFalse((root / "shared-components/static-files").exists())
        self.assertEqual(self.lint(root), [])

    def test_install_creates_page_zero_named_global_page_and_registers_it(self):
        root = self.fixture_copy()
        patch = plan_install(root, self.PACKAGE, "preserve")
        self.assertIn(Path("pages/p00000-global-page.apx"), patch.after_files)
        self.assertIn("name: Global Page", patch.after_files[Path("pages/p00000-global-page.apx")])
        self.assertIn("globalPage: 0", patch.after_files[Path("application.apx")])

    def test_find_matching_brace_handles_apostrophes_in_unquoted_text(self):
        from lib.theme_factory.apexlang_parser import _find_matching_brace
        sample = """entry test (
    label: Test
    userDefinedAttributes {
        1: Toggle the visibility of a region's content.
    }
)"""
        close = _find_matching_brace(sample, sample.find("("))
        self.assertEqual(close, len(sample) - 1)


class FileBlockParserTests(unittest.TestCase):
    """One balanced `file "..." ( ... )` parser serves install, uninstall and sync_static."""

    TEXT = (
        'file "keep/a.css" (\n    mimeType: text/css\n)\n\n'
        'file "theme-factory/packages/x/1/theme.css" (\n    mimeType: text/css\n'
        '    note: see (the) docs\n    other: "a ) b"\n    charSet: utf-8\n)\n\n'
        'file "keep/b.js" (\n    mimeType: text/javascript\n)\n'
    )

    def test_a_paren_inside_a_body_does_not_end_the_block(self):
        from lib.theme_factory.apexlang_parser import iter_file_blocks
        blocks = {path: block for _s, _e, path, block in iter_file_blocks(self.TEXT)}
        self.assertEqual(list(blocks), ["keep/a.css", "theme-factory/packages/x/1/theme.css", "keep/b.js"])
        self.assertTrue(blocks["theme-factory/packages/x/1/theme.css"].endswith("charSet: utf-8\n)"))

    def test_all_three_operations_agree_and_remove_then_reinsert_round_trips(self):
        import tempfile
        from lib.theme_factory.apexlang_parser import remove_file_blocks
        from lib.theme_factory.static_files import file_block
        from lib.theme_factory.sync_static import _reconcile_block, _remove_block
        from lib.theme_factory.uninstall import _remove_theme_from_static_files

        owned = "theme-factory/packages/x/1/theme.css"
        expected = 'file "keep/a.css" (\n    mimeType: text/css\n)\n\nfile "keep/b.js" (\n    mimeType: text/javascript\n)\n'
        self.assertEqual(remove_file_blocks(self.TEXT, lambda path: path == owned), expected)
        self.assertEqual(_remove_block(self.TEXT, owned), expected)
        with tempfile.TemporaryDirectory() as tmp:
            apx = Path(tmp) / "static-files.apx"
            apx.write_text(self.TEXT, encoding="utf-8")
            _remove_theme_from_static_files(apx, "theme-factory/packages/x/")
            self.assertEqual(apx.read_text(encoding="utf-8"), expected)
        # reinsert: a stale block (with a paren in its body) is replaced, never half-removed
        text, status = _reconcile_block(self.TEXT, owned)
        self.assertEqual(status, "changed")
        self.assertEqual(text.count(owned), 1)
        self.assertIn(file_block(owned), text)
        self.assertNotIn("note: see", text)
        again, status = _reconcile_block(text, owned)
        self.assertEqual((again, status), (text, "same"))
        self.assertEqual(_remove_block(text, owned), expected)

    def test_unbalanced_block_is_a_typed_error(self):
        from lib.theme_factory.apexlang_parser import remove_file_blocks
        with self.assertRaises(PackageError):
            remove_file_blocks('file "a" (\n    mimeType: x\n', lambda path: True)

    def test_export_without_a_closing_paren_is_refused_with_exit_code_3(self):
        from lib.theme_factory.apexlang_parser import last_close_paren
        with self.assertRaises(PackageError) as refused:
            last_close_paren("page 0 \n name: x", "Page 0")
        self.assertEqual(refused.exception.exit_code, 3)
