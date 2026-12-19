"""Uninstall and backup restore operations for APEX Theme Factory."""

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import sys
from typing import List, Optional, Tuple

from lib.theme_factory.apexlang import (
    RUNTIME_JS_URL,
    apply_navigation_menu_style,
    remove_navigation_menu_style,
    set_file_urls,
    build_bootstrap_regions,
    build_switcher_entries,
    canonical_digest,
    insert_switcher_entries,
    inspect_export,
    read_install_state,
    read_registry_document,
    strip_bootstrap_regions,
    strip_preference_item,
    strip_switcher_entries,
    theme_factory_projection,
    TargetExport,
    verify_package_ownership,
    verify_runtime_ownership,
)
from lib.theme_factory.apexlang_parser import last_close_paren, remove_file_blocks
from lib.theme_factory.errors import PackageError
from lib.theme_factory.install import (
    CANCELLED_EXIT_CODE,
    OperationReport,
    UNKNOWN_POST_DIGEST,
    _record_post_digest,
    assert_no_drift,
    create_backup,
    discard_backup,
    export_after_import,
    keep_or_remove_staging,
    load_translations,
    plan_translations,
    restore_translations,
    save_translations,
    utc_stamp,
    make_staging_dir,
    remove_staging_dir,
    require_supported_apex_version,
)
from lib.theme_factory.manifest import NAME_REGEX, SUPPORTED_BASE_THEMES
from lib.theme_factory.sqlcl import SqlclClient, TRANSLATION_SCRIPT


@dataclass(frozen=True)
class UninstallOptions:
    theme_name: str
    connection: str
    workspace: str
    app_id: int
    backup_dir: Optional[Path] = None
    apply: bool = False
    discard_translations: bool = False


@dataclass(frozen=True)
class RestoreOptions:
    connection: str
    workspace: str
    app_id: int
    backup_dir: Path
    apply: bool = False
    discard_later_changes: bool = False
    discard_translations: bool = False


def choose_fallback(current_default: Optional[str], remaining: Tuple[str, ...] | List[str]) -> str:
    rem = sorted(remaining)
    if current_default == "iris":
        return "iris"
    if current_default and current_default in rem:
        return current_default
    if rem:
        return rem[0]
    return "iris"


def validate_theme_name(theme_name: str) -> str:
    if not isinstance(theme_name, str) or not NAME_REGEX.fullmatch(theme_name):
        raise PackageError(
            f"Invalid theme name '{theme_name}'; expected lowercase kebab-case",
            exit_code=2,
        )
    return theme_name


def _remove_theme_from_static_files(static_files_apx: Path, prefix: str) -> None:
    if not static_files_apx.exists():
        return
    content = static_files_apx.read_text(encoding="utf-8")
    new_content = remove_file_blocks(content, lambda path: path.startswith(prefix)).lstrip("\n")
    if not new_content.strip():
        # A component file with no components must be deleted, not left empty (pitfalls §3.4);
        # drop the now-empty static-files directory as well so the export matches a pristine one.
        static_files_apx.unlink()
        static_dir = static_files_apx.parent / "static-files"
        if static_dir.exists() and not any(path.is_file() for path in static_dir.rglob("*")):
            shutil.rmtree(static_dir)
        return
    static_files_apx.write_text(new_content, encoding="utf-8", newline="\n")


def _remove_theme_from_app_css(app_apx: Path, theme_name: str, css_urls: Optional[list[str]] = None) -> None:
    if not app_apx.exists():
        return
    content = app_apx.read_text(encoding="utf-8")
    urls = inspect_export(app_apx.parent).css_urls if css_urls is None else css_urls
    remaining = [url for url in urls if not url.startswith(f"#APP_FILES#theme-factory/packages/{theme_name}/")]
    app_apx.write_text(set_file_urls(content, "css", remaining), encoding="utf-8", newline="\n")


