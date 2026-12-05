# shellcheck shell=bash
# shellcheck disable=SC2034
# Sourced, not executed: the variables below are read by the scripts that source this file
# (apex-export, apex-validate, apex-import, apply-theme, fetch-vendor), so shellcheck cannot see their use here.
# shared settings for the APEXLang round-trip scripts
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONN="${APEX_CONN:-docker-demo}"
APP_ID="${APEX_APP_ID:-102}"
WORKSPACE="${APEX_WORKSPACE:-DEMO}"
APP_DIR="$ROOT/applications/ut"
