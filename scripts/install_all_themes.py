#!/usr/bin/env python3
"""Install several Theme Factory packages into one APEX application in a single guarded transaction.

A thin front end over lib.theme_factory.install.run_install: the same preflight, backup, drift
guard, validation and post-check as `scripts/theme.sh install`. Themes named with --themes are
built fresh from sample-themes/ (dist/ may hold stale builds — pitfalls §5.5); --packages takes
exact archives, as the release batch does. The last package listed becomes the default theme unless
--default-theme is given.
A navigation bar that is not a static list is refused, never rewritten (see MANUAL-INSTALL.md).
"""

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from lib.theme_factory.archive import build_package, extract_package
from lib.theme_factory.discovery import theme_names
from lib.theme_factory.errors import PackageError
from lib.theme_factory.cli import default_theme_name
from lib.theme_factory.install import InstallOptions, run_install


def parse_args(argv=None):
    default_themes = theme_names(repo_root)
    parser = argparse.ArgumentParser(
        description="Install Theme Factory packages into an APEX application with switcher support."
    )
    default_conn = os.environ.get("APEX_CONN") or "docker-demo"
    default_workspace = (os.environ.get("APEX_WORKSPACE") or "DEMO").strip().upper()
    parser.add_argument("--app-id", type=int, required=True, help="Target APEX application ID (required)")
    parser.add_argument("--connection", default=default_conn, help=f"SQLcl saved connection name (default: {default_conn}; env: APEX_CONN)")
    parser.add_argument("--workspace", default=default_workspace, type=lambda value: value.strip().upper(), help=f"Target APEX workspace name (default: {default_workspace}; env: APEX_WORKSPACE)")
    parser.add_argument(
        "--themes",
        default=",".join(default_themes),
        help=f"Comma-separated themes to build from sample-themes/ (default: {','.join(default_themes)})",
    )
    parser.add_argument("--packages", help="Comma-separated package ZIPs to install as-is (overrides --themes)")
    parser.add_argument("--background-patterns", choices=("on", "off"),
                        help="Set the application default for background patterns (fresh installs default to on)")
    parser.add_argument("--server-preference", action=argparse.BooleanOptionalAction, default=None,
                        help="Also keep each signed-in user's theme choice in APEX (a Per User page 0 item, saved as a user "
                        "preference). Off by default; --no-server-preference turns it off again. Omitted: "
                        "keep the installed setting")
    switcher_group = parser.add_mutually_exclusive_group()
    switcher_group.add_argument("--with-switcher", dest="switcher", action="store_true", default=True,
                                help="Enable the navigation-bar theme switcher (default)")
    switcher_group.add_argument("--without-switcher", dest="switcher", action="store_false",
                                help="Install without the navigation-bar switcher")
    parser.add_argument("--default-theme", default=None, type=default_theme_name,
                        help="Theme shown when a visitor has not picked one: a listed or installed theme name, or 'iris' for the app's own style (stock Iris or a custom style built on Iris). Default: the last theme listed")
    parser.add_argument("--backup-dir", type=Path, default=repo_root / "theme-factory-backups",
                        help="Backup root (default: theme-factory-backups/)")
    parser.add_argument("--apply", action="store_true", help="Import into the database (default is a dry run)")
    parser.add_argument("--yes", action="store_true", help="Skip the typed confirmation with --apply")
    parser.add_argument("--discard-translations", action="store_true",
                        help="Don't keep Application-Based translations: the import empties them")
    return parser.parse_args(argv)


def stage_packages(args, work_dir: Path) -> tuple[Path, ...]:
    """Extracted package roots, in install order."""
    work_dir = Path(work_dir)
    if args.packages:
        zips = [Path(value.strip()) for value in args.packages.split(",") if value.strip()]
    else:
        names = [value.strip() for value in args.themes.split(",") if value.strip()]
        zips = [build_package(repo_root, name, work_dir / "zips" / name) for name in names]
    if not zips:
        raise PackageError("At least one theme or package must be given")
    return tuple(
        extract_package(zip_path, work_dir / "packages" / f"{idx:02d}-{zip_path.stem}")
        for idx, zip_path in enumerate(zips)
    )


def main(argv=None) -> int:
    args = parse_args(argv)
    work_dir = Path(tempfile.mkdtemp(prefix=f"tf-app{args.app_id}-pkgs-"))
    try:
        roots = stage_packages(args, work_dir)
        report = run_install(InstallOptions(
            package_roots=roots,
            connection=args.connection,
            workspace=args.workspace,
            app_id=args.app_id,
            background_patterns=None if args.background_patterns is None else args.background_patterns == "on",
            server_preference=args.server_preference,
            default_theme=args.default_theme,
            switcher_mode="enable" if args.switcher else "disable",
            backup_dir=args.backup_dir,
            apply=args.apply,
            assume_yes=args.yes,
            discard_translations=args.discard_translations,
        ))
    except PackageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.exit_code
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
