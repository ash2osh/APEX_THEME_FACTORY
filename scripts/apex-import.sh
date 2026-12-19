#!/usr/bin/env bash
# Import applications/ut into app 102 (overwrites the live app). A failed `apex validate` does not stop a
# SQLcl script (pitfalls §4.4), so a separate text-checked validate gates the import; SQLcl also exits 0 on
# silent `apex import` errors (pitfalls §3.10), so import output is checked against the success marker.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"
if [[ ! "$APP_ID" =~ ^[1-9][0-9]*$ ]]; then
  echo "apex-import: APEX_APP_ID must be a positive integer" >&2
  exit 2
fi
if [[ "${1:-}" != "--yes" ]]; then
  read -r -p "This overwrites application $APP_ID in workspace $WORKSPACE from $APP_DIR. Continue? [y/N] " a
  [[ "$a" == "y" || "$a" == "Y" ]] || { echo "aborted"; exit 1; }
fi
# `apex import` ships whatever is on disk: refuse a stale static-file assembly (docs/BUILDING_A_THEME.md "See it in the reference app").
PYTHONPATH="$ROOT" python3 -m lib.theme_factory.sync_static --repo-root "$ROOT" --check >/dev/null \
  || { echo "apex-import: static files are out of date - run scripts/sync-static.sh first; nothing imported" >&2; exit 1; }
"$ROOT/scripts/apex-validate.sh" || { echo "apex-import: validation failed - nothing imported" >&2; exit 1; }
import_out=$(sql -S -name "$CONN" 2>&1 <<SQL
set define off
whenever sqlerror exit failure
apex import -input "$APP_DIR" -workspace "$WORKSPACE" -id $APP_ID
exit
SQL
) || { printf '%s\n' "$import_out" >&2; echo "apex-import: import failed" >&2; exit 1; }
if grep -Eq '^[[:space:]]*ERROR' <<<"$import_out" \
   || { grep -Eq '^[[:space:]]*WARNING' <<<"$import_out" && grep -E '^[[:space:]]*WARNING' <<<"$import_out" | grep -qi 'validation'; } \
   || grep -qi 'import errors' <<<"$import_out" \
   || ! grep -qi 'import successful' <<<"$import_out"; then
  printf '%s\n' "$import_out" >&2
  echo "apex-import: import did not confirm success" >&2
  exit 1
fi
printf '%s\n' "$import_out"
