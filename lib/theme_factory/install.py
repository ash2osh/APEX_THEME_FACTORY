"""Install transaction and CLI integration for APEX Theme Factory."""

from dataclasses import dataclass
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from typing import Optional

from lib.theme_factory.apexlang import (
    canonical_digest,
    inspect_export,
    plan_install,
    apply_patch,
    TargetExport,
    read_install_state,
    theme_factory_projection,
    verify_package_ownership,
    verify_runtime_ownership,
    read_registry_document,
)
from lib.theme_factory.archive import verify_package
from lib.theme_factory.errors import PackageError
from lib.theme_factory.manifest import SUPPORTED_BASE_THEMES, ThemeManifest
from lib.theme_factory.sqlcl import SqlclClient, TargetMetadata


@dataclass(frozen=True)
class InstallOptions:
    package_roots: tuple[Path, ...]
    connection: str
    workspace: str
    app_id: int
    switcher_mode: str = "preserve"  # "preserve", "enable", "disable"
    backup_dir: Optional[Path] = None
    apply: bool = False
    assume_yes: bool = False
    discard_translations: bool = False
    background_patterns: Optional[bool] = None
    server_preference: Optional[bool] = None
    default_theme: Optional[str] = None  # None: the last package listed; "iris": the app's own style


@dataclass(frozen=True)
class OperationReport:
    status: str
    exit_code: int
    backup_dir: Optional[Path]
    staged_dir: Optional[Path]
    message: str = ""


APEX_26_RE = re.compile(r"^26\.[12](?:\.\d+)?(?:[-+].*)?$")
# Exit codes: 2 package/argument, 3 unsupported target, 4 drift, 5 validation/import,
# 6 post-import verification, 7 explicit cancellation or refused stale restore.
CANCELLED_EXIT_CODE = 7


def require_supported_apex_version(version: str) -> None:
    if not APEX_26_RE.fullmatch(str(version).strip()):
        raise PackageError(
            f"Target APEX version '{version}' is unsupported; expected APEX 26.1.x or 26.2.x",
            exit_code=3,
        )


def plan_translations(sqlcl: SqlclClient, target_meta: TargetMetadata, discard: bool) -> None:
    """Every operation here ends in `apex import`, which empties the translation repository unless the export
    carries it (pitfalls §3.10). Text Message-Based translations are ordinary components and need nothing here."""
    if not target_meta.translation_rows:
        return
    if discard:
        print(f"WARNING: --discard-translations: the import empties {target_meta.translation_rows} translation rows.")
        return
    sqlcl.keep_translations = True
    print(f"Translations: keeping {target_meta.translation_rows} translation rows, and publishing them after the import.")


def _translation_key(row: dict) -> tuple:
    missing = [key for key in ("fromId", "column", "lang") if key not in row]
    if missing:
        raise PackageError(
            f"A translation row is missing {', '.join(missing)}; the translation rows have an unexpected shape.",
            exit_code=3,
        )
    return row["fromId"], row["column"], row.get("path"), row["lang"]


def save_translations(sqlcl: SqlclClient, app_id: int, backup_dir: Path) -> list[dict]:
    """Keep our own copy of the translated text beside the backup: APEX's export leaves some of it out, such as
    facet labels and item help (pitfalls §3.10), so neither an import nor a restore could bring that back."""
    if not sqlcl.keep_translations:
        return []
    try:
        rows = sqlcl.read_translations(app_id)
    except PackageError as exc:
        raise PackageError(f"{exc}. Nothing was changed.", exit_code=3) from exc
    saved = [row for row in rows if row.get("to") is not None and row["to"] != row["from"]]
    content = json.dumps(saved, indent=1, ensure_ascii=True) + "\n"
    (backup_dir / TRANSLATIONS_FILE).write_text(content, encoding="ascii", newline="\n")
    target_json = backup_dir / "target.json"
    data = json.loads(target_json.read_text(encoding="utf-8"))
    data["translationsDigest"] = hashlib.sha256(content.encode("ascii")).hexdigest()
    target_json.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")
    return saved


def load_translations(backup_dir: Path, metadata: dict) -> list[dict]:
    """The copy that `save_translations` made, refused if it isn't exactly what was saved."""
    path = backup_dir / TRANSLATIONS_FILE
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != metadata.get("translationsDigest"):
        raise PackageError("Backup translations are missing or don't match target.json; restore refused")
    return json.loads(path.read_text(encoding="ascii"))