def _remove_runtime_from_app(app_apx: Path, js_urls: Optional[list[str]] = None) -> None:
    if not app_apx.exists():
        return
    content = app_apx.read_text(encoding="utf-8")
    urls = inspect_export(app_apx.parent).javascript_urls if js_urls is None else js_urls
    remaining = [url for url in urls if url != RUNTIME_JS_URL]
    app_apx.write_text(set_file_urls(content, "javaScript", remaining), encoding="utf-8", newline="\n")


def _restore_navigation_menu_style(app_apx: Path, registry: dict) -> None:
    """Put back the navigation menu style the first install recorded (none recorded: leave it)."""
    if "originalNavigationMenuStyle" not in registry:
        return
    style = registry["originalNavigationMenuStyle"]
    content = app_apx.read_text(encoding="utf-8")
    restored = apply_navigation_menu_style(content, style) if style else remove_navigation_menu_style(content)
    app_apx.write_text(restored, encoding="utf-8", newline="\n")


def _rewrite_page_zero(target: TargetExport, regions_code: Optional[str]) -> None:
    """Strip owned bootstrap regions and, when other packages remain, regenerate them."""
    if not target.page_zero_file or not target.page_zero_file.exists():
        return
    text = strip_bootstrap_regions(strip_preference_item(target.page_zero_file.read_text(encoding="utf-8")))
    if regions_code:
        last_paren = last_close_paren(text, "Page 0")
        text = text[:last_paren].rstrip() + "\n" + regions_code + "\n)\n"
    target.page_zero_file.write_text(text, encoding="utf-8", newline="\n")


def _rewrite_navigation(target: TargetExport, entries_code: Optional[str]) -> None:
    if not target.navigation_file or not target.navigation_file.exists():
        return
    text = strip_switcher_entries(target.navigation_file.read_text(encoding="utf-8"))
    if entries_code and target.navigation_list_alias:
        text = insert_switcher_entries(text, target.navigation_list_alias, entries_code)
    target.navigation_file.write_text(text, encoding="utf-8", newline="\n")


def plan_and_apply_uninstall(staged_dir: Path, theme_name: str) -> None:
    theme_name = validate_theme_name(theme_name)
    staged_dir = staged_dir.resolve()
    target = inspect_export(staged_dir)
    # 1. Check packages dir
    packages_root = (
        staged_dir / "shared-components/static-files/theme-factory/packages"
    ).resolve()
    theme_pkg_dir = (packages_root / theme_name).resolve()
    if not theme_pkg_dir.is_relative_to(packages_root):
        raise PackageError(f"Theme path escapes package namespace: {theme_name}")
    installed_packages, _default_theme, _switcher_enabled = read_install_state(staged_dir)
    registry_document = read_registry_document(staged_dir)
    verify_runtime_ownership(staged_dir, registry_document)
    installed_package = next((package for package in installed_packages if package.name == theme_name), None)
    if not installed_package:
        raise PackageError(f"Theme '{theme_name}' is not owned by the Theme Factory registry")
    verify_package_ownership(staged_dir, installed_package)
    installed_version_dir = theme_pkg_dir / installed_package.version
    shutil.rmtree(installed_version_dir)
    theme_pkg_dir.rmdir()

    static_files_apx = target.static_files_file
    _remove_theme_from_static_files(static_files_apx, f"theme-factory/packages/{theme_name}/")

    app_apx = target.application_file
    _remove_theme_from_app_css(app_apx, theme_name, target.css_urls)

    # 2. Registry: last package removes every Theme Factory trace, otherwise regenerate
    registry_file = staged_dir / "shared-components/static-files/theme-factory/runtime/registry.json"
    reg = registry_document or {"themes": []}
    themes = [t for t in reg.get("themes", []) if t["name"] != theme_name]
    if not themes:
        runtime_dir = staged_dir / "shared-components/static-files/theme-factory/runtime"
        if runtime_dir.exists():
            shutil.rmtree(runtime_dir)
        namespace_root = staged_dir / "shared-components/static-files/theme-factory"
        if namespace_root.exists() and not any(path.is_file() for path in namespace_root.rglob("*")):
            shutil.rmtree(namespace_root)
        _remove_theme_from_static_files(static_files_apx, "theme-factory/runtime/")
        _remove_runtime_from_app(app_apx, target.javascript_urls)
        _restore_navigation_menu_style(app_apx, reg)
        _rewrite_page_zero(target, None)
        _rewrite_navigation(target, None)
        return

    reg["themes"] = themes
    new_default = choose_fallback(reg.get("defaultTheme"), [t["name"] for t in themes])
    reg["defaultTheme"] = new_default
    switcher_enabled = bool(reg.get("switcherEnabled", False))
    registry_file.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8", newline="\n")
    remaining = [
        {"name": t["name"], "title": t.get("title", t["name"]), "className": t.get("className", f"app-theme-{t['name']}")}
        for t in themes
    ]
    _rewrite_page_zero(target, build_bootstrap_regions(new_default, switcher_enabled, remaining,
        background_patterns=reg.get("backgroundPatterns", True),
        server_preference=bool(reg.get("serverPreference", False))))
    _rewrite_navigation(target, build_switcher_entries(remaining) if switcher_enabled else None)


