#!/usr/bin/env bash
# Make sample-themes/<name> the DEFAULT theme: records defaultTheme in applications/ut/theme-factory.json and applies
# the theme's declarative template options (theme.json) to application.apx. All themes stay loaded;
# a visitor can still switch with #theme=<name> (stored in localStorage) or #theme=default.
# Follow with scripts/sync-static.sh and scripts/apex-import.sh.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
name="${1:?usage: apply-theme.sh <theme-name>  (see sample-themes/)}"
[[ "$name" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]] || { echo "invalid theme name: $name" >&2; exit 1; }
json="$ROOT/sample-themes/$name/theme.json"
[[ -f "$json" ]] || { echo "no such theme: $json" >&2; exit 1; }
python3 - "$ROOT" "$name" "$json" <<'PY'
import json,re,sys
root,name,jp=sys.argv[1:4]
with open(jp, encoding="utf-8") as f:
    th = json.load(f)
tf_path=f"{root}/applications/ut/theme-factory.json"
# UTF-8 and LF explicitly: the platform defaults (cp1252, CRLF on Windows) would rewrite the export
try:
    with open(tf_path, encoding="utf-8") as f:
        document = json.load(f)
except FileNotFoundError:
    document = {}
document["defaultTheme"] = name  # other keys (serverPreference) are kept
with open(tf_path, "w", encoding="utf-8", newline="\n") as f:
    json.dump(document, f, indent=2)
    f.write("\n")
nav=th.get("templateOptions",{}).get("navigationMenuStyle")  # schema v1 key (see schemas/theme-package.schema.json)
if nav:
    # theme.json carries the full class (schemas/theme-package.schema.json); these are the styles application.apx can hold
    if nav not in ("t-TreeNav--styleA", "t-TreeNav--styleB", "t-TreeNav--classic"):
        sys.exit(f"apply-theme: invalid navigationMenuStyle {nav!r}; expected t-TreeNav--styleA, t-TreeNav--styleB or t-TreeNav--classic")
    p=f"{root}/applications/ut/application.apx"
    with open(p, encoding="utf-8") as f:
        s = f.read()
    s2,n=re.subn(r"(\n            )t-TreeNav--(styleA|styleB|classic)\n", lambda m: m.group(1) + nav + "\n", s)
    if n != 1:
        sys.exit(f"apply-theme: expected exactly 1 navigationMenu style option in {p}, found {n}")
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(s2)
print(f"apply-theme: default={name} nav={nav}")
PY