def restore_translations(sqlcl: SqlclClient, target_meta: TargetMetadata, workspace: str, saved: list[dict]) -> None:
    """Seed the translated application after an import, put back whatever the import lost, publish it, and prove
    that every saved row is intact."""
    if not sqlcl.keep_translations:
        return
    app_id = target_meta.app_id
    try:
        sqlcl.seed_translations(workspace, app_id)
        current = {_translation_key(row): row for row in sqlcl.read_translations(app_id)}
        kept = [row for row in saved if _translation_key(row) in current]
        lost = [row for row in kept if current[_translation_key(row)].get("to") != row["to"]]
        if lost:
            sqlcl.write_translations(
                workspace, [(current[_translation_key(row)]["id"], row["lang"], row["to"]) for row in lost]
            )
        sqlcl.publish_translations(workspace, app_id)
        after = {_translation_key(row): row for row in sqlcl.read_translations(app_id)}
    except PackageError as exc:
        raise PackageError(
            f"Imported, but the translations were not restored and published: {exc}. Restore the backup.",
            exit_code=6,
        ) from exc
    missing = [row for row in kept if after.get(_translation_key(row), {}).get("to") != row["to"]]
    if missing:
        raise PackageError(
            f"Imported, but {len(missing)} of {len(kept)} translated rows did not come back. Restore the backup.",
            exit_code=6,
        )
    print(f"Translations: translated rows kept: {len(kept)}, put back after the import: {len(lost)}. "
          "Every language published.")
    if len(kept) < len(saved):
        print(f"Translations: translated rows whose component no longer exists: {len(saved) - len(kept)}.")


def matches_install(target: TargetExport, manifest: ThemeManifest, switcher_mode: str) -> bool:
    if target.theme_number != 42 or target.base_theme not in SUPPORTED_BASE_THEMES or target.style != "iris":
        return False
    expected_css = f"#APP_FILES#theme-factory/packages/{manifest.name}/{manifest.version}/theme.css"
    if expected_css not in target.css_urls:
        return False
    if switcher_mode == "enable":
        expected_js = "#APP_FILES#theme-factory/runtime/theme-factory-runtime.js"
        if expected_js not in target.javascript_urls:
            return False
    return True


