"""Byte-stable renderers for the Theme Factory APEX runtime fragments."""

import json
from typing import Optional

from lib.theme_factory.errors import PackageError
from lib.theme_factory.manifest import NAME_REGEX
from lib.theme_factory.apexlang_parser import (
    BOOTSTRAP_REGION_IDS, MARKER_HTML, PREFERENCE_ITEM, PREFERENCE_MARKER, SWITCHER_ENTRY_PREFIX,
    SWITCHER_ITEM_CLASS, SWITCHER_PARENT_ID,
)


def script_json(value) -> str:
    """JSON for inline <script> in an APEX region: `<`, `>` and `&` are escaped so a value can
    neither close the script element nor form an APEX substitution string (&ITEM.)."""
    return (json.dumps(value)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def build_bootstrap_html(
    default_theme: str,
    switcher_enabled: bool,
    themes_json_str: str,
    hash_links: bool = False,
    background_patterns: bool = True,
    server_preference: bool = False,
) -> str:
    if default_theme != "iris" and NAME_REGEX.fullmatch(str(default_theme)) is None:
        raise PackageError(f"Unsafe default theme name '{default_theme}'")
    extras = ""
    if server_preference:
        # A signed-in user's saved choice wins over the browser store ("default" clears it); an empty value
        # (public user, or no session yet) leaves the browser store alone. A hash link below still wins.
        extras += """
    var serverTheme = config.serverTheme || "";
    if (serverTheme === "default") {
      selected = config.defaultTheme;
      try { window.localStorage.removeItem(key); } catch (e) {}
    } else if (/^[a-z0-9-]{1,40}$/.test(serverTheme) && allowed.indexOf(serverTheme) !== -1) {
      selected = serverTheme;
      try { window.localStorage.setItem(key, serverTheme); } catch (e) {}
    }"""
    if hash_links:
        save_hash = ("""
      if (hashTheme === "default" || allowed.indexOf(hashTheme) !== -1) { config.hashTheme = hashTheme; }"""
                     if server_preference else "")
        extras += """
    var match = /(?:^#|&)theme=([a-z0-9-]{1,40})(?:&|$)/.exec(window.location.hash);
    if (match) {
      var hashTheme = match[1];
      if (hashTheme === "default") {
        selected = config.defaultTheme;
        try { window.localStorage.removeItem(key); } catch (e) {}
      } else {
        if (hashTheme === "none") { hashTheme = "iris"; }
        if (allowed.indexOf(hashTheme) !== -1) {
          selected = hashTheme;
          try { window.localStorage.setItem(key, hashTheme); } catch (e) {}
        }
      }""" + save_hash + """
    }"""
    # APEX substitutes the Per User item at render time; !JS makes any stored text a safe string. The public user
    # ("nobody") is one user name shared by every anonymous visitor, so its value is never used.
    server_lines = ('  serverPreference: true,\n'
                    f'  serverItem: "{PREFERENCE_ITEM}",\n'
                    f'  serverTheme: "&APP_USER!JS." === "nobody" ? "" : "&{PREFERENCE_ITEM}!JS.",\n'
                    if server_preference else "")
    return f"""{MARKER_HTML}
<script>
window.APEX_THEME_FACTORY_CONFIG = {{
  appId: &APP_ID.,
  defaultTheme: "{default_theme}",
  switcherEnabled: {"true" if switcher_enabled else "false"},
  backgroundPatterns: {"true" if background_patterns else "false"},
{server_lines}  themes: {themes_json_str}
}};
(function (doc, config) {{
  "use strict";
  var root = doc.documentElement;
  var key = "apex.themeFactory." + config.appId;
  var patternKey = key + ".patterns";
  var patternDefault = config.backgroundPatterns ? "on" : "off";
  var preference = "default";
  try {{
    var stored = window.localStorage.getItem(patternKey);
    if (stored === "on" || stored === "off") {{ preference = stored; }}
  }} catch (e) {{}}
  root.dataset.appPatterns = preference === "default" ? patternDefault : preference;
  window.ApexThemePatterns = Object.freeze({{
    getPreference: function () {{ return preference; }},
    setEnabled: function (enabled) {{
      if (enabled !== true && enabled !== false && enabled !== null) {{
        throw new TypeError("Expected true, false or null");
      }}
      var value = enabled === null ? patternDefault : (enabled ? "on" : "off");
      preference = enabled === null ? "default" : value;
      root.dataset.appPatterns = value;
      try {{
        if (enabled === null) {{ window.localStorage.removeItem(patternKey); }}
        else {{ window.localStorage.setItem(patternKey, value); }}
      }} catch (e) {{}}
      return value === "on";
    }}
  }});
  var allowed = ["iris"].concat(config.themes.map(function (theme) {{ return theme.name; }}));
  var selected = config.defaultTheme;
  if (config.switcherEnabled) {{
    try {{
      var storedTheme = window.localStorage.getItem(key);
      if (storedTheme) {{
        if (allowed.indexOf(storedTheme) !== -1) {{
          selected = storedTheme;
        }} else {{
          window.localStorage.removeItem(key);
        }}
      }}
    }} catch (e) {{}}{extras}
  }}
  Array.prototype.slice.call(root.classList).forEach(function (name) {{
    if (name.indexOf("app-theme-") === 0) {{ root.classList.remove(name); }}
  }});
  if (selected !== "iris") {{ root.classList.add("app-theme-" + selected); }}
  root.dataset.appThemeDefault = config.defaultTheme;
  root.dataset.appThemeCurrent = selected;
}}(document, window.APEX_THEME_FACTORY_CONFIG));
</script>"""


def _indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line if line.strip() else line for line in text.splitlines())


