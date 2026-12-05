"""Byte-stable renderers for the Theme Factory APEX runtime fragments."""

import json
from typing import Optional

from lib.theme_factory.errors import PackageError
from lib.theme_factory.manifest import NAME_REGEX
from lib.theme_factory.apexlang_parser import (
    BOOTSTRAP_REGION_IDS, MARKER_HTML, SWITCHER_ENTRY_PREFIX,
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
        # the server's saved choice seeds an empty browser store; a hash link below still wins over it
        extras += """
      var serverTheme = config.serverTheme || "";
      if (/^[a-z0-9-]{1,40}$/.test(serverTheme) && allowed.indexOf(serverTheme) !== -1
          && window.localStorage.getItem(key) === null) {
        window.localStorage.setItem(key, serverTheme);
      }"""
    if hash_links:
        extras += """
      var match = /(?:^#|&)theme=([a-z0-9-]{1,40})(?:&|$)/.exec(window.location.hash);
      if (match) {
        var hashTheme = match[1];
        if (hashTheme === "default") {
          window.localStorage.removeItem(key);
        } else {
          if (hashTheme === "none") { hashTheme = "iris"; }
          if (allowed.indexOf(hashTheme) !== -1) {
            window.localStorage.setItem(key, hashTheme);
          }
        }
      }"""
    server_lines = ('  serverPreference: true,\n  serverTheme: "&P0_THEME_FACTORY_PREFERENCE.",\n'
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
    try {{{extras}
      selected = window.localStorage.getItem(key) || selected;
      if (allowed.indexOf(selected) === -1) {{
        window.localStorage.removeItem(key);
        selected = config.defaultTheme;
      }}
    }} catch (e) {{
      selected = config.defaultTheme;
    }}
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


def build_preference_plsql(theme_names) -> dict:
    """PL/SQL for the optional server-side theme preference (flag: serverPreference in theme-factory.json).

    "save" is the body of the application process THEME_FACTORY_SAVE_PREFERENCE (an Ajax callback that the runtime
    calls with x01 = theme name, or empty for the app default). "seed" is the body of a page 0 before-header process
    that sets the page item P0_THEME_FACTORY_PREFERENCE, which the bootstrap substitutes into serverTheme.
    Both accept only "iris" and the installed theme names, so a request cannot store an arbitrary value.
    """
    names = ["iris", *[str(name) for name in theme_names]]
    for name in names:
        if name != "iris" and NAME_REGEX.fullmatch(name) is None:
            raise PackageError(f"Unsafe theme name '{name}'")
    allowed = ", ".join(f"'{name}'" for name in names)
    save = f"""declare
  l_theme varchar2(40) := apex_application.g_x01;
begin
  if l_theme is null then
    apex_util.remove_preference('THEME_FACTORY_THEME_' || :APP_ID);
  elsif l_theme in ({allowed}) then
    apex_util.set_preference('THEME_FACTORY_THEME_' || :APP_ID, l_theme);
  else
    raise_application_error(-20001, 'Unknown theme');
  end if;
end;"""
    seed = f"""declare
  l_theme varchar2(40) := apex_util.get_preference('THEME_FACTORY_THEME_' || :APP_ID);
begin
  :P0_THEME_FACTORY_PREFERENCE := case when l_theme in ({allowed}) then l_theme end;
end;"""
    return {"save": save, "seed": seed}


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    from lib.theme_factory.discovery import theme_names

    parser = argparse.ArgumentParser(description="Print the PL/SQL for the optional server-side theme preference")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    snippets = build_preference_plsql(theme_names(args.repo_root))
    print("-- Application process THEME_FACTORY_SAVE_PREFERENCE: type PL/SQL code, point Ajax Callback")
    print(snippets["save"])
    print("-- Page 0 process (point: Before Header) that sets the hidden item P0_THEME_FACTORY_PREFERENCE")
    print(snippets["seed"])
