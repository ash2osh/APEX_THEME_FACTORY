# Command & Switch Reference

One page for every command, flag, and environment variable in APEX Theme Factory.
All install/uninstall/restore commands **dry-run by default** — pass `--apply` when you are ready to import.

> New here? Start with [Get started](GET_STARTED.md).

---

## 1. Install one theme (`install.sh` / `install.ps1`)

Run from inside an extracted single-theme ZIP folder.

```bash
# Linux / macOS
./install.sh --connection <CONN> --workspace <WS> --app-id <ID> [--apply]

# Windows PowerShell
powershell -ExecutionPolicy Bypass -File .\install.ps1 --connection <CONN> --workspace <WS> --app-id <ID> [--apply]
```

Underlying Python command: `python3 -m lib.theme_factory.cli install --package-root <DIR> ...`

| Switch | Required | Default | What it does |
|---|---|---|---|
| `--package-root <DIR>` | CLI only | current folder (in wrapper) | Extracted theme package folder. Repeat to install several packages in one transaction (last listed = default unless `--default-theme` is set). |
| `--connection <NAME>` | Yes | — | SQLcl saved connection name (`sql -name <NAME>`). |
| `--workspace <WS>` | Yes | — | Target APEX workspace name. |
| `--app-id <ID>` | Yes | — | Target APEX application ID. |
| `--default-theme <name\|iris>` | No | last theme listed | Theme shown before a visitor picks one. Use `iris` to keep the app's own Iris style (or custom Theme Roller style built on Iris) as default. |
| `--with-switcher` | No | enabled when installing multiple themes | Show the navigation-bar **Theme** menu. |
| `--without-switcher` | No | — | Install without the navigation-bar **Theme** menu. |
| `--background-patterns <on\|off>` | No | `on` (fresh install) | App default for canvas background patterns. Omitted preserves the currently installed default. |
| `--server-preference` | No | off | Save each signed-in user's theme choice in APEX (one Per User hidden Page 0 item, no PL/SQL processes). |
| `--no-server-preference` | No | — | Turn off server-side preference storage again. Omitted preserves the currently installed setting. |
| `--backup-dir <DIR>` | No | `theme-factory-backups/` | Folder where pre-install app backups are saved. |
| `--apply` | No | dry-run | Import the modified app into the database. Without it, nothing is changed. |
| `--yes` | No | prompt for app ID | Skip the typed app-ID confirmation when using `--apply`. |
| `--discard-translations` | No | stop on legacy translations | Proceed even if the app uses Application-Based translations (APEXLang import clears them). |

---

## 2. Install multiple / all themes (`scripts/install-all-themes.sh` / `.ps1`)

Run from the repository root to package and install multiple themes with the switcher menu in one transaction.

```bash
# Preview (dry-run)
scripts/install-all-themes.sh --app-id 102

# Install all 9 themes, keeping Iris as default and enabling server-side preference
scripts/install-all-themes.sh --app-id 102 --default-theme iris --server-preference --apply
```

PowerShell equivalent: `.\scripts\install-all-themes.ps1 ...`

