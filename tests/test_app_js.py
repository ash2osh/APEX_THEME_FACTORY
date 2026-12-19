"""Lightweight Node unit tests for static-files/js/app.js."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest

NODE_BIN = shutil.which("node") or shutil.which("node.exe")
APP_JS = Path(__file__).resolve().parent.parent / "static-files/js/app.js"


@unittest.skipUnless(NODE_BIN, "node is not installed")
class AppJsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = APP_JS.read_text(encoding="utf-8")

    def _run_node(self, script: str) -> dict:
        res = subprocess.run([NODE_BIN, "-e", script], capture_output=True, text=True, check=False, timeout=30)
        if res.returncode != 0:
            raise AssertionError(f"app.js threw under node:\n{res.stderr}")
        return json.loads(res.stdout)

    def test_loads_without_apex_and_normalizes_none(self):
        script = f"""
const used = [];
globalThis.window = {{
  ApexThemeFactory: {{
    current: () => "iris",
    use: (name) => {{ used.push(name); return true; }}
  }}
}};
globalThis.document = {{
  documentElement: {{ className: "", dataset: {{ appThemeDefault: "linen" }} }},
  addEventListener: () => {{}},
  querySelectorAll: () => []
}};
{self.source}
const cur = window.App.theme.current();
const def = window.App.theme.appDefault();
const ok = window.App.theme.use("none");
console.log(JSON.stringify({{ cur, def, ok, used }}));
"""
        data = self._run_node(script)
        self.assertIsNone(data["cur"])
        self.assertEqual(data["def"], "linen")
        self.assertTrue(data["ok"])
        self.assertEqual(data["used"], ["iris"])

    def test_gallery_specimen_titles_exclusion_sanitization_and_observer_cleanup(self):
        script = f"""
const handlers = {{}};
const disconnects = {{ resize: 0, mutation: 0 }};

function makeLink(href, rel = "stylesheet") {{
  return {{
    rel,
    href,
    outerHTML: `<link rel="${{rel}}" href="${{href}}">`,
    cloneNode: function () {{ return this; }}
  }};
}}

const bundleLink = makeLink("http://localhost/r/demo/102/files/css/app.bundle.css");
const appLink = makeLink("http://localhost/r/demo/102/files/css/app.css");
const vendorLink = makeLink("http://localhost/i/themes/theme_42/26.2/css/Iris.min.css");

function makeCard(cls) {{
  const frames = [];
  const cardBody = {{
    appendChild: (el) => {{ frames.push(el); }}
  }};
  return {{
    frames,
    classList: {{ contains: (c) => c === cls, toggle: () => {{}} }},
    querySelector: (sel) => {{
      if (sel === '.app-gallery-specimen') return frames[0] || null;
      if (sel === '.a-CardView-body') return cardBody;
      return null;
    }}
  }};
}}

const linenCard = makeCard("app-theme-card--linen");
const irisCard = makeCard("app-theme-card--none");
const evilCard = makeCard("app-theme-card--bad\\"name");
const cards = [linenCard, irisCard, evilCard];

function createElement(tag) {{
  if (tag === "link") {{
    return {{ rel: "", href: "", get outerHTML() {{ return `<link rel="${{this.rel}}" href="${{this.href}}">`; }} }};
  }}
  const listeners = {{}};
  return {{
    tagName: tag.toUpperCase(),
    className: "",
    title: "",
    loading: "",
    tabIndex: 0,
    inert: false,
    srcdoc: "",
    style: {{}},
    attrs: {{}},
    contentDocument: null,
    contentWindow: null,
    setAttribute: function (k, v) {{ this.attrs[k] = v; }},
    addEventListener: function (ev, fn) {{ (listeners[ev] = listeners[ev] || []).push(fn); }},
    dispatchLoad: function () {{ (listeners.load || []).forEach((fn) => fn()); }}
  }};
}}

globalThis.getComputedStyle = () => ({{ direction: "ltr" }});
globalThis.MutationObserver = class {{ observe() {{}} disconnect() {{}} }};
globalThis.window = globalThis;
globalThis.APEX_THEME_FACTORY_CONFIG = {{
  themes: [
    {{ name: "linen", title: "Linen" }},
    {{ name: "bad\\"name", title: "Evil" }}
  ]
}};
globalThis.apex = {{
  jQuery: function (arg) {{
    if (typeof arg === "function") return;
    return {{
      on: function (ev, sel, fn) {{
        (handlers[ev] = handlers[ev] || []).push(fn);
        return this;
      }}
    }};
  }}
}};
globalThis.document = {{
  documentElement: {{ className: "", dataset: {{}} }},
  body: {{}},
  createElement,
  addEventListener: () => {{}},
  getElementById: () => null,
  querySelector: (sel) => sel.includes("/css/app.bundle.css") ? bundleLink : null,
  querySelectorAll: (sel) => {{
    if (sel.includes("/css/app.bundle.css")) return [bundleLink, appLink];
    if (sel === 'link[rel="stylesheet"]') return [bundleLink, appLink, vendorLink];
    return [];
  }}
}};

{self.source}

const event = {{ currentTarget: {{ querySelectorAll: () => cards }} }};
handlers["tablemodelviewpagechange"].forEach((fn) => fn(event));

const linenFrame = linenCard.frames[0];
const irisFrame = irisCard.frames[0];

// First load with null contentDocument/contentWindow must be a safe no-op
linenFrame.dispatchLoad();

// Populate iframe document/window and fire load twice to confirm observer disconnect
const sampleEl = {{ getBoundingClientRect: () => ({{ height: 42.2 }}) }};
linenFrame.contentDocument = {{
  documentElement: {{ dir: "" }},
  querySelector: (sel) => sel === ".sample-content" ? sampleEl : null
}};
linenFrame.contentWindow = {{
  ResizeObserver: class {{
    observe() {{}}
    disconnect() {{ disconnects.resize++; }}
  }},
  MutationObserver: class {{
    observe() {{}}
    disconnect() {{ disconnects.mutation++; }}
  }}
}};
linenFrame.dispatchLoad();
linenFrame.dispatchLoad();

console.log(JSON.stringify({{
  linenTitle: linenFrame.title,
  irisTitle: irisFrame.title,
  evilCount: evilCard.frames.length,
  linenSrcdoc: linenFrame.srcdoc,
  linenHeight: linenFrame.style.height,
  disconnects
}}));
"""
        data = self._run_node(script)
        self.assertEqual(data["linenTitle"], "Linen component preview")
        self.assertEqual(data["irisTitle"], "Iris component preview")
        self.assertEqual(data["evilCount"], 0)
        self.assertNotIn("app.bundle.css", data["linenSrcdoc"])
        self.assertNotIn("/css/app.css", data["linenSrcdoc"])
        self.assertIn("Iris.min.css", data["linenSrcdoc"])
        self.assertIn("themes/linen/theme.css", data["linenSrcdoc"])
        self.assertEqual(data["linenHeight"], "43px")
        self.assertEqual(data["disconnects"], {"resize": 1, "mutation": 1})


if __name__ == "__main__":
    unittest.main()