def run_uninstall(options: UninstallOptions) -> OperationReport:
    staging: list[Path] = []
    state: dict = {}
    try:
        report = _run_uninstall(options, staging, state)
    except Exception:
        keep_or_remove_staging(staging, state)
        raise
    if report.status != "IMPORTED_POSTCHECK_FAILED":
        for path in staging:
            remove_staging_dir(path)
        report = OperationReport(report.status, report.exit_code, report.backup_dir, None, report.message)
    else:
        print(f"Staged export kept for inspection: {report.staged_dir}")
    return report


def _run_uninstall(options: UninstallOptions, staging: list, state: dict) -> OperationReport:
    validate_theme_name(options.theme_name)
    sqlcl = SqlclClient(options.connection)
    target_meta = sqlcl.preflight(options.workspace, options.app_id)
    require_supported_apex_version(target_meta.apex_version)
    plan_translations(sqlcl, target_meta, options.discard_translations)

    staging_temp = make_staging_dir("apex-theme-factory-uninst-")
    staging.append(staging_temp)
    try:
        staged_dir = sqlcl.export_apexlang(options.app_id, staging_temp)
    except Exception as exc:
        if isinstance(exc, PackageError) and exc.exit_code == 3:
            raise
        raise PackageError(f"Failed to export application: {exc}", exit_code=5) from exc

    target = inspect_export(staged_dir)
    if target.theme_number != 42 or target.base_theme not in SUPPORTED_BASE_THEMES or target.style != "iris":
        raise PackageError(
            f"Target application {options.app_id} is not Universal Theme 42 / ut-26.1 or ut-26.2 / Iris",
            exit_code=3,
        )

    pre_digest = canonical_digest(staged_dir)

    # Check if theme is present
    theme_prefix = f"theme-factory/packages/{options.theme_name}/"
    css_has_theme = any(url.startswith("#APP_FILES#" + theme_prefix) for url in target.css_urls)
    files_have_theme = (staged_dir / f"shared-components/static-files/{theme_prefix}").exists()

    if not css_has_theme and not files_have_theme:
        print(f"Theme '{options.theme_name}' is not installed in application {options.app_id}.")
        print("Status: ALREADY_ABSENT")
        return OperationReport(
            status="ALREADY_ABSENT",
            exit_code=0,
            backup_dir=None,
            staged_dir=None,
            message="Theme not found in target",
        )

    # Immutable backup of the untouched export (apply only: a dry run writes nothing lasting)
    backup_dir = None
    if options.apply:
        backup_dir = create_backup(
            options.backup_dir, options.workspace, options.app_id, f"uninstall-{options.theme_name}", staged_dir, {
                "appId": target_meta.app_id,
                "alias": target_meta.alias,
                "name": target_meta.name,
                "workspace": target_meta.workspace,
                "apexVersion": target_meta.apex_version,
                "uninstalledTheme": options.theme_name,
                "timestamp": utc_stamp(),
                "preExportDigest": pre_digest,
            })
        saved_translations = save_translations(sqlcl, options.app_id, backup_dir)

    # Mutate staged export
    try:
        plan_and_apply_uninstall(staged_dir, options.theme_name)
        staged_digest = canonical_digest(staged_dir)
        staged_projection = theme_factory_projection(staged_dir)

        # Validate
        try:
            sqlcl.validate(staged_dir, options.workspace)
        except PackageError as exc:
            raise PackageError(f"Staged export validation failed: {exc}", exit_code=5) from exc
    except PackageError:
        # Nothing has been imported yet, so the application is unchanged and this run's backup has nothing to keep.
        discard_backup(backup_dir)
        raise

    # Drift guard
    assert_no_drift(sqlcl, options.app_id, pre_digest, "during staging")

    # Dry-run (target untouched: post-operation state == pre-export state)
    if not options.apply:
        print("\nUninstall Summary:")
        print(f"  App ID:    {target_meta.app_id} ({target_meta.name})")
        print(f"  Workspace: {target_meta.workspace}")
        print(f"  Theme:     {options.theme_name}")
        print(f"  Staged Digest: {staged_digest}")
        print("  Backup:    none (dry run; --apply writes one before importing)")
        print("\nStatus: STAGED_ONLY (dry-run, no database changes applied)")
        return OperationReport(
            status="STAGED_ONLY",
            exit_code=0,
            backup_dir=None,
            staged_dir=None,
            message="Dry-run uninstall completed",
        )

    # Apply Confirmation
    print("\nUninstall Confirmation:")
    print(f"  App ID:    {target_meta.app_id} ({target_meta.name})")
    print(f"  Workspace: {target_meta.workspace}")
    print(f"  Theme:     {options.theme_name}")

    try:
        typed = input(f"Type application ID {options.app_id} to uninstall: ").strip()
    except EOFError:
        typed = ""

    if typed != str(options.app_id):
        print(f"Confirmation mismatch (received '{typed}', expected '{options.app_id}'). Target untouched.")
        print("Status: TARGET_UNTOUCHED")
        _record_post_digest(backup_dir, pre_digest)
        return OperationReport(
            status="TARGET_UNTOUCHED",
            exit_code=CANCELLED_EXIT_CODE,
            backup_dir=backup_dir,
            staged_dir=staged_dir,
            message="Target untouched due to confirmation mismatch",
        )

    assert_no_drift(sqlcl, options.app_id, pre_digest, "while waiting for confirmation")

    try:
        sqlcl.import_apexlang(staged_dir, options.workspace, options.app_id)
    except PackageError as exc:
        state["imported"] = True  # a failed import may still have replaced part of the application
        _record_post_digest(backup_dir, UNKNOWN_POST_DIGEST)
        raise PackageError(f"Import failed during uninstall: {exc}", exit_code=5) from exc
    state["imported"] = True
    restore_translations(sqlcl, target_meta, options.workspace, saved_translations)

    # The post-operation digest is recorded before any comparison (see install.py).
    post_temp = make_staging_dir(prefix="apex-theme-factory-uninstall-post-")
    try:
        post_dir = export_after_import(sqlcl, options.app_id, post_temp, backup_dir)
        _record_post_digest(backup_dir, canonical_digest(post_dir))
        post_projection = theme_factory_projection(post_dir)
        if post_projection != staged_projection:
            differing = sorted(key for key in staged_projection if staged_projection[key] != post_projection.get(key))
            print(f"Post-import export differs from the staged transaction in: {', '.join(differing)}")
            print("Status: IMPORTED_POSTCHECK_FAILED")
            return OperationReport(
                status="IMPORTED_POSTCHECK_FAILED", exit_code=6, backup_dir=backup_dir,
                staged_dir=staged_dir, message="Uninstall export differs from staged transaction",
            )
        post_target = inspect_export(post_dir)
        package_path = post_dir / f"shared-components/static-files/{theme_prefix}"
        if any(url.startswith("#APP_FILES#" + theme_prefix) for url in post_target.css_urls) or package_path.exists():
            print("Status: IMPORTED_POSTCHECK_FAILED")
            return OperationReport(
                status="IMPORTED_POSTCHECK_FAILED", exit_code=6, backup_dir=backup_dir,
                staged_dir=staged_dir, message="Uninstall imported but postcheck verification failed",
            )
    finally:
        shutil.rmtree(post_temp, ignore_errors=True)

    print(f"\nResult: UNINSTALLED theme '{options.theme_name}' from application {options.app_id}.")
    print("Status: UNINSTALLED")
    return OperationReport(
        status="UNINSTALLED",
        exit_code=0,
        backup_dir=backup_dir,
        staged_dir=None,
        message=f"Theme {options.theme_name} successfully uninstalled",
    )