| Switch | Required | Default | What it does |
|---|---|---|---|
| `--app-id <ID>` | Yes | — | Target APEX application ID. |
| `--connection <NAME>` | No | `$APEX_CONN` or `docker-demo` | SQLcl saved connection name. |
| `--workspace <WS>` | No | `$APEX_WORKSPACE` or `DEMO` | Target APEX workspace name. |
| `--themes <LIST>` | No | all 10 sample themes | Comma-separated theme names built from `sample-themes/`. |
| `--packages <LIST>` | No | — | Comma-separated prebuilt package ZIP paths (overrides `--themes`). |
| `--default-theme <name\|iris>` | No | last theme listed | Theme shown by default (`iris` keeps the app's own style). |
| `--with-switcher` | No | default | Enable the navigation-bar **Theme** menu. |
| `--without-switcher` | No | — | Install without the navigation-bar **Theme** menu. |
| `--background-patterns <on\|off>` | No | `on` (fresh install) | Set the app default for canvas background patterns. |
| `--server-preference` / `--no-server-preference` | No | keep existing (off on fresh install) | Enable or disable Per User Page 0 preference persistence for signed-in users. |
| `--backup-dir <DIR>` | No | `theme-factory-backups/` | Backup root folder. |
| `--apply` | No | dry-run | Import into the database. |
| `--yes` | No | prompt for app ID | Skip typed confirmation with `--apply`. |
| `--discard-translations` | No | stop on legacy translations | Allow import to clear Application-Based translations. |

---

## 3. Remove a theme (`uninstall.sh` / `uninstall.ps1`)

Removes one theme cleanly. When the last theme is removed, the installer restores the app's original navigation menu style.

```bash
./uninstall.sh --connection <CONN> --workspace <WS> --app-id <ID> [--apply]
# or from the CLI by name:
python3 -m lib.theme_factory.cli uninstall --theme linen --connection <CONN> --workspace <WS> --app-id <ID> [--apply]
```

| Switch | Required | What it does |
|---|---|---|
| `--theme <NAME>` | One of `--theme` / `--package-root` | Theme name to remove. |
| `--package-root <DIR>` | One of `--theme` / `--package-root` | Read theme name from extracted package folder (wrapper default). |
| `--connection <NAME>` | Yes | SQLcl saved connection name. |
| `--workspace <WS>` | Yes | Target APEX workspace name. |
| `--app-id <ID>` | Yes | Target APEX application ID. |
| `--backup-dir <DIR>` | No | Where pre-uninstall backup is saved (default: `theme-factory-backups/`). |
| `--apply` | No | Import the updated app (omit for dry-run). |
| `--discard-translations` | No | Allow import to clear Application-Based translations. |

---

## 4. Restore from backup (`restore.sh` / `restore.ps1`)

```bash
./restore.sh --connection <CONN> --workspace <WS> --app-id <ID> --backup <BACKUP_DIR> [--apply]
```

| Switch | Required | What it does |
|---|---|---|
| `--connection <NAME>` | Yes | SQLcl saved connection name. |
| `--workspace <WS>` | Yes | Target APEX workspace name. |
| `--app-id <ID>` | Yes | Target APEX application ID. |
| `--backup <DIR>` | Yes | Path to the backup folder created before install/uninstall. |
| `--apply` | No | Perform the restore (omit for dry-run). |
| `--discard-later-changes` | No | Allow restoring even if the app changed after the backup was taken. |
| `--discard-translations` | No | Allow import to clear Application-Based translations. |

---

## 5. Theme authoring & packaging (`scripts/theme.sh` / `.ps1`)

Wraps `python3 -m lib.theme_factory.cli`.

| Subcommand | Switches | What it does |
|---|---|---|
| `new <name>` | `[--repo-root DIR] [--recipe FILE] [--title STR] [--tagline STR] [--mode light\|dark] [--json]` | Scaffold a new theme package from a recipe or neutral defaults. |
| `font add <name>` | `--family NAME --metadata-url URL --source-revision SHA --weights LIST [--repo-root DIR] [--dry-run] [--json]` | Download and convert pinned static WOFF2 font faces + license. |
| `check <name>` | `[--repo-root DIR] [--json]` | Run offline author checks (recipe drift, CSS policy, contrast pairs, fonts, manifest). |
| `adapters` | `[--repo-root DIR] [--check]` | Render shared adapter segments from `theme-templates/adapters/` into theme CSS (`--check` exits `1` on drift). |
| `responsive` | `[--repo-root DIR] [--check]` | Render `css/apex/responsive.css` from theme recipes (`--check` exits `1` on drift). |
| `package` | `(--theme NAME \| --theme-root DIR) --output-dir DIR [--repo-root DIR]` | Build a single-theme distributable ZIP + checksums. |
| `verify-package` | `(--package ZIP \| --package-root DIR)` | Verify package manifest and SHA-256 checksums. |
| `cover <name>` | `--output PATH [--repo-root DIR] [--apply] [--overwrite] [--json]` | Capture a checked theme cover JPEG through Chrome. |
| `release <name>` | `[--repo-root DIR] [--offline] [--connection NAME] [--workspace WS] [--app-id 9010] [--url URL]` | Check, package, and (unless `--offline`) install & live-smoke test in a disposable consumer app. |

---

## 6. Demo builder & helper scripts

| Script | Switches | What it does |
|---|---|---|
| `scripts/build-demo.sh` / `.ps1` | `[--output-dir DIR] [--app-id ID]` | Build the public APEXLang demo ZIP (default output: `dist/demo/theme-factory-demo.zip`; no fixed app ID unless `--app-id` is set). |
| `scripts/sync-static.sh` | `[--check]` | Assemble `app.bundle.css`, runtime JS, Page 0 bootstrap, and `applications/ut/shared-components/static-files/`. |
| `scripts/apply-theme.sh` | `<theme-name>` | Set the default theme and nav style for reference app `102` (`applications/ut/theme-factory.json`). |
| `scripts/fetch-vendor.sh` | `[--reference]` | Fetch Alpine.js vendor files and/or local-only UT/Iris reference CSS+JS (honors `UT_VERSION`, `APEX_ORIGIN`, `ALPINE_VERSION`). |
| `scripts/reset-consumer.sh` | `[--connection NAME] [--workspace WS] [--app-id 9010] [--yes]` | Reset the disposable consumer app (refuses IDs outside `9000–9099`). |
| `scripts/apex-export.sh` | Uses env vars (`APEX_CONN`, `APEX_APP_ID`) | Export reference app as split APEXLang into `applications/ut/`. |
| `scripts/apex-validate.sh` | Uses env vars (`APEX_CONN`, `APEX_WORKSPACE`) | Compile-check `applications/ut/` against APEX. |
| `scripts/apex-import.sh` | `[--yes]` + env vars | Verify static sync, validate, and import `applications/ut/` into the live app (overwrites app). |
| `scripts/check-agent-layout.sh` | — | Verify `.agents/skills` symlinks and agent layout. |

---

## 7. Consumer CSS linter (`tools/consumer_css_lint.py`)

Checks your app's own CSS against the [Consumer CSS guide](CONSUMER_CSS.md).

```bash
python3 tools/consumer_css_lint.py path/to/app.css [--strict] [--json]
```

| Switch | What it does |
|---|---|
| `files ...` | One or more CSS files to lint. |
| `--strict` | Fail on warnings as well as errors (exit non-zero). |
| `--json` | Emit machine-readable JSON findings. |

---

## 8. Live browser audit (`tools/page_audit.py`)

Audits pages across themes in the running browser daemon (Firefox by default).

```bash
# Local reference app (injecting current repo CSS without importing)
python3 tools/page_audit.py --label live --base http://localhost:8181/ords/r/demo/ut \
  --pages 500,405,406,1402 --themes linen,citrus-pop --inject-css --out scratch/audit.jsonl

# Signed-in consumer app on another server (never types a URL into the tab)
python3 tools/page_audit.py --attach --label consumer --base https://apex.example.com/ords/r/ws/app \
  --pages 1,10,20 --dialogs 21:20 --themes linen,citrus-pop --out scratch/consumer.jsonl
```

| Switch | Default | What it does |
|---|---|---|
| `--label <LABEL>` | required | Label written into each JSONL record (e.g. `26.2`). |
| `--base <URL>` | required | Base friendly URL of the app (no trailing slash). |
| `--out <FILE>` | required | Output JSON Lines path. |
| `--themes <LIST>` | default set | Comma-separated theme names to sweep. |
| `--pages <LIST>` | all app pages | Comma-separated page numbers. |
| `--widths <LIST>` | `375` | Comma-separated phone widths for overflow checks. |
| `--inject-css` | off | Load current checkout's theme CSS into each page without importing. |
| `--css-port <PORT>` | auto | HTTP port for `--inject-css` (set distinct ports for parallel runs). |
| `--app-dir <DIR>` | `applications/ut` | APEXLang export used to discover pages and dialogs. |
| `--resume` | off | Skip pages already in `--out` and append. |
| `--screenshots <DIR>` | off | Save full-page PNGs per page and width. |
| `--chart-reload` | off | Reload SVG chart pages per theme (JET charts paint once). |
| `--attach` | off | Audit an already signed-in remote tab using `srcdoc` frames and real link clicks. |
| `--tab <INDEX>` | first signed-in | Tab index to attach to (with `--attach`). |
| `--dialogs <SPEC>` | read from `--app-dir` | Dialog map as `DIALOG[=alias]:PARENT,...` (e.g. `21:20,22:21`). |

---

## 9. Environment variables

| Variable | Default | Used by |
|---|---|---|
| `APEX_CONN` | `docker-demo` | Round-trip scripts and `scripts/install-all-themes.sh`. |
| `APEX_WORKSPACE` | `DEMO` | Round-trip scripts and `scripts/install-all-themes.sh`. |
| `APEX_APP_ID` | `102` | `apex-export.sh`, `apex-import.sh`. |
| `APEX_ORIGIN` | `http://localhost:8181` | `fetch-vendor.sh`. |
| `UT_VERSION` | `26.1 26.2` | `fetch-vendor.sh --reference` (e.g. `UT_VERSION=26.2`). |
| `ALPINE_VERSION` | `3.17.2` | `fetch-vendor.sh` (pinned SHA-256 verified). |
| `THEME_FACTORY_BROWSER` | `firefox` | Browser daemon / audit backend (`firefox` or `chrome`). |
| `THEME_FACTORY_FIREFOX_MCP_SOCKET` | `$XDG_RUNTIME_DIR/firefox-mcp/firefox-mcp.sock` | `tools/firefox_mcp_daemon.py`. |
| `THEME_FACTORY_FIREFOX_MCP_TIMEOUT` | `60` | `tools/firefox_mcp_daemon.py` (seconds). |
| `THEME_FACTORY_FIREFOX_MCP_TOKEN_DIR` | per-user state dir | `tools/firefox_mcp_daemon.py` (Windows TCP token). |
| `THEME_FACTORY_FIREFOX_MCP_EXECUTABLE` | `npx` | `tools/firefox_mcp_daemon.py`. |
| `THEME_FACTORY_CHROME_MCP_*` | see [Chrome daemon docs](CHROME_DEVTOOLS_MCP.md) | `tools/chrome_mcp_daemon.py`. |