def build_preference_item(region: str) -> str:
    """APEXLang for the optional server-side preference item, placed in the given Page 0 region.

    Storage "Per User (Persistent)" makes APEX keep the value per user across sessions (the workspace preference
    PERSISTENT_ITEM_P0_THEME_FACTORY_THEME, shared by every app of the workspace that has the item). The runtime sets
    it and submits it with an Ajax request; no process, application item or PL/SQL is needed. "default" is what a
    signed-in user without a saved choice gets. The item is only rendered for signed-in users, so the runtime never
    saves for the public user.
    """
    return f"""    pageItem {PREFERENCE_ITEM} (
        type: hidden
        layout {{
            sequence: 10
            region: @{region}
            slot: regionBody
        }}
        settings {{
            valueProtected: false
        }}
        sessionState {{
            storage: user
        }}
        default {{
            type: static
            staticValue: default
        }}
        serverSideCondition {{
            type: userIsAuthenticated
        }}
        comments {{
            comments: {PREFERENCE_MARKER}
        }}
    )
"""


def build_bootstrap_regions(
    default_theme: str,
    switcher_enabled: bool,
    themes: list,
    hash_links: bool = False,
    background_patterns: bool = True,
    server_preference: bool = False,
) -> str:
    """Generate APEXLang for the two owned Page 0 bootstrap regions (standard + dialog slots)."""
    themes_data = [
        {
            "name": t["name"] if isinstance(t, dict) else t.name,
            "title": t["title"] if isinstance(t, dict) else t.title,
            "className": t["className"] if isinstance(t, dict) else t.class_name,
        }
        for t in themes
    ]
    bootstrap_html = _indent(
        build_bootstrap_html(
            default_theme,
            switcher_enabled,
            script_json(themes_data),
            hash_links=hash_links,
            background_patterns=background_patterns,
            server_preference=server_preference,
        ),
        " " * 16,
    )

    def region(identifier: str, name: str, sequence: int, slot: str) -> str:
        return f"""    region {identifier} (
        name: {name}
        type: staticContent
        source {{
            htmlCode:
                ```html
{bootstrap_html}
                ```
        }}
        layout {{
            sequence: {sequence}
            slot: {slot}
        }}
        appearance {{
            template: @/blank-with-attributes
            templateOptions: #DEFAULT#
        }}
        advanced {{
            htmlDomId: {identifier}
        }}
    )
"""

    return (
        "\n"
        + region(BOOTSTRAP_REGION_IDS[0], "Theme Factory Bootstrap", 10, "banner")
        + "\n"
        + region(BOOTSTRAP_REGION_IDS[1], "Theme Factory Bootstrap (Dialog)", 11, "breadcrumbBar")
        + ("\n" + build_preference_item(BOOTSTRAP_REGION_IDS[0]) if server_preference else "")
    )


def build_switcher_entries(themes: list) -> str:
    """Generate static navigation-bar list entries in the grammar SQLcl 26.2 exports.

    The parent entry gets list attribute 2 (Universal Theme navigation bar: additional
    list item classes) so the runtime can find `.t-NavigationBar-item.theme-factory-managed-switcher`.
    """

    def entry(identifier: str, label: str, sequence: int, parent: Optional[str], extra: str = "") -> str:
        parent_line = f"\n            parentEntry: @{parent}" if parent else ""
        return (
            f"    entry {identifier} (\n"
            f"        label: {label}\n"
            f"        layout {{\n"
            f"            sequence: {sequence}{parent_line}\n"
            f"        }}\n"
            f"        link {{\n"
            f"            target: {{\n"
            f"                type: url\n"
            f"                url: #\n"
            f"            }}\n"
            f"        }}\n"
            f"{extra}"
            f"    )\n"
        )

    parent_extra = (
        "        icon {\n"
        "            imageIconCssClasses: fa-paint-brush\n"
        "        }\n"
        "        userDefinedAttributes {\n"
        f"            2: {SWITCHER_ITEM_CLASS}\n"
        "        }\n"
    )
    chunks = [entry(SWITCHER_PARENT_ID, "Theme", 9000, None, parent_extra)]
    sequence = 9010
    for package in themes:
        name = package["name"] if isinstance(package, dict) else package.name
        title = package["title"] if isinstance(package, dict) else package.title
        chunks.append(entry(f"{SWITCHER_ENTRY_PREFIX}choice-{name}", title, sequence, SWITCHER_PARENT_ID))
        sequence += 10
    chunks.append(entry(f"{SWITCHER_ENTRY_PREFIX}choice-iris", "Iris", sequence, SWITCHER_PARENT_ID))
    return "\n".join(chunks)