def run_restore(options: RestoreOptions) -> OperationReport:
    backup_path = options.backup_dir.resolve()
    target_json_path = backup_path / "target.json"
    apexlang_path = backup_path / "apexlang"

    if not target_json_path.exists() or not apexlang_path.exists():
        raise PackageError(f"Invalid backup directory: missing target.json or apexlang/ in {backup_path}")

    try:
        metadata = json.loads(target_json_path.read_text(encoding="utf-8"))
        backup_app_id = int(metadata.get("appId", 0))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise PackageError(f"Invalid target.json in backup {backup_path}: {exc}") from exc
    if not isinstance(metadata, dict):
        raise PackageError(f"Invalid target.json in backup {backup_path}: expected JSON object")
    if str(metadata.get("workspace", "")).upper() != options.workspace.upper():
        raise PackageError(
            f"Backup workspace '{metadata.get('workspace')}' does not match requested workspace '{options.workspace}'"
        )
    if backup_app_id != options.app_id:
        raise PackageError(
            f"Backup appId '{metadata.get('appId')}' does not match requested appId '{options.app_id}'"
        )

    backup_digest = canonical_digest(apexlang_path)
    recorded_digest = metadata.get("preExportDigest")
    if not isinstance(recorded_digest, str) or backup_digest != recorded_digest:
        raise PackageError("Backup digest does not match target.json; restore refused")

    sqlcl = SqlclClient(options.connection)
    target_meta = sqlcl.preflight(options.workspace, options.app_id)
    require_supported_apex_version(target_meta.apex_version)
    plan_translations(sqlcl, target_meta, options.discard_translations)
    if not options.discard_translations and metadata.get("translationsDigest"):
        sqlcl.keep_translations = True
    if sqlcl.keep_translations and not (apexlang_path / TRANSLATION_SCRIPT).is_file():
        raise PackageError(
            f"Application {options.app_id} has translations, and this backup doesn't: it was made without them, so "
            "restoring it would empty them. Pass --discard-translations to accept that.", exit_code=3,
        )
    saved_translations = load_translations(backup_path, metadata) if sqlcl.keep_translations else []

    live_temp = make_staging_dir(prefix="apex-theme-factory-restore-live-")
    try:
        live_dir = sqlcl.export_apexlang(options.app_id, live_temp)
        live_digest = canonical_digest(live_dir)
    finally:
        shutil.rmtree(live_temp, ignore_errors=True)

    print("\nRestore Preflight:")
    print(f"  App ID:        {target_meta.app_id} ({target_meta.name})")
    print(f"  Workspace:     {target_meta.workspace}")
    print(f"  Live Digest:   {live_digest}")
    print(f"  Backup Digest: {backup_digest}")

    # Stale-version guard: the backup records how the application looked right after the
    # operation it preceded. If the live application no longer matches that, someone changed
    # it since, and restoring would silently discard those changes.
    post_operation_digest = metadata.get("postOperationDigest")
    if isinstance(post_operation_digest, str) and live_digest not in (post_operation_digest, backup_digest):
        if post_operation_digest == UNKNOWN_POST_DIGEST:
            message = (
                f"The operation this backup preceded did not finish cleanly, so it is unknown whether application "
                f"{options.app_id} changed since. Restoring may discard later changes; re-run with "
                "--discard-later-changes to accept that."
            )
        else:
            message = (
                f"Application {options.app_id} has changed since this backup's operation completed "
                "(live export digest differs from the recorded post-operation digest). Restoring would "
                "discard those later changes; re-run with --discard-later-changes to accept that."
            )
        if not options.discard_later_changes:
            raise PackageError(message, exit_code=7)
        print(f"WARNING: {message.split('; re-run')[0]}. Proceeding because --discard-later-changes was given.")
    elif post_operation_digest is None:
        print("  Note: this backup predates post-operation digest recording; later changes cannot be detected.")

    if not options.apply:
        print("\nStatus: STAGED_ONLY (dry-run, backup validated, target untouched)")
        return OperationReport(
            status="STAGED_ONLY",
            exit_code=0,
            backup_dir=backup_path,
            staged_dir=None,
            message="Restore dry-run completed",
        )

    try:
        typed = input(f"Type application ID {options.app_id} to restore: ").strip()
    except EOFError:
        typed = ""

    if typed != str(options.app_id):
        print("Confirmation mismatch. Target untouched.")
        print("Status: TARGET_UNTOUCHED")
        return OperationReport(
            status="TARGET_UNTOUCHED",
            exit_code=CANCELLED_EXIT_CODE,
            backup_dir=backup_path,
            staged_dir=None,
            message="Restore cancelled by user",
        )

    assert_no_drift(sqlcl, options.app_id, live_digest, "while waiting for confirmation")

    try:
        sqlcl.import_apexlang(apexlang_path, options.workspace, options.app_id)
    except PackageError as exc:
        raise PackageError(f"Import failed during restore: {exc}", exit_code=5) from exc
    restore_translations(sqlcl, target_meta, options.workspace, saved_translations)

    post_temp = make_staging_dir(prefix="apex-theme-factory-restore-post-")
    try:
        restored_dir = sqlcl.export_apexlang(options.app_id, post_temp)
        if canonical_digest(restored_dir) != backup_digest:
            print("Status: IMPORTED_POSTCHECK_FAILED")
            return OperationReport(
                status="IMPORTED_POSTCHECK_FAILED", exit_code=6, backup_dir=backup_path,
                staged_dir=None, message="Restore imported but postcheck digest did not match",
            )
    finally:
        shutil.rmtree(post_temp, ignore_errors=True)

    print(f"\nResult: RESTORED application {options.app_id} from {backup_path}.")
    print("Status: RESTORED")
    return OperationReport(
        status="RESTORED",
        exit_code=0,
        backup_dir=backup_path,
        staged_dir=None,
        message="Application successfully restored from backup",
    )


def run_uninstall_cli(args) -> None:
    if getattr(args, "package_root", None):
        from lib.theme_factory.archive import verify_package

        theme_name = verify_package(args.package_root).name
    else:
        theme_name = args.theme
    options = UninstallOptions(
        theme_name=validate_theme_name(theme_name),
        connection=args.connection,
        workspace=args.workspace,
        app_id=args.app_id,
        backup_dir=getattr(args, "backup_dir", None),
        apply=getattr(args, "apply", False),
        discard_translations=getattr(args, "discard_translations", False),
    )
    report = run_uninstall(options)
    if report.exit_code != 0:
        sys.exit(report.exit_code)


def run_restore_cli(args) -> None:
    options = RestoreOptions(
        connection=args.connection,
        workspace=args.workspace,
        app_id=args.app_id,
        backup_dir=args.backup,
        apply=getattr(args, "apply", False),
        discard_later_changes=getattr(args, "discard_later_changes", False),
        discard_translations=getattr(args, "discard_translations", False),
    )
    report = run_restore(options)
    if report.exit_code != 0:
        sys.exit(report.exit_code)
