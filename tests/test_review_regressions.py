"""Regression tests for bugs fixed during the full project review."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from lib.theme_factory.apexlang_patch import (
    apply_navigation_menu_style,
    remove_navigation_menu_style,
    set_file_urls,
)
from lib.theme_factory.checks import jpeg_dimensions_from_bytes
from lib.theme_factory.css_bundle import rewrite_relative_urls
from lib.theme_factory.css_policy import scan_package
from lib.theme_factory.errors import PackageError
from lib.theme_factory.font_pipeline import _cached_fetch
from lib.theme_factory.recipe import load_recipe, render_manifest
from lib.theme_factory.scaffold import _recipe_document
from lib.theme_factory.sqlcl import SqlclClient, validate_app_id
from tools.browser_mcp_daemon import BrowserMcpDaemon, FIREFOX, token_path
from tools.theme_cover import _restore_theme_script, _select_theme_script

REPO_ROOT = Path(__file__).resolve().parent.parent
NODE_BIN = shutil.which("node")


class _StubRunner:
    def fetch(self, url: str) -> bytes:
        return b"font-bytes"

    def convert(self, source_paths, outputs, requirements):
        return {}


class ReviewRegressionTests(unittest.TestCase):
    def test_firefox_daemon_tcp_token_uses_firefox_backend_and_launcher_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            token_dir = Path(tmp) / "ff-tokens"
            old_dir = os.environ.get("THEME_FACTORY_FIREFOX_MCP_TOKEN_DIR")
            os.environ["THEME_FACTORY_FIREFOX_MCP_TOKEN_DIR"] = str(token_dir)
            try:
                daemon = BrowserMcpDaemon(
                    backend=FIREFOX,
                    executable="/usr/local/bin/custom-firefox-mcp",
                    socket_path="127.0.0.1:0",
                )
                # Executable override replaces launcher only, preserving --connect-existing args
                self.assertEqual(daemon.command[0], "/usr/local/bin/custom-firefox-mcp")
                self.assertIn("--connect-existing", daemon.command)
                self.assertNotIn("npx", daemon.command)
                self.assertNotIn("-y", daemon.command)

                endpoint = daemon._bind_tcp_socket()
                try:
                    port = int(endpoint.rsplit(":", 1)[1])
                    expected_token_file = token_path(port, FIREFOX)
                    self.assertEqual(daemon.token_file, expected_token_file)
                    self.assertTrue(expected_token_file.is_file())
                    self.assertEqual(expected_token_file.read_text(encoding="utf-8").strip(), daemon.auth_token)
                finally:
                    if daemon.server_sock is not None:
                        daemon.server_sock.close()
                    if daemon.token_file and daemon.token_file.exists():
                        daemon.token_file.unlink()
            finally:
                if old_dir is None:
                    os.environ.pop("THEME_FACTORY_FIREFOX_MCP_TOKEN_DIR", None)
                else:
                    os.environ["THEME_FACTORY_FIREFOX_MCP_TOKEN_DIR"] = old_dir

    def test_theme_cover_scripts_use_namespaced_storage_key(self):
        select_js = _select_theme_script("carbon-volt")
        restore_js = _restore_theme_script("linen")
        self.assertIn("apex.themeFactory.", select_js)
        self.assertNotIn("'app.theme'", select_js)
        self.assertIn("apex.themeFactory.", restore_js)
        self.assertNotIn("'app.theme'", restore_js)

    def test_set_file_urls_preserves_inline_css_and_js_when_urls_empty(self):
        app_text = (
            "application 100 (\n"
            "    css {\n"
            "        fileUrls: #APP_FILES#theme-factory/packages/linen/1.0.0/theme.css\n"
            "        inline: .custom { color: red; }\n"
            "    }\n"
            "    javaScript {\n"
            "        fileUrls: #APP_FILES#theme-factory/runtime/theme-factory-runtime.js\n"
            "        functionAndGlobalVariableDeclaration: var x = 1;\n"
            "    }\n"
            ")\n"
        )
        updated = set_file_urls(app_text, "css", [])
        updated = set_file_urls(updated, "javaScript", [])
        self.assertNotIn("fileUrls:", updated)
        self.assertIn("inline: .custom { color: red; }", updated)
        self.assertIn("functionAndGlobalVariableDeclaration: var x = 1;", updated)

    def test_navigation_menu_style_handles_scalar_template_options(self):
        app_text = (
            "application 100 (\n"
            "    navigationMenu {\n"
            "        templateOptions: t-TreeNav--styleA\n"
            "    }\n"
            ")\n"
        )
        replaced = apply_navigation_menu_style(app_text, "t-TreeNav--styleB")
        self.assertIn("templateOptions: t-TreeNav--styleB", replaced)
        self.assertNotIn("t-TreeNav--styleA", replaced)
        self.assertNotIn("[", replaced)

        removed = remove_navigation_menu_style(app_text)
        self.assertNotIn("templateOptions:", removed)
        self.assertNotIn("t-TreeNav--styleA", removed)

    def test_sqlcl_bool_app_id_and_define_off(self):
        with self.assertRaises(PackageError):
            validate_app_id(True)  # type: ignore[arg-type]

        scripts: list[str] = []

        class _CaptureSqlcl(SqlclClient):
            def _run_script(self, script: str):
                scripts.append(script)
                from lib.theme_factory.sqlcl import SqlclResult
                return SqlclResult(0, "Validation successful.\nTHEME_FACTORY_WRITTEN\n", "")

        client = _CaptureSqlcl("docker-demo")
        with tempfile.TemporaryDirectory() as tmp:
            client.validate(Path(tmp), "DEMO")
            client.write_translations("DEMO", [("123", "es-419", "Hola")])
        self.assertTrue(scripts[0].startswith("set define off\n"))
        self.assertIn("p_language => 'es-419'", scripts[1])

    def test_font_pipeline_cached_fetch_blocks_traversal_and_creates_subdirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            with self.assertRaises(PackageError):
                _cached_fetch(cache, "../escape.ttf", "https://example.invalid/escape.ttf", _StubRunner())
            fetched = _cached_fetch(cache, "static/Font-Regular.ttf", "https://example.invalid/f.ttf", _StubRunner())
            self.assertTrue(fetched.is_file())
            self.assertEqual(fetched.relative_to(cache.resolve()).as_posix(), "static/Font-Regular.ttf")

    def test_recipe_preserves_shared_adapters_and_manifest_preserves_metadata(self):
        recipe = load_recipe(REPO_ROOT / "sample-themes/carbon-volt/theme.recipe.json")
        self.assertIn("dark-chrome", recipe.shared_adapters)
        doc = _recipe_document(recipe)
        self.assertEqual(doc["sharedAdapters"], list(recipe.shared_adapters))

        existing_manifest = json.loads((REPO_ROOT / "sample-themes/carbon-volt/theme.json").read_text(encoding="utf-8"))
        rendered = json.loads(render_manifest(recipe, {}, existing=existing_manifest))
        self.assertEqual(rendered["version"], existing_manifest["version"])
        self.assertEqual(rendered["assets"]["heroArtwork"], existing_manifest["assets"]["heroArtwork"])

    def test_css_policy_catches_case_insensitive_important_and_bounds_comment_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "demo"
            (pkg / "css/apex").mkdir(parents=True)
            manifest = {
                "schemaVersion": 1,
                "name": "demo",
                "title": "Demo",
                "version": "1.0.0",
                "tagline": "Demo theme",
                "class": "app-theme-demo",
                "compatibility": {"apex": ">=26.1.0 <26.3.0", "themeNumber": 42, "baseTheme": "ut-26.1", "themeStyle": "Iris"},
                "assets": {"stylesheet": "theme.css", "runtime": "theme-factory-runtime.js", "cover": "preview/cover.jpg"},
            }
            (pkg / "theme.json").write_text(json.dumps(manifest), encoding="utf-8")
            (pkg / "css/tokens.css").write_text("html.app-theme-demo { --app-x: 1px; }\n", encoding="utf-8")
            (pkg / "css/apex/shell.css").write_text(
                "html.app-theme-demo .t-Body {\n"
                "    padding: 0 !IMPORTANT;\n"
                "    margin: 0;\n"
                "    /* Iris: unrelated later line */\n"
                "}\n",
                encoding="utf-8",
            )
            violations = scan_package(pkg, REPO_ROOT)
            codes = [v.code for v in violations]
            self.assertIn("unsupported-important", codes)

    def test_jpeg_dimensions_handles_ff_fill_bytes_and_rst_markers(self):
        # SOI + RST0 + padded 0xFF 0xFF SOF0 (width=1280, height=720) + EOI
        sof0_payload = struct.pack(">HBHHB", 11, 8, 720, 1280, 1) + b"\x01\x11\x00"
        jpeg = b"\xff\xd8\xff\xd0\xff\xff\xc0" + sof0_payload + b"\xff\xd9"
        self.assertEqual(jpeg_dimensions_from_bytes(jpeg), (1280, 720))

    def test_rewrite_relative_urls_skips_comments_and_handles_spaces(self):
        css = '/* url(ignored.png) */\n.a { background: url("img/my file.png"); }\n'
        rewritten = rewrite_relative_urls(css, "themes/demo")
        self.assertIn("/* url(ignored.png) */", rewritten)
        self.assertIn('url("themes/demo/img/my file.png")', rewritten)

    @unittest.skipUnless(NODE_BIN, "node not installed")
    def test_runtime_preserves_unrelated_hash_fragments_on_theme_switch(self):
        runtime = (REPO_ROOT / "installer/theme-factory-runtime.js").read_text(encoding="utf-8")
        runner = f"""
const storage = {{}};
let replaced = null;
globalThis.window = {{
  APEX_THEME_FACTORY_CONFIG: {{
    appId: 102, defaultTheme: "linen", switcherEnabled: true,
    themes: [{{ name: "linen", title: "Linen" }}, {{ name: "carbon-volt", title: "Carbon Volt" }}]
  }},
  location: {{ hash: "#section=2&theme=linen&tab=3", pathname: "/p", search: "?a=1", reload: () => {{}} }},
  history: {{ replaceState: (a, b, url) => {{ replaced = url; }} }},
  localStorage: {{
    getItem: (k) => storage[k] ?? null,
    setItem: (k, v) => {{ storage[k] = String(v); }},
    removeItem: (k) => {{ delete storage[k]; }}
  }}
}};
globalThis.document = {{ documentElement: {{ dataset: {{}}, classList: {{ add() {{}}, remove() {{}} }} }}, dispatchEvent() {{}} }};
{runtime}
window.ApexThemeFactory.use("carbon-volt");
console.log(JSON.stringify({{ replaced }}));
"""
        res = subprocess.run([NODE_BIN, "-e", runner], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(res.stdout)["replaced"], "/p?a=1#section=2&tab=3")


if __name__ == "__main__":
    unittest.main()
