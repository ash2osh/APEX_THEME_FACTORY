"""End-to-end lifecycle against a target shaped like a real SQLcl export.

The fake `sql` re-exports through the SQLcl formatting simulator, so every step after the
first import sees comment-free, re-indented, re-sorted APEXLang — the shapes that broke the
2026-09-15 installer on real consumers (marker regression, byte-digest post-check).
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from lib.theme_factory.static_files import file_block
from lib.theme_factory.archive import build_package_from_root
from lib.theme_factory.apexlang import inspect_export, read_install_state


class RealShapeLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent
        cls.shared_tmp = Path(tempfile.mkdtemp())
        os.environ["THEME_FACTORY_ALLOW_DIRTY"] = "1"
        cls.packages = {}
        for name in ("linen", "solarized-dark"):
            zip_path = build_package_from_root(cls.repo_root, cls.repo_root / f"sample-themes/{name}", cls.shared_tmp / "dist")
            extract_root = cls.shared_tmp / f"pkg-{name}"
            with zipfile.ZipFile(zip_path) as archive:
                archive.extractall(extract_root)
            cls.packages[name] = next(extract_root.iterdir())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.shared_tmp, ignore_errors=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.backups = self.tmp / "backups"
        self.state_file = self.tmp / "fake-sql-state.txt"
        fake_bin = str((Path(__file__).resolve().parent / "fixtures/bin").resolve())
        self.env = os.environ.copy()
        self.env["PATH"] = f"{fake_bin}{os.pathsep}{self.env.get('PATH', '')}"
        self.env["FAKE_SQL_MODE"] = "success"
        self.env["FAKE_SQL_FIXTURE"] = "real-shape"
        self.env["FAKE_SQL_STATE_FILE"] = str(self.state_file)

    def cli(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
        backup_flag = [] if args[0] == "restore" else ["--backup-dir", str(self.backups)]
        return subprocess.run(
            [sys.executable, "-m", "lib.theme_factory.cli", *args, "--connection", "demo", "--workspace", "DEMO",
             "--app-id", "314", *backup_flag],
            input=stdin, text=True, capture_output=True, env=self.env, check=False, cwd=self.repo_root,
        )

    def install(self, name: str, *flags: str) -> subprocess.CompletedProcess:
        return self.cli("install", "--package-root", str(self.packages[name]), *flags, "--apply", stdin="314\n")

    def install_root(self, package_root: Path, *flags: str) -> subprocess.CompletedProcess:
        return self.cli("install", "--package-root", str(package_root), *flags, "--apply", stdin="314\n")

    def current_export(self) -> Path:
        # The fake sql "imports" by remembering the staged directory; the export that a
        # later SQLcl call would produce is that directory passed through the simulator.
        staged = Path(self.state_file.read_text(encoding="utf-8").strip())
        export = self.tmp / f"export-{len(list(self.tmp.iterdir()))}"
        shutil.copytree(staged, export)
        subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "fixtures/bin/apexlang_roundtrip.py"), str(export)], check=True)
        return export

    def test_install_reinstall_coexist_switch_uninstall_restore(self):
        fixture = self.repo_root / "tests/fixtures/apexlang/real-shape"
        unrelated_before = {
            path.relative_to(fixture).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in fixture.rglob("*") if path.is_file() and path.suffix != ".apx"
        }

        # 1. install linen with the switcher into a comment-free real-shaped target
        result = self.install("linen", "--with-switcher", "--background-patterns", "off")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("Status: IMPORTED", result.stdout)
        export = self.current_export()
        self.assertNotIn("APEX_THEME_FACTORY_MANAGED:BEGIN", (export / "pages/p00000-global-page.apx").read_text(encoding="utf-8"))
        lists = (export / "shared-components/lists.apx").read_text(encoding="utf-8")
        self.assertIn("entry theme-factory-switcher-parent (", lists)
        self.assertIn("entry theme-factory-choice-linen (", lists)
        self.assertIn("#APP_FILES#theme-factory/runtime/theme-factory-runtime.js", inspect_export(export).javascript_urls)

        # 2. reinstall is idempotent and does not duplicate anything
        result = self.install("linen")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        export = self.current_export()
        page_zero = (export / "pages/p00000-global-page.apx").read_text(encoding="utf-8")
        self.assertEqual(page_zero.count("backgroundPatterns: false"), 2)
        self.assertEqual(page_zero.count("region theme_factory_bootstrap ("), 1)
        self.assertEqual(page_zero.count("region theme_factory_bootstrap_dialog ("), 1)
        self.assertEqual(page_zero.count("region business-global-banner ("), 1)
        self.assertEqual((export / "shared-components/lists.apx").read_text(encoding="utf-8").count("entry theme-factory-switcher-parent ("), 1)

        # 3. a second single-theme package coexists and the switcher lists both
        result = self.install("solarized-dark")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        export = self.current_export()
        packages, default_theme, switcher_enabled = read_install_state(export)
        self.assertEqual(sorted(package.name for package in packages), ["linen", "solarized-dark"])
        self.assertEqual(default_theme, "solarized-dark")
        self.assertTrue(switcher_enabled)
        lists = (export / "shared-components/lists.apx").read_text(encoding="utf-8")
        self.assertIn("entry theme-factory-choice-solarized-dark (", lists)
        self.assertIn("entry theme-factory-choice-linen (", lists)
        css_urls = inspect_export(export).css_urls
        self.assertIn("#APP_FILES#css/business-brand.css", css_urls)
        self.assertEqual(len([url for url in css_urls if "theme-factory/packages" in url]), 2)

        # 4. disabling the switcher removes entries and runtime URL, keeps both packages
        result = self.install("linen", "--without-switcher")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        export = self.current_export()
        self.assertNotIn("theme-factory-", (export / "shared-components/lists.apx").read_text(encoding="utf-8"))
        self.assertNotIn("theme-factory-runtime.js", " ".join(inspect_export(export).javascript_urls))

        # 5. uninstall the default package: the other one becomes default
        result = self.cli("uninstall", "--theme", "linen", "--apply", stdin="314\n")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("Status: UNINSTALLED", result.stdout)
        export = self.current_export()
        packages, default_theme, _ = read_install_state(export)
        self.assertEqual((export / "pages/p00000-global-page.apx").read_text().count("backgroundPatterns: false"), 2)
        self.assertEqual([package.name for package in packages], ["solarized-dark"])
        self.assertEqual(default_theme, "solarized-dark")
        self.assertIn("region theme_factory_bootstrap (", (export / "pages/p00000-global-page.apx").read_text(encoding="utf-8"))

        # 6. uninstall the last package: no Theme Factory trace remains, unrelated content intact
        result = self.cli("uninstall", "--theme", "solarized-dark", "--apply", stdin="314\n")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        export = self.current_export()
        self.assertFalse((export / "shared-components/static-files/theme-factory").exists())
        self.assertNotIn("theme-factory", (export / "application.apx").read_text(encoding="utf-8"))
        self.assertNotIn("theme-factory", (export / "shared-components/static-files.apx").read_text(encoding="utf-8"))
        page_zero = (export / "pages/p00000-global-page.apx").read_text(encoding="utf-8")
        self.assertNotIn("theme_factory", page_zero)
        self.assertIn("region business-global-banner (", page_zero)
        unrelated_after = {
            path.relative_to(export).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in export.rglob("*") if path.is_file() and path.suffix != ".apx"
        }
        self.assertEqual(unrelated_after, unrelated_before)

        # 7. restore the very first backup after confirming what it will discard
        first_backup = sorted(self.backups.rglob("target.json"))[0].parent
        metadata = json.loads((first_backup / "target.json").read_text(encoding="utf-8"))
        self.assertIn("postOperationDigest", metadata)
        # the application has moved on since that backup: restore must refuse by default
        result = self.cli("restore", "--backup", str(first_backup), "--apply", stdin="314\n")
        self.assertEqual(result.returncode, 7, result.stderr + result.stdout)
        self.assertIn("changed since", result.stderr + result.stdout)
        # ...and proceed only when the operator explicitly accepts discarding later changes
        result = self.cli("restore", "--backup", str(first_backup), "--discard-later-changes", "--apply", stdin="314\n")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("Status: RESTORED", result.stdout)
        export = self.current_export()
        self.assertFalse((export / "shared-components/static-files/theme-factory").exists())

    def test_install_and_uninstall_preserve_unrelated_assets_with_theme_factory_substring(self):
        fixture = self.tmp / "fixture-with-lookalike-path"
        shutil.copytree(self.repo_root / "tests/fixtures/apexlang/real-shape", fixture)
        app_file = fixture / "application.apx"
        assets = ("branding/theme-factory/packages/linen/report.css", "branding/theme-factory/runtime/business.css")
        urls = ["#APP_FILES#css/business-brand.css", *("#APP_FILES#" + path for path in assets)]
        app_file.write_text(app_file.read_text().replace(
            "fileUrls: #APP_FILES#css/business-brand.css",
            "fileUrls: [\n            " + "\n            ".join(urls) + "\n        ]",
        ))
        with (fixture / "shared-components/static-files.apx").open("a", encoding="utf-8") as registrations:
            for path in assets:
                registrations.write("\n" + file_block(path) + "\n")
                asset = fixture / "shared-components/static-files" / path
                asset.parent.mkdir(parents=True, exist_ok=True)
                asset.write_text("/* customer-owned stylesheet */\n")
        self.env["FAKE_SQL_FIXTURE_DIR"] = str(fixture)

        for operation in ("install", "uninstall"):
            args = ["--package-root", str(self.packages["linen"])] if operation == "install" else ["--theme", "linen"]
            result = self.cli(operation, *args, "--apply", stdin="314\n")
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            export = self.current_export()
            target = inspect_export(export)
            for path in assets:
                self.assertIn("#APP_FILES#" + path, target.css_urls, operation)
                self.assertIn(f'file "{path}"', target.static_files_file.read_text(), operation)
                self.assertEqual((export / "shared-components/static-files" / path).read_text(),
                                 "/* customer-owned stylesheet */\n", operation)
        absent = self.cli("uninstall", "--theme", "linen", "--apply", stdin="314\n")
        self.assertEqual(absent.returncode, 0, absent.stderr + absent.stdout)
        self.assertIn("ALREADY_ABSENT", absent.stdout)

    def test_same_version_reinstall_requires_identical_contents_before_import(self):
        package_root = self.tmp / self.packages["linen"].name
        shutil.copytree(self.packages["linen"], package_root)

        first = self.install_root(package_root)
        self.assertEqual(first.returncode, 0, first.stderr + first.stdout)
        self.assertIn("Status: IMPORTED", first.stdout)
        identical = self.install_root(package_root)
        self.assertEqual(identical.returncode, 0, identical.stderr + identical.stdout)
        self.assertIn("Status: IMPORTED", identical.stdout)

        export = self.current_export()
        packages, _, _ = read_install_state(export)
        installed_version = next(package.version for package in packages if package.name == "linen")
        installed_css = export / f"shared-components/static-files/theme-factory/packages/linen/{installed_version}/theme.css"
        original_contents = installed_css.read_bytes()
        self.assertTrue(original_contents)
        package_css = package_root / "theme.css"
        checksum_file = package_root / "checksums.sha256"
        with package_css.open("ab") as changed_css:
            changed_css.write(b"\n/* changed without a version bump */\n")
        checksum_lines = checksum_file.read_text(encoding="utf-8").splitlines()
        checksum_lines = [
            f"{hashlib.sha256(package_css.read_bytes()).hexdigest()}  theme.css" if line.endswith("  theme.css") else line
            for line in checksum_lines
        ]
        checksum_file.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

        changed = self.install_root(package_root)
        self.assertNotEqual(changed.returncode, 0, changed.stderr + changed.stdout)
        self.assertIn("Bump the theme version", changed.stderr + changed.stdout)
        after_rejection = self.current_export() / f"shared-components/static-files/theme-factory/packages/linen/{installed_version}/theme.css"
        self.assertEqual(after_rejection.read_bytes(), original_contents,
                         "changed same-version reinstall must be refused before the simulated SQLcl import")


if __name__ == "__main__":
    unittest.main()
