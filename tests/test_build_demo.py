import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from lib.theme_factory.errors import PackageError
from tools.build_demo import DEMO_ALIAS, build, demo_application, demo_lists, main

ROOT = Path(__file__).resolve().parent.parent


class BuildDemoTests(unittest.TestCase):
    def test_zip_is_rebranded_resalted_and_leaves_the_source_alone(self):
        source = (ROOT / "applications/ut/application.apx").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = build(Path(tmp), salt="ABC123")
            self.assertTrue(zip_path.with_name(zip_path.name + ".sha256").is_file())
            with zipfile.ZipFile(zip_path) as archive:
                names = set(archive.namelist())
                application = archive.read("application.apx").decode("utf-8")
                global_page = archive.read("pages/p00000-global-page.apx").decode("utf-8")
                gallery = archive.read("pages/p00405-themes.apx").decode("utf-8")
                lists = archive.read("shared-components/lists.apx").decode("utf-8")
                deployment = json.loads(archive.read("deployments/default.json"))
                airports = archive.read("supporting-objects/install-scripts/create-airports-table.sql").decode("utf-8")
        self.assertIn("application.apx", names, "application files sit at the top of the ZIP")
        self.assertNotIn("theme-factory.json", names)
        self.assertTrue(any(name.endswith("carbon-volt/theme.css") for name in names))
        self.assertTrue(application.startswith(f"app {DEMO_ALIAS} ("))
        self.assertIn("checksumSalt: ABC123", application)
        self.assertNotIn("runtimeApiUsage", application)
        self.assertRegex(application, r"homeUrl: \{\s+page: 405")
        self.assertIn("not affiliated", global_page)
        self.assertIn("github.com", gallery)
        self.assertNotIn("id", deployment["app"])
        self.assertIn("nls_date_format='MM/DD/YYYY'", airports)
        self.assertNotIn("'Theme Version' label", lists)
        self.assertNotIn("entry theme-factory-lifecycle", lists)
        self.assertIn("'Theme' label", lists, "the theme switcher stays")
        self.assertEqual(source, (ROOT / "applications/ut/application.apx").read_text(encoding="utf-8"))

    def test_cli_keeps_hosted_app_id_out_of_portable_demo(self):
        source_deployment = ROOT / "applications/ut/deployments/default.json"
        with tempfile.TemporaryDirectory() as tmp:
            for flags, expected_id in (([], None), (["--app-id", "94659"], 94659)):
                with self.subTest(flags=flags):
                    self.assertEqual(main(["--output-dir", tmp, *flags]), 0)
                    with zipfile.ZipFile(Path(tmp) / "theme-factory-demo.zip") as archive:
                        deployment = json.loads(archive.read("deployments/default.json"))
                    self.assertEqual(deployment["app"].get("id"), expected_id)
        self.assertEqual(json.loads(source_deployment.read_text())["app"]["id"], 102)

    def test_an_unexpected_source_fails_instead_of_shipping_unchanged(self):
        with self.assertRaises(PackageError):
            demo_application("app X (\n)\n", "SALT")
        with self.assertRaises(PackageError):
            demo_lists("list navigation-bar (\n)\n")


if __name__ == "__main__":
    unittest.main()