def make_staging_dir(prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


def remove_staging_dir(staging_temp: Optional[Path]) -> None:
    """Delete a staging directory created by make_staging_dir, and nothing else.

    The path must still be a direct child of the system temp directory and carry the
    Theme Factory prefix; anything else is left alone. Set
    THEME_FACTORY_KEEP_STAGING=1 to keep staged exports for inspection.
    """
    if staging_temp is None or os.environ.get("THEME_FACTORY_KEEP_STAGING") == "1":
        return
    staging_temp = Path(staging_temp)
    temp_root = Path(tempfile.gettempdir()).resolve()
    if (
        staging_temp.is_dir()
        and not staging_temp.is_symlink()
        and staging_temp.resolve().parent == temp_root
        and staging_temp.name.startswith("apex-theme-factory-")
    ):
        shutil.rmtree(staging_temp, ignore_errors=True)


def assert_no_drift(sqlcl: SqlclClient, app_id: int, expected_digest: str, moment: str) -> None:
    """Re-export the target and refuse (exit 4) unless it still matches `expected_digest`."""
    drift_temp = make_staging_dir("apex-theme-factory-drift-")
    try:
        drift_dir = sqlcl.export_apexlang(app_id, drift_temp)
        if canonical_digest(drift_dir) != expected_digest:
            raise PackageError(f"Database drift detected on application {app_id} {moment}", exit_code=4)
    finally:
        shutil.rmtree(drift_temp, ignore_errors=True)


# Recorded when the import ran but the application could not be exported again: a later restore
# can then never prove "no later changes" and asks for --discard-later-changes.
UNKNOWN_POST_DIGEST = "unknown"


TRANSLATIONS_FILE = "translations.json"


def create_backup(backup_root: Optional[Path], workspace: str, app_id: int, label: str,
                  staged_dir: Path, metadata: dict) -> Path:
    """Copy the untouched export to <root>/<WS>-<ID>/<timestamp>-before-<label>/ with target.json."""
    now = metadata["timestamp"]
    root = (backup_root or Path("./theme-factory-backups")).resolve() / f"{workspace}-{app_id}"
    backup_dir = root / f"{now}-before-{label}"
    count = 1
    while backup_dir.exists():
        backup_dir = root / f"{now}-before-{label}-{count}"
        count += 1
    backup_dir.mkdir(parents=True)
    # A backup is the application's full source, including its session-state protection salt.
    root.chmod(0o700)
    shutil.copytree(staged_dir, backup_dir / "apexlang")
    # Unknown until the operation ends one way or another: any path that exits without recording the real
    # post-operation digest (drift refused, import failed, an exception) leaves a backup restore will not
    # apply without --discard-later-changes.
    metadata = {**metadata, "postOperationDigest": UNKNOWN_POST_DIGEST}
    (backup_dir / "target.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8", newline="\n")
    return backup_dir


def discard_backup(backup_dir: Optional[Path]) -> None:
    """Remove a backup of a run that refused before importing, and its `<WS>-<ID>` / backup root if empty."""
    if backup_dir is None:
        return
    shutil.rmtree(backup_dir)
    for folder in (backup_dir.parent, backup_dir.parent.parent):
        try:
            folder.rmdir()
        except OSError:
            break


def export_after_import(sqlcl: SqlclClient, app_id: int, dest: Path, backup_dir: Path) -> Path:
    try:
        return sqlcl.export_apexlang(app_id, dest)
    except PackageError as exc:
        _record_post_digest(backup_dir, UNKNOWN_POST_DIGEST)
        raise PackageError(f"Imported, but the post-import export failed: {exc}", exit_code=6) from exc


def utc_stamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _record_post_digest(backup_dir: Path, digest: str) -> None:
    """Remember what the application looked like right after this operation so a later
    restore can tell whether unrelated changes happened in between."""
    target_json = backup_dir / "target.json"
    data = json.loads(target_json.read_text(encoding="utf-8"))
    data["postOperationDigest"] = digest
    target_json.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")


def keep_or_remove_staging(staging: list, state: dict) -> None:
    """After an import the staged export is evidence of what was sent: keep it on any failure."""
    if state.get("imported"):
        for path in staging:
            print(f"Staged export kept for inspection: {path}", file=sys.stderr)
        return
    for path in staging:
        remove_staging_dir(path)


def run_install(options: InstallOptions) -> OperationReport:
    staging: list[Path] = []
    state: dict = {}
    try:
        report = _run_install(options, staging, state)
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


def _describe(manifests: list[ThemeManifest], default_theme: Optional[str] = None) -> str:
    default = manifests[-1].name if default_theme is None else default_theme
    if len(manifests) == 1:
        suffix = "" if default == manifests[0].name else f" (default '{default}')"
        return f"theme '{manifests[0].name}' v{manifests[0].version}{suffix}"
    listed = ", ".join(f"'{manifest.name}' v{manifest.version}" for manifest in manifests)
    return f"themes {listed} (default '{default}')"


def _run_install(options: InstallOptions, staging: list, state: dict) -> OperationReport:
    # 1. Verify every package before touching the target; the last one listed becomes the default.
    package_roots = tuple(Path(root).resolve() for root in options.package_roots)
    if not package_roots:
        raise PackageError("At least one package is required")
    manifests = [verify_package(root) for root in package_roots]
    names = [item.name for item in manifests]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise PackageError(f"Theme listed more than once: {', '.join(repeated)}")
    manifest = manifests[-1]
    label = manifest.name if len(manifests) == 1 else f"{len(manifests)}-themes"
    expected_default = manifest.name if options.default_theme is None else options.default_theme

    # 2. Setup SQLcl client & validate connection/workspace/app_id
    sqlcl = SqlclClient(options.connection)

    # 3. SQLcl preflight check
    target_meta = sqlcl.preflight(options.workspace, options.app_id)
    require_supported_apex_version(target_meta.apex_version)
    plan_translations(sqlcl, target_meta, options.discard_translations)
    if target_meta.non_iris_user_styles:
        print(
            f"WARNING: {target_meta.non_iris_user_styles} user(s) have a non-Iris saved theme style preference "
            f"(APEX_THEME_STYLE_A{options.app_id}T42). --apply clears these preferences."
        )
    if target_meta.public_non_iris_styles:
        print(
            f"WARNING: {target_meta.public_non_iris_styles} non-Iris Universal Theme style(s) are marked public. "
            "--apply disables end-user theme style switching so visitors stay on Iris."
        )

    # 4. Fresh export into staging
    staging_temp = make_staging_dir("apex-theme-factory-stage-")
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
            f"Target application {options.app_id} is not Universal Theme 42 / ut-26.1 or ut-26.2 / Iris "
            f"(found: {target.theme_number}/{target.base_theme}/{target.style})",
            exit_code=3,
        )

    pre_digest = canonical_digest(staged_dir)

    # 5. Immutable backup of the untouched export (apply only: a dry run writes nothing lasting)
    backup_dir = None
    if options.apply:
        backup_dir = create_backup(options.backup_dir, options.workspace, options.app_id, label, staged_dir, {
            "appId": target_meta.app_id,
            "alias": target_meta.alias,
            "name": target_meta.name,
            "workspace": target_meta.workspace,
            "apexVersion": target_meta.apex_version,
            "theme": manifest.name,
            "themeVersion": manifest.version,
            "themes": [{"name": item.name, "version": item.version} for item in manifests],
            "timestamp": utc_stamp(),
            "preExportDigest": pre_digest,
        })
        saved_translations = save_translations(sqlcl, options.app_id, backup_dir)

    # 6. Plan and apply one staged patch per package, in the order given
    diffs = []
    try:
        for index, package_root in enumerate(package_roots):
            # The chosen default is applied with the last package, when every listed theme is in the registry.
            last = index == len(package_roots) - 1
            patch = plan_install(staged_dir, package_root, options.switcher_mode, options.background_patterns,
                                 options.server_preference, options.default_theme if last else None)
            apply_patch(patch)
            diffs.append(patch.diff)
        staged_digest = canonical_digest(staged_dir)
        # SQLcl reformats APEXLang on export (indentation, ordering, dropped comments), so the
        # post-import comparison uses the semantic Theme Factory projection, not raw bytes.
        staged_projection = theme_factory_projection(staged_dir)

        # 7. Validate staged changes via SQLcl
        try:
            sqlcl.validate(staged_dir, options.workspace)
        except PackageError as exc:
            raise PackageError(f"Staged export validation failed: {exc}", exit_code=5) from exc
    except PackageError:
        # Nothing has been imported yet, so the application is unchanged and this run's backup has nothing to keep.
        discard_backup(backup_dir)
        raise

    # 8. Drift guard: fresh second export to check for DB state modification during staging
    assert_no_drift(sqlcl, options.app_id, pre_digest, "during staging")

    # 9. Dry-run mode (target untouched: post-operation state == pre-export state)
    if not options.apply:
        print("\nTarget Summary:")
        print(f"  App ID:    {target_meta.app_id} ({target_meta.name})")
        print(f"  Workspace: {target_meta.workspace}")
        print(f"  Alias:     {target_meta.alias}")
        print(f"  Install:   {_describe(manifests, options.default_theme)}")
        pattern_mode = {None: "preserve", True: "on", False: "off"}[options.background_patterns]
        print(f"  Background patterns: {pattern_mode}")
        print(f"  Switcher:  {options.switcher_mode}")
        print(f"  Default:   {expected_default}")
        print("  Backup:    none (dry run; --apply writes one before importing)")
        print("\nUnified Diff:\n" + "\n".join(diffs))
        print("\nStatus: STAGED_ONLY (dry-run, no database changes applied)")
        return OperationReport(
            status="STAGED_ONLY",
            exit_code=0,
            backup_dir=None,
            staged_dir=None,
            message="Dry-run completed successfully",
        )

    # 10. Apply mode: Confirmation
    print("\nTarget Application:")
    print(f"  App ID:        {target_meta.app_id} ({target_meta.name})")
    print(f"  Workspace:     {target_meta.workspace}")
    print(f"  Alias:         {target_meta.alias}")
    print(f"  Install:       {_describe(manifests, options.default_theme)}")
    print(f"  Staged Digest: {staged_digest}")
    print(f"  Backup:        {backup_dir}")
    print("  Note:          the import replaces the whole application and ends its active sessions.")

    if options.assume_yes:
        # Requested explicitly by the operator. Recorded in the output so an unattended full
        # replace is never silent: this is the one path where no human confirmed the target.
        print(f"  Confirmation:  skipped via --yes (no wrong-application guard on {options.app_id})")
        typed = str(options.app_id)
    else:
        try:
            typed = input(f"Type application ID {options.app_id} to import: ").strip()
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

    # The confirmation prompt can wait indefinitely: check again right before the full replace
    # so edits made while it was open are refused rather than overwritten.
    assert_no_drift(sqlcl, options.app_id, pre_digest, "while waiting for confirmation")

    # Import
    try:
        sqlcl.import_apexlang(staged_dir, options.workspace, options.app_id)
    except PackageError as exc:
        state["imported"] = True  # a failed import may still have replaced part of the application
        _record_post_digest(backup_dir, UNKNOWN_POST_DIGEST)
        raise PackageError(f"APEX import failed: {exc}", exit_code=5) from exc
    state["imported"] = True
    restore_translations(sqlcl, target_meta, options.workspace, saved_translations)
    if target_meta.non_iris_user_styles or target_meta.public_non_iris_styles:
        sqlcl.lock_theme_style_to_iris(options.workspace, options.app_id)
        print("Theme style: disabled end-user style switching and cleared saved user style preferences.")

    # Post-check. The post-operation digest is recorded before any comparison, so restore's
    # "later changes" guard works even when the check below fails.
    post_temp = make_staging_dir("apex-theme-factory-post-")
    try:
        post_dir = export_after_import(sqlcl, options.app_id, post_temp, backup_dir)
        post_digest = canonical_digest(post_dir)
        _record_post_digest(backup_dir, post_digest)
        post_projection = theme_factory_projection(post_dir)
        if post_projection != staged_projection:
            differing = sorted(key for key in staged_projection if staged_projection[key] != post_projection.get(key))
            print(f"Post-import export differs from the staged transaction in: {', '.join(differing)}")
            print("Status: IMPORTED_POSTCHECK_FAILED")
            return OperationReport(
                status="IMPORTED_POSTCHECK_FAILED", exit_code=6, backup_dir=backup_dir,
                staged_dir=staged_dir, message="Imported export differs from staged transaction",
            )
        post_target = inspect_export(post_dir)
        if not all(matches_install(post_target, item, options.switcher_mode) for item in manifests):
            print("WARNING: Post-check inspection did not match expected installed state!")
            print("Status: IMPORTED_POSTCHECK_FAILED")
            return OperationReport(
                status="IMPORTED_POSTCHECK_FAILED",
                exit_code=6,
                backup_dir=backup_dir,
                staged_dir=staged_dir,
                message="Imported but postcheck verification failed",
            )
        installed_packages, default_theme, switcher_enabled = read_install_state(post_dir)
        installed = {package.name: package for package in installed_packages}
        expected_switcher = options.switcher_mode == "enable" or (
            options.switcher_mode == "preserve" and switcher_enabled
        )
        if any(item.name not in installed for item in manifests) or default_theme != expected_default or (
            options.switcher_mode != "preserve" and switcher_enabled != expected_switcher
        ):
            print("Status: IMPORTED_POSTCHECK_FAILED")
            return OperationReport(
                status="IMPORTED_POSTCHECK_FAILED", exit_code=6, backup_dir=backup_dir,
                staged_dir=staged_dir, message="Imported but registry postcheck failed",
            )
        for item in manifests:
            verify_package_ownership(post_dir, installed[item.name])
        verify_runtime_ownership(post_dir, read_registry_document(post_dir))
    finally:
        shutil.rmtree(post_temp, ignore_errors=True)

    print(f"\nResult: IMPORTED {_describe(manifests, options.default_theme)} into application {options.app_id}.")
    print("Status: IMPORTED")
    return OperationReport(
        status="IMPORTED",
        exit_code=0,
        backup_dir=backup_dir,
        staged_dir=None,
        message=f"{_describe(manifests, options.default_theme)} successfully imported",
    )


def run_install_cli(args) -> None:
    if getattr(args, "with_switcher", False):
        switcher_mode = "enable"
    elif getattr(args, "without_switcher", False):
        switcher_mode = "disable"
    else:
        switcher_mode = "preserve"

    options = InstallOptions(
        assume_yes=getattr(args, "yes", False),
        package_roots=tuple(args.package_root),
        connection=args.connection,
        workspace=args.workspace,
        app_id=args.app_id,
        switcher_mode=switcher_mode,
        background_patterns=None if args.background_patterns is None else args.background_patterns == "on",
        server_preference=getattr(args, "server_preference", None),
        default_theme=getattr(args, "default_theme", None),
        backup_dir=getattr(args, "backup_dir", None),
        apply=getattr(args, "apply", False),
        discard_translations=getattr(args, "discard_translations", False),
    )

    report = run_install(options)
    if report.exit_code != 0:
        sys.exit(report.exit_code)
