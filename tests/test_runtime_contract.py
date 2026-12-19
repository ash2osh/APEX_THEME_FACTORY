from pathlib import Path
import json
import shutil
import unittest

NODE_BIN = shutil.which("node") or shutil.which("node.exe")


class RuntimeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path("installer/theme-factory-runtime.js").read_text(encoding="utf-8")
        cls.bootstrap_tmpl = Path("installer/templates/bootstrap.html.tmpl").read_text(encoding="utf-8")

    def test_storage_is_application_namespaced(self):
        self.assertIn("apex.themeFactory.", self.source)
        self.assertNotIn("localStorage['app.theme']", self.source)
        self.assertIn("apex.themeFactory.", self.bootstrap_tmpl)

    def test_uses_native_radio_group(self):
        self.assertIn('type: "radioGroup"', self.source)

    def test_allowlist_validation_and_iris_handling(self):
        self.assertIn('"iris"', self.source)
        self.assertIn("allowed.indexOf", self.source)

    def test_no_alpine_start(self):
        self.assertNotIn("Alpine.start", self.source)

    def test_bound_to_window_theme42ready(self):
        self.assertIn('(window)', self.source)
        self.assertIn('theme42ready.apexThemeFactory', self.source)

    def test_no_dynamic_stylesheet_insertion(self):
        self.assertNotIn("createElement('link')", self.source)
        self.assertNotIn('createElement("link")', self.source)

    def test_supports_app_theme_switcher_selector(self):
        self.assertIn(".app-theme-switcher [data-menu]", self.source)

    def test_warns_when_body_is_not_iris(self):
        self.assertIn('classList.contains("apex-theme-iris")', self.source)
        self.assertIn("window.console.warn", self.source)

    def test_manual_and_generated_bootstrap_match(self):
        from lib.theme_factory.apexlang_parser import MARKER_HTML
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html
        lines = self.bootstrap_tmpl.splitlines()
        self.assertEqual(lines[0], MARKER_HTML)
        manual = lines[1:]
        html = "\n".join(manual).replace("__DEFAULT_THEME__", "linen").replace("__APP_ID__", "&APP_ID.")
        html = html.replace("__SWITCHER_ENABLED__", "true").replace("__THEMES_JSON__", "[]").replace("__EXTRA_CHECKS__", "")
        generated = build_bootstrap_html("linen", True, "[]")
        self.assertEqual(lines[0], generated.split("\n", 1)[0])
        self.assertEqual(html, generated.split("\n", 1)[1])

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_patterns_with_switcher_disabled(self):
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html
        html = build_bootstrap_html("linen", False, "[]", background_patterns=False)
        key = "apex.themeFactory.102.patterns"
        self.assertEqual(self._run_bootstrap_in_node(html, {})["dataset"]["appPatterns"], "off")
        result = self._run_bootstrap_in_node(html, {}, action="window.ApexThemePatterns.setEnabled(true)")
        self.assertEqual(result["storage"][key], "on")
        self.assertEqual(self._run_bootstrap_in_node(html, result["storage"])["dataset"]["appPatterns"], "on")
        reset = self._run_bootstrap_in_node(html, result["storage"], action="window.ApexThemePatterns.setEnabled(null)")
        self.assertEqual(reset["dataset"]["appPatterns"], "off")
        self.assertNotIn(key, reset["storage"])

    def _run_bootstrap_in_node(self, html: str, storage: dict, hash_str: str = "", app_id: int = 102, action: str = "") -> dict:
        import json, subprocess
        start = html.find("<script>") + len("<script>")
        end = html.rfind("</script>")
        js = html[start:end].replace("&APP_ID.", str(app_id))
        runner = f"""
const storage = {json.dumps(storage)};
const classList = new Set();
const dataset = {{}};
const doc = {{
  documentElement: {{
    classList: {{
      add: (c) => classList.add(c),
      remove: (c) => classList.delete(c),
      [Symbol.iterator]: () => classList.values()
    }},
    dataset: dataset
  }}
}};
const win = {{
  location: {{ hash: {json.dumps(hash_str)} }},
  localStorage: {{
    getItem: (k) => Object.prototype.hasOwnProperty.call(storage, k) ? storage[k] : null,
    setItem: (k, v) => {{ storage[k] = String(v); }},
    removeItem: (k) => {{ delete storage[k]; }}
  }}
}};
globalThis.window = win;
globalThis.document = doc;
globalThis.localStorage = win.localStorage;
globalThis.location = win.location;
{js}
{action}
console.log(JSON.stringify({{ storage, classes: Array.from(classList), dataset }}));
"""
        res = subprocess.run([NODE_BIN, "-e", runner], capture_output=True, text=True, check=True)
        return json.loads(res.stdout)

    def _use_in_node(self, name: str, storage: dict, hash_str: str = "", blocked: bool = False, apex_js: str = "undefined",
                     config_extra: str = "", on_page: tuple = ()) -> dict:
        """Load the runtime with a config (default linen), call ApexThemeFactory.use(name).
        apex_js is the JavaScript value of window.apex (the runtime reads its text messages from it)."""
        import json, subprocess
        runtime = (Path(__file__).resolve().parent.parent / "installer/theme-factory-runtime.js").read_text(encoding="utf-8")
        runner = f"""
globalThis.__onPage = {json.dumps(on_page)};
const storage = {json.dumps(storage)};
let reloaded = false, replaced = null, notice = null;
const classes = new Set(["app-theme-linen", "page-405"]);
globalThis.CustomEvent = class {{ constructor(type) {{ this.type = type; }} }};
globalThis.window = {{
  APEX_THEME_FACTORY_CONFIG: {{ appId: 102, defaultTheme: "linen", switcherEnabled: true, {config_extra}
    themes: [{{ name: "linen", title: "Linen" }}, {{ name: "cobalt-press", title: "Cobalt Press" }}] }},
  location: {{ hash: {json.dumps(hash_str)}, pathname: "/p", search: "", reload: () => {{ reloaded = true; }} }},
  history: {{ replaceState: (a, b, url) => {{ replaced = url; }} }},
  apex: {apex_js},
  localStorage: {{
    getItem: (k) => Object.prototype.hasOwnProperty.call(storage, k) ? storage[k] : null,
    setItem: (k, v) => {{ storage[k] = String(v); }},
    removeItem: (k) => {{ delete storage[k]; }}
  }}
}};
if ({json.dumps(blocked)}) {{
  window.localStorage.setItem = window.localStorage.removeItem = () => {{ throw Error("Storage blocked"); }};
}}
window.alert = message => {{ notice = message; }};
globalThis.document = {{ documentElement: {{ dataset: {{}}, classList: {{
  remove: name => classes.delete(name), add: name => classes.add(name)
}} }}, dispatchEvent: () => true, getElementById: id => (globalThis.__onPage || []).indexOf(id) !== -1 ? {{ id }} : null }};
{runtime}
const result = window.ApexThemeFactory.use({json.dumps(name)});
console.log(JSON.stringify({{ result, storage, reloaded, replaced, notice, classes: [...classes], current: window.ApexThemeFactory.current(),
  server: globalThis.__server || [], itemValues: globalThis.__itemValues || [] }}));
"""
        res = subprocess.run([NODE_BIN, "-e", runner], capture_output=True, text=True, check=True)
        return json.loads(res.stdout)

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_runtime_applies_choice_when_storage_is_blocked(self):
        for choice, current in [("cobalt-press", "cobalt-press"), ("iris", "iris"), ("default", "linen")]:
            result = self._use_in_node(choice, {}, blocked=True)
            self.assertTrue(result["result"])
            self.assertFalse(result["reloaded"])
            self.assertEqual(result["current"], current)
            expected = {"page-405"} if current == "iris" else {"page-405", "app-theme-" + current}
            self.assertEqual(set(result["classes"]), expected)
            self.assertIn("could not save", result["notice"])

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_runtime_translates_the_error_message_through_apex_text_messages(self):
        messages = {"THEME_FACTORY.APPLIED_NOT_SAVED": "Thème appliqué. Le navigateur n'a pas pu enregistrer le choix."}

        def apex_with(lookup: str) -> str:
            # apex.message.alert forwards to window.alert so the test can read what the visitor would see
            return ("{ lang: { getMessage: (k) => " + lookup + " }, "
                    "message: { alert: (m) => window.alert(m) } }")

        translated = self._use_in_node("cobalt-press", {}, blocked=True,
                                       apex_js=apex_with("(" + json.dumps(messages) + ")[k]"))
        self.assertIn("Thème appliqué", translated["notice"])
        # getMessage answers with the key itself when no message exists: the English fallback is used
        untranslated = self._use_in_node("cobalt-press", {}, blocked=True, apex_js=apex_with("k"))
        self.assertEqual(untranslated["notice"], "Theme applied to this page. Your browser could not save the choice.")
        # no apex.lang at all (e.g. a page without APEX JavaScript): still the English text, no exception
        bare = self._use_in_node("cobalt-press", {}, blocked=True, apex_js="{ message: {} }")
        self.assertIn("could not save", bare["notice"])

    SERVER_STUB = ("{ server: { process: (n, d, o) => { (globalThis.__server = globalThis.__server || []).push([n, d, o]); "
                   "return { then: (ok, fail) => ok() }; } }, "
                   "item: (n) => ({ setValue: (v) => (globalThis.__itemValues = globalThis.__itemValues || []).push([n, v]) }) }")
    SERVER_ON = 'serverPreference: true, serverItem: "P0_THEME_FACTORY_THEME",'
    ITEM = ("P0_THEME_FACTORY_THEME",)

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_server_preference_submits_the_per_user_item_and_reloads_after_it(self):
        on = self._use_in_node("cobalt-press", {}, apex_js=self.SERVER_STUB, config_extra=self.SERVER_ON, on_page=self.ITEM)
        self.assertEqual(on["itemValues"], [["P0_THEME_FACTORY_THEME", "cobalt-press"]])
        self.assertEqual(on["server"], [["THEME_FACTORY_SAVE_PREFERENCE", {"pageItems": ["P0_THEME_FACTORY_THEME"]},
                                         {"dataType": "text"}]])
        self.assertTrue(on["reloaded"])
        # the app default is saved as "default", which clears the browser store on the next page
        default = self._use_in_node("default", {}, apex_js=self.SERVER_STUB, config_extra=self.SERVER_ON, on_page=self.ITEM)
        self.assertEqual(default["itemValues"], [["P0_THEME_FACTORY_THEME", "default"]])
        # blocked browser storage: the server still gets the choice, the page is not reloaded,
        # and no misleading "could not save" notice is shown when server save succeeds
        blocked = self._use_in_node("cobalt-press", {}, blocked=True, apex_js=self.SERVER_STUB,
                                    config_extra=self.SERVER_ON, on_page=self.ITEM)
        self.assertEqual(blocked["itemValues"], [["P0_THEME_FACTORY_THEME", "cobalt-press"]])
        self.assertFalse(blocked["reloaded"])
        self.assertIsNone(blocked["notice"])
        # blocked browser storage when server save fails: notice IS shown
        fail_stub = ("{ server: { process: (n, d, o) => { (globalThis.__server = globalThis.__server || []).push([n, d, o]); "
                     "return { then: (ok, fail) => fail() }; } }, "
                     "item: (n) => ({ setValue: (v) => (globalThis.__itemValues = globalThis.__itemValues || []).push([n, v]) }) }")
        blocked_fail = self._use_in_node("cobalt-press", {}, blocked=True, apex_js=fail_stub,
                                         config_extra=self.SERVER_ON, on_page=self.ITEM)
        self.assertIn("could not save", blocked_fail["notice"])

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_nothing_is_saved_without_the_flag_or_the_item(self):
        # off (the default): no request at all, and the reload happens straight away
        off = self._use_in_node("cobalt-press", {}, apex_js=self.SERVER_STUB, on_page=self.ITEM)
        self.assertEqual((off["server"], off["itemValues"]), ([], []))
        self.assertTrue(off["reloaded"])
        # the item is not rendered for the public user: nothing is sent, the browser store still works
        public = self._use_in_node("cobalt-press", {}, apex_js=self.SERVER_STUB, config_extra=self.SERVER_ON)
        self.assertEqual((public["server"], public["itemValues"]), ([], []))
        self.assertEqual(public["storage"].get("apex.themeFactory.102"), "cobalt-press")
        self.assertTrue(public["reloaded"])

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_runtime_saves_a_hash_link_choice_on_load(self):
        on = self._use_in_node("cobalt-press", {}, apex_js=self.SERVER_STUB,
                               config_extra=self.SERVER_ON + ' hashTheme: "iris",', on_page=self.ITEM)
        self.assertEqual(on["itemValues"][0], ["P0_THEME_FACTORY_THEME", "iris"])
        reset = self._use_in_node("cobalt-press", {}, apex_js=self.SERVER_STUB,
                                  config_extra=self.SERVER_ON + ' hashTheme: "default",', on_page=self.ITEM)
        self.assertEqual(reset["itemValues"][0], ["P0_THEME_FACTORY_THEME", "default"])
        plain = self._use_in_node("linen", {}, apex_js=self.SERVER_STUB, config_extra=self.SERVER_ON, on_page=self.ITEM)
        self.assertEqual(len(plain["itemValues"]), 1)  # only the use() call

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_runtime_handles_blocked_hash_cleanup_is_changed_none_and_rejection(self):
        import subprocess
        # 1. Blocked storage still strips #theme= from the hash
        blocked_hash = self._use_in_node("cobalt-press", {}, hash_str="#theme=linen&foo=1", blocked=True)
        self.assertTrue(blocked_hash["result"])
        self.assertEqual(blocked_hash["replaced"], "/p#foo=1")
        self.assertFalse(blocked_hash["reloaded"])

        # 2. apex.page.isChanged() applies the class immediately without requiring storage failure
        dirty_stub = "{ page: { isChanged: () => true } }"
        dirty = self._use_in_node("cobalt-press", {}, apex_js=dirty_stub)
        self.assertTrue(dirty["result"])
        self.assertEqual(dirty["current"], "cobalt-press")
        self.assertIn("app-theme-cobalt-press", dirty["classes"])
        self.assertTrue(dirty["reloaded"])

        # 3. use("none") normalizes to "iris"
        none_res = self._use_in_node("none", {}, blocked=True)
        self.assertTrue(none_res["result"])
        self.assertEqual(none_res["current"], "iris")
        self.assertEqual(set(none_res["classes"]), {"page-405"})

        # 4. Rejected background #theme= auto-save Promise does not trigger unhandledRejection,
        #    and non-array config.themes defaults to []
        runtime = (Path(__file__).resolve().parent.parent / "installer/theme-factory-runtime.js").read_text(encoding="utf-8")
        runner = f"""
let unhandled = 0;
process.on("unhandledRejection", () => {{ unhandled++; }});
globalThis.CustomEvent = class {{ constructor(type) {{ this.type = type; }} }};
globalThis.window = {{
  APEX_THEME_FACTORY_CONFIG: {{ appId: 102, defaultTheme: "linen", switcherEnabled: true,
    serverPreference: true, serverItem: "P0_THEME_FACTORY_THEME", hashTheme: "cobalt-press", themes: null }},
  location: {{ hash: "", pathname: "/p", search: "", reload: () => {{}} }},
  history: {{ replaceState: () => {{}} }},
  apex: {{
    server: {{ process: () => Promise.reject(new Error("boom")) }},
    item: () => ({{ setValue: () => {{}} }})
  }},
  localStorage: {{ getItem: () => null, setItem: () => {{}}, removeItem: () => {{}} }},
  alert: () => {{}}
}};
globalThis.document = {{
  documentElement: {{ dataset: {{}}, classList: {{ add: () => {{}}, remove: () => {{}} }} }},
  dispatchEvent: () => true,
  getElementById: (id) => id === "P0_THEME_FACTORY_THEME" ? {{ id }} : null
}};
{runtime}
setTimeout(() => {{
  console.log(JSON.stringify({{ unhandled, choices: window.ApexThemeFactory.choices() }}));
}}, 20);
"""
        res = subprocess.run([NODE_BIN, "-e", runner], capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)
        self.assertEqual(data["unhandled"], 0)
        self.assertEqual(data["choices"], [{"label": "Iris", "value": "iris"}])

    def test_preference_item_is_per_user_owned_and_signed_in_only(self):
        from lib.theme_factory.apexlang_runtime import build_preference_item
        item = build_preference_item("theme_factory_bootstrap")
        for line in ("pageItem P0_THEME_FACTORY_THEME (", "storage: user", "staticValue: default",
                     "type: userIsAuthenticated", "region: @theme_factory_bootstrap", "valueProtected: false",
                     "comments: APEX_THEME_FACTORY_MANAGED:PREFERENCE"):
            self.assertIn(line, item)

    def test_bootstrap_regions_carry_the_item_only_with_the_flag(self):
        from lib.theme_factory.apexlang_runtime import build_bootstrap_regions
        themes = [{"name": "linen", "title": "Linen", "className": "app-theme-linen"}]
        self.assertNotIn("pageItem", build_bootstrap_regions("linen", True, themes))
        on = build_bootstrap_regions("linen", True, themes, server_preference=True)
        self.assertEqual(on.count("pageItem P0_THEME_FACTORY_THEME ("), 1)
        self.assertIn('serverTheme: "&APP_USER!JS." === "nobody" ? "" : "&P0_THEME_FACTORY_THEME!JS.",', on)

    def test_preference_item_is_stripped_only_when_owned(self):
        from lib.theme_factory.apexlang_parser import strip_preference_item
        from lib.theme_factory.apexlang_runtime import build_preference_item
        from lib.theme_factory.errors import PackageError
        base = "page 0 (\n    name: Global Page\n)\n"
        with_item = base[:-2] + "\n" + build_preference_item("theme_factory_bootstrap") + ")\n"
        self.assertEqual(strip_preference_item(with_item).split(), base.split())
        self.assertEqual(strip_preference_item(base), base)
        foreign = with_item.replace("APEX_THEME_FACTORY_MANAGED:PREFERENCE", "mine")
        with self.assertRaisesRegex(PackageError, "name collision"):
            strip_preference_item(foreign)
        renamed = with_item.replace("pageItem P0_THEME_FACTORY_THEME", "pageItem P0_OTHER")
        with self.assertRaisesRegex(PackageError, "unmanaged"):
            strip_preference_item(renamed)

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_runtime_use_stores_choices_and_forgets_the_app_default(self):
        key = "apex.themeFactory.102"
        picked = self._use_in_node("cobalt-press", {}, "#theme=linen")
        self.assertEqual((picked["result"], picked["storage"].get(key), picked["reloaded"]), (True, "cobalt-press", True))
        self.assertEqual(picked["replaced"], "/p")  # a #theme= hash would re-apply itself on reload
        # choosing the app default forgets the stored choice, so later default changes still reach the visitor
        for name in ("linen", "default"):
            chosen = self._use_in_node(name, {key: "cobalt-press"})
            self.assertTrue(chosen["result"])
            self.assertNotIn(key, chosen["storage"], name)
        refused = self._use_in_node("typo", {key: "cobalt-press"})
        self.assertEqual((refused["result"], refused["storage"][key], refused["reloaded"]), (False, "cobalt-press", False))

    @unittest.skipUnless(NODE_BIN, "node is not installed")
    def test_bootstrap_node_execution_cases(self):
        from lib.theme_factory.apexlang_runtime import build_bootstrap_html, script_json
        themes = [
            {"name": "linen", "title": "Linen", "className": "app-theme-linen"},
            {"name": "cobalt-press", "title": "Cobalt Press", "className": "app-theme-cobalt-press"},
            {"name": "solarized-dark", "title": "Solarized Dark", "className": "app-theme-solarized-dark"},
        ]
        themes_json = script_json(themes)
        html_app = build_bootstrap_html("linen", True, themes_json, hash_links=True)
        html_inst = build_bootstrap_html("linen", True, themes_json, hash_links=False)

        # 1. Typo in storage
        r = self._run_bootstrap_in_node(html_app, {"apex.themeFactory.102": "typo"})
        self.assertEqual(r["dataset"]["appThemeCurrent"], "linen")
        self.assertNotIn("apex.themeFactory.102", r["storage"])

        # 2. Removed theme
        r = self._run_bootstrap_in_node(html_app, {"apex.themeFactory.102": "gone"})
        self.assertEqual(r["dataset"]["appThemeCurrent"], "linen")
        self.assertNotIn("apex.themeFactory.102", r["storage"])

        # 3. The legacy "app.theme" key is no longer read or migrated: a stale value is left alone
        for legacy in ("none", "solarized-dark"):
            r = self._run_bootstrap_in_node(html_app, {"app.theme": legacy})
            self.assertEqual(r["dataset"]["appThemeCurrent"], "linen")
            self.assertNotIn("apex.themeFactory.102", r["storage"])
            self.assertEqual(r["storage"].get("app.theme"), legacy)
            self.assertFalse(any(c.startswith("app-theme-") and c != "app-theme-linen" for c in r["classes"]))

        # 6. Hash link #theme=cobalt-press
        r = self._run_bootstrap_in_node(html_app, {}, "#theme=cobalt-press")
        self.assertEqual(r["dataset"]["appThemeCurrent"], "cobalt-press")
        self.assertEqual(r["storage"].get("apex.themeFactory.102"), "cobalt-press")

        # 7. Hash link #theme=none
        r = self._run_bootstrap_in_node(html_app, {}, "#theme=none")
        self.assertEqual(r["dataset"]["appThemeCurrent"], "iris")
        self.assertEqual(r["storage"].get("apex.themeFactory.102"), "iris")

        # 8. Hash link #theme=default clears choice
        r = self._run_bootstrap_in_node(html_app, {"apex.themeFactory.102": "cobalt-press"}, "#theme=default")
        self.assertEqual(r["dataset"]["appThemeCurrent"], "linen")
        self.assertNotIn("apex.themeFactory.102", r["storage"])

        # 9. Hash disabled in installer
        r = self._run_bootstrap_in_node(html_inst, {}, "#theme=cobalt-press")
        self.assertEqual(r["dataset"]["appThemeCurrent"], "linen")
        self.assertNotIn("apex.themeFactory.102", r["storage"])


if __name__ == "__main__":
    unittest.main()
