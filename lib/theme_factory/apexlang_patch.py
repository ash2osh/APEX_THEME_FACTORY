"""Install planning and filesystem mutation for APEXLang exports."""

import difflib
import json
from pathlib import Path
import re
import shutil
from typing import Dict, List, Optional, Tuple

from lib.theme_factory.errors import PackageError
from lib.theme_factory.manifest import load_manifest
from lib.theme_factory.apexlang_model import InstallPatch, InstalledPackage
from lib.theme_factory.apexlang_parser import (
    _find_matching_brace, insert_switcher_entries, last_close_paren, remove_file_blocks,
    strip_bootstrap_regions, strip_preference_item, strip_switcher_entries,
)
from lib.theme_factory.apexlang_runtime import build_bootstrap_regions, build_switcher_entries
from lib.theme_factory.apexlang_state import (
    _sha256_file, inspect_export, read_install_state, read_registry_document,
    verify_package_ownership, verify_runtime_ownership,
)
from lib.theme_factory.static_files import file_block



def plan_install(
    export_dir: Path,
    package_root: Path,
    mode: str = "preserve",
    background_patterns: Optional[bool] = None,
    server_preference: Optional[bool] = None,
    default_theme: Optional[str] = None,
) -> InstallPatch:
    """Plan staged changes for installing a theme package into an APEXLang export.

    default_theme: None makes this package the default (the long-standing behaviour); "iris" keeps the app's own
    style (stock Iris or a custom style built on it) as the default; another name must be installed already or be
    this package."""
    if mode not in ("preserve", "enable", "disable"):
        raise PackageError(f"Invalid switcher mode: '{mode}'")

    export_dir = export_dir.resolve()
    package_root = package_root.resolve()
    manifest = load_manifest(package_root / "theme.json", package_root)
    target = inspect_export(export_dir)

    installed_pkgs, current_default, prior_switcher = read_install_state(export_dir)
    registry_document = read_registry_document(export_dir)
    if background_patterns is None:
        background_patterns = (registry_document or {}).get("backgroundPatterns", True)
    if server_preference is None:
        server_preference = bool((registry_document or {}).get("serverPreference", False))
    verify_runtime_ownership(export_dir, registry_document)

    # The first install records the app's own navigation menu style so the last uninstall can put it back.
    # A registry from before this field has no record, and its uninstall leaves the style as it is.
    has_original_style = registry_document is None or "originalNavigationMenuStyle" in registry_document
    original_nav_style = (
        read_navigation_menu_style(target.application_file.read_text(encoding="utf-8"))
        if registry_document is None
        else (registry_document or {}).get("originalNavigationMenuStyle")
    )

    prior_package = next((package for package in installed_pkgs if package.name == manifest.name), None)
    if prior_package:
        verify_package_ownership(export_dir, prior_package)

    # Determine switcher enabled state
    if mode == "enable":
        switcher_enabled = True
    elif mode == "disable":
        switcher_enabled = False
    else:  # preserve
        switcher_enabled = prior_switcher

    if switcher_enabled and (target.navigation_file is None or not target.navigation_list_static):
        reason = (
            "no static navigation bar list is referenced by the application"
            if target.navigation_file is None
            else f"navigation bar list '{target.navigation_list_alias}' is not a static list"
        )
        raise PackageError(
            f"Cannot install the theme switcher: {reason}. Install without --with-switcher or "
            "follow MANUAL-INSTALL.md to add the switcher by hand.",
            exit_code=3,
        )
    if target.global_page not in (None, 0):
        raise PackageError(
            f"Unsupported target: the application's global page is page {target.global_page}; "
            "only page 0 is supported. See MANUAL-INSTALL.md.",
            exit_code=3,
        )
    if not target.has_user_interface_block:
        raise PackageError(
            "Unsupported target: application.apx has no userInterface block to reference the global page",
            exit_code=3,
        )

    pkg_stylesheet_url = f"#APP_FILES#theme-factory/packages/{manifest.name}/{manifest.version}/theme.css"
    other_pkgs = [p for p in installed_pkgs if p.name != manifest.name]
    if default_theme is None:
        default_theme = manifest.name
    elif default_theme != "iris" and default_theme not in {p.name for p in other_pkgs} | {manifest.name}:
        raise PackageError(f"Default theme '{default_theme}' is neither 'iris' nor an installed or listed theme")

    before_files: Dict[Path, str] = {}
    after_files: Dict[Path, str] = {}
    staged_copies: List[Tuple[Path, Path]] = []
    staged_deletions: List[Path] = []

    # 1. Plan files to copy into shared-components/static-files/theme-factory/packages/<name>/<version>/
    pkg_static_dir = export_dir / f"shared-components/static-files/theme-factory/packages/{manifest.name}/{manifest.version}"

    if prior_package is None and pkg_static_dir.parent.exists() and any(pkg_static_dir.parent.iterdir()):
        raise PackageError(
            f"Theme '{manifest.name}' already has files in the application but no installer ownership record. "
            "Resolve the existing installation before installing this package."
        )

    # Add manifest, theme.css, cover.jpg
    if not (package_root / "theme.css").is_file():
        raise PackageError(
            f"{package_root} has no built theme.css; install a built package, not a source theme directory"
        )

    staged_copies.append((package_root / "theme.json", pkg_static_dir / "theme.json"))
    staged_copies.append((package_root / "theme.css", pkg_static_dir / "theme.css"))
    if (package_root / "preview/cover.jpg").exists():
        staged_copies.append((package_root / "preview/cover.jpg", pkg_static_dir / "cover.jpg"))

    if manifest.hero_artwork is not None:
        artwork = manifest.hero_artwork
        staged_copies.append((package_root / artwork, pkg_static_dir / artwork))

    # Fonts and licenses
    for asset_rel in manifest.font_asset_files():
        src_asset = package_root / asset_rel
        if src_asset.exists():
            dst_asset = pkg_static_dir / asset_rel
            staged_copies.append((src_asset, dst_asset))

    package_files = {
        destination.relative_to(export_dir / "shared-components/static-files").as_posix(): _sha256_file(source)
        for source, destination in staged_copies
        if destination.is_relative_to(pkg_static_dir)
    }
    if prior_package and prior_package.version == manifest.version and prior_package.files != package_files:
        raise PackageError(
            f"Installed theme '{manifest.name}' already uses version {manifest.version} with different files. "
            "Bump the theme version before installing changed package contents."
        )
    new_pkg = InstalledPackage(
        name=manifest.name,
        title=manifest.title,
        version=manifest.version,
        class_name=manifest.class_name,
        stylesheet_url=pkg_stylesheet_url,
        files=package_files,
    )
    all_pkgs = sorted(other_pkgs + [new_pkg], key=lambda package: package.name)
    if prior_package and prior_package.version != manifest.version:
        prior_dir = export_dir / f"shared-components/static-files/theme-factory/packages/{manifest.name}/{prior_package.version}"
        staged_deletions.append(prior_dir)

    # Runtime assets
    runtime_dir = export_dir / "shared-components/static-files/theme-factory/runtime"
    runtime_js_src = package_root / "theme-factory-runtime.js"
    if not runtime_js_src.exists():
        # look in installer (sibling repo layout or installed package)
        for candidate in (
            package_root.parent.parent / "installer/theme-factory-runtime.js",
            Path(__file__).resolve().parent.parent.parent / "installer/theme-factory-runtime.js",
        ):
            if candidate.exists():
                runtime_js_src = candidate
                break
    if runtime_js_src.exists():
        staged_copies.append((runtime_js_src, runtime_dir / "theme-factory-runtime.js"))
    elif switcher_enabled:
        raise PackageError("theme-factory-runtime.js is missing from the package and installer directory")

    runtime_files = {
        destination.relative_to(runtime_dir).as_posix(): _sha256_file(source)
        for source, destination in staged_copies
        if destination.is_relative_to(runtime_dir)
    }

    # Write registry.json
    registry_payload = {
        "defaultTheme": default_theme,
        "switcherEnabled": switcher_enabled,
        "backgroundPatterns": background_patterns,
        "runtimeFiles": runtime_files,
        "themes": [
            {
                "name": p.name,
                "title": p.title,
                "version": p.version,
                "className": p.class_name,
                "stylesheetUrl": p.stylesheet_url,
                "files": p.files,
            }
            for p in all_pkgs
        ],
    }
    if has_original_style:
        registry_payload["originalNavigationMenuStyle"] = original_nav_style
    if server_preference:
        registry_payload["serverPreference"] = True  # written only when on, so default installs keep their registry
    reg_rel = Path("shared-components/static-files/theme-factory/runtime/registry.json")
    after_files[reg_rel] = json.dumps(registry_payload, indent=2) + "\n"

    # 2. Update shared-components/static-files.apx
    sf_rel = target.static_files_file.relative_to(export_dir)
    before_sf = target.static_files_file.read_text(encoding="utf-8") if target.static_files_file.exists() else ""
    before_files[sf_rel] = before_sf

    owned_prefix = f"theme-factory/packages/{manifest.name}/"
    clean_sf = remove_file_blocks(
        before_sf, lambda path: path.startswith((owned_prefix, "theme-factory/runtime/"))
    ).strip()

    new_sf_blocks = []
    # Add files from staged_copies that go under shared-components/static-files/
    for _src_path, dst_path in staged_copies:
        rel_static = dst_path.relative_to(export_dir / "shared-components/static-files").as_posix()
        new_sf_blocks.append(file_block(rel_static) + "\n")

    # Also register registry.json
    new_sf_blocks.append(file_block("theme-factory/runtime/registry.json") + "\n")

    after_sf = (clean_sf + "\n\n" + "\n".join(new_sf_blocks)).strip() + "\n"
    after_files[sf_rel] = after_sf

    # 3. Update application.apx
    app_rel = target.application_file.relative_to(export_dir)
    before_app = target.application_file.read_text(encoding="utf-8")
    before_files[app_rel] = before_app

    # Update CSS URLs: remove any prior version for manifest.name, append new
    css_urls = [u for u in target.css_urls if not u.startswith("#APP_FILES#" + owned_prefix)]
    if pkg_stylesheet_url not in css_urls:
        css_urls.append(pkg_stylesheet_url)

    # Update JS URLs:
    runtime_js_url = "#APP_FILES#theme-factory/runtime/theme-factory-runtime.js"
    js_urls = [u for u in target.javascript_urls if u != runtime_js_url]
    if switcher_enabled:
        js_urls.append(runtime_js_url)

    # Patch css {} / javaScript {} blocks (created, rewritten or removed as their URL lists require)
    after_app = before_app
    after_app = set_file_urls(after_app, "css", css_urls)
    after_app = set_file_urls(after_app, "javaScript", js_urls)

    # Ensure userInterface.globalPage: 0 (target.global_page is None or 0 at this point)
    if target.global_page is None:
        after_app = re.sub(r"(\buserInterface\s*\{)", r"\1\n        globalPage: 0", after_app, count=1)

    # Apply the manifest's navigation menu style to the side navigation template options
    if manifest.navigation_menu_style and target.navigation_menu_template == "@/side-navigation-menu":
        after_app = apply_navigation_menu_style(after_app, manifest.navigation_menu_style)

    after_files[app_rel] = after_app

    # 4. Update or create Page 0
    p0_rel = target.page_zero_file.relative_to(export_dir) if target.page_zero_file else Path("pages/p00000-global-page.apx")
    p0_full = export_dir / p0_rel
    before_p0 = p0_full.read_text(encoding="utf-8") if p0_full.exists() else ""
    if before_p0:
        before_files[p0_rel] = before_p0

    # Build bootstrap regions
    bootstrap_regions = build_bootstrap_regions(default_theme, switcher_enabled, all_pkgs,
                                                background_patterns=background_patterns,
                                                server_preference=server_preference)

    if not before_p0:
        after_p0 = f"page 0 (\n    name: Global Page\n{bootstrap_regions}\n)\n"
    else:
        # Strip existing marked or managed regions
        clean_p0 = strip_bootstrap_regions(strip_preference_item(before_p0))
        last_paren = last_close_paren(clean_p0, "Page 0")
        after_p0 = clean_p0[:last_paren].rstrip() + "\n" + bootstrap_regions + "\n)\n"

    after_files[p0_rel] = after_p0

    # 5. Switcher navigation-bar entries live inside the referenced list in lists.apx
    if target.navigation_file and target.navigation_file.exists():
        nav_rel = target.navigation_file.relative_to(export_dir)
        before_nav = target.navigation_file.read_text(encoding="utf-8")
        before_files[nav_rel] = before_nav
        clean_nav = strip_switcher_entries(before_nav)
        if switcher_enabled:
            clean_nav = insert_switcher_entries(clean_nav, target.navigation_list_alias, build_switcher_entries(all_pkgs))
        after_files[nav_rel] = clean_nav

    # Compute unified diff
    diff_lines = []
    for rel_path, after_text in sorted(after_files.items()):
        before_text = before_files.get(rel_path, "")
        if before_text != after_text:
            diff = difflib.unified_diff(
                before_text.splitlines(keepends=True),
                after_text.splitlines(keepends=True),
                fromfile=f"a/{rel_path.as_posix()}",
                tofile=f"b/{rel_path.as_posix()}",
            )
            diff_lines.extend(diff)

    full_diff = "".join(diff_lines)

    return InstallPatch(
        export_dir=export_dir,
        before_files=before_files,
        after_files=after_files,
        diff=full_diff,
        staged_copies=staged_copies,
        staged_deletions=staged_deletions,
    )


def set_file_urls(app_text: str, block_name: str, urls: List[str]) -> str:
    """Set `<block_name> { fileUrls: ... }` in application.apx.

    SQLcl emits a scalar for one URL and a list for several, and the compiler rejects an
    empty `fileUrls`, so an empty list removes the whole block. A missing block is created
    before `css {}` (javaScript precedes css in exports) or before the closing paren.
    """
    block = re.search(rf"^[ \t]*{block_name}\s*\{{", app_text, re.MULTILINE)
    if block:
        close = _find_matching_brace(app_text, block.end() - 1)
        if close == -1:
            raise PackageError(f"Unbalanced {block_name} block in application.apx")
        end = close + 1
        while end < len(app_text) and app_text[end] in "\r\n":
            end += 1
        body = app_text[block.end():close]
        if not urls:
            stripped_body = re.sub(
                r"^[ \t]*fileUrls:\s*(?:\[[^\]]*\]|[^\s(){}\[\]]+)[ \t]*(?:\r?\n)?",
                "",
                body,
                count=1,
                flags=re.MULTILINE,
            )
            if not stripped_body.strip():
                return app_text[: block.start()] + app_text[end:]
            return app_text[: block.end()] + stripped_body + app_text[close:]
        if not re.search(r"\bfileUrls:", body):
            raise PackageError(f"Ambiguous {block_name} block without fileUrls in application.apx")
        new_body = re.sub(
            r"(\bfileUrls:\s*)(?:\[[^\]]*\]|[^\s(){}\[\]]+)",
            lambda m: m.group(1) + _format_file_urls(urls),
            body,
            count=1,
        )
        return app_text[: block.end()] + new_body + app_text[close:]
    if not urls:
        return app_text
    new_block = f"    {block_name} {{\n        fileUrls: {_format_file_urls(urls)}\n    }}\n"
    anchor = None
    if block_name == "javaScript":
        anchor = re.search(r"^[ \t]*css\s*\{", app_text, re.MULTILINE)
    insert_at = anchor.start() if anchor else last_close_paren(app_text, "application.apx")
    return app_text[:insert_at] + new_block + app_text[insert_at:]


def _format_file_urls(urls: List[str]) -> str:
    if len(urls) == 1:
        return urls[0]
    return "[\n" + "\n".join(f"            {url}" for url in urls) + "\n        ]"


NAV_STYLE_RE = re.compile(r"\bt-TreeNav--[A-Za-z0-9_-]+")


def read_navigation_menu_style(app_text: str) -> Optional[str]:
    """The `t-TreeNav--*` option in navigationMenu.templateOptions, or None."""
    menu = re.search(r"\bnavigationMenu\s*\{", app_text)
    close = _find_matching_brace(app_text, menu.end() - 1) if menu else -1
    if close == -1:
        return None
    found = NAV_STYLE_RE.search(app_text[menu.end():close])
    return found.group(0) if found else None


def remove_navigation_menu_style(app_text: str) -> str:
    """Remove the `t-TreeNav--*` option from navigationMenu.templateOptions."""
    menu = re.search(r"\bnavigationMenu\s*\{", app_text)
    close = _find_matching_brace(app_text, menu.end() - 1) if menu else -1
    if close == -1:
        return app_text
    body = app_text[menu.end():close]
    options = re.search(r"^[ \t]*templateOptions:\s*(\[[^\]]*\]|[^\s(){}]+)[ \t]*(?:\r?\n)?", body, re.MULTILINE)
    if not options:
        return app_text
    value = options.group(1)
    if value.startswith("["):
        remaining = [tok for tok in value[1:-1].split() if not NAV_STYLE_RE.fullmatch(tok)]
        if not remaining:
            new_body = body[: options.start()] + body[options.end():]
        elif len(remaining) == 1:
            new_body = body[: options.start(1)] + remaining[0] + body[options.end(1):]
        else:
            formatted = "[\n" + "\n".join(f"            {tok}" for tok in remaining) + "\n        ]"
            new_body = body[: options.start(1)] + formatted + body[options.end(1):]
    elif NAV_STYLE_RE.fullmatch(value):
        new_body = body[: options.start()] + body[options.end():]
    else:
        return app_text
    return app_text[: menu.end()] + new_body + app_text[close:]


def apply_navigation_menu_style(app_text: str, style: str) -> str:
    """Replace or add the `t-TreeNav--*` option inside navigationMenu.templateOptions."""
    menu = re.search(r"\bnavigationMenu\s*\{", app_text)
    if not menu:
        return app_text
    close = _find_matching_brace(app_text, menu.end() - 1)
    if close == -1:
        return app_text
    body = app_text[menu.end():close]
    options = re.search(r"templateOptions:\s*(\[[^\]]*\]|[^\s(){}]+)", body)
    if not options:
        return app_text
    value = options.group(1)
    if value.startswith("["):
        if re.search(r"\bt-TreeNav--[A-Za-z0-9_-]+", value):
            new_value = re.sub(r"\bt-TreeNav--[A-Za-z0-9_-]+", style, value)
        else:
            new_value = value[: value.rfind("]")].rstrip() + f"\n            {style}\n        ]"
    elif NAV_STYLE_RE.fullmatch(value):
        new_value = style
    else:
        new_value = f"[\n            {value}\n            {style}\n        ]"
    new_body = body[: options.start(1)] + new_value + body[options.end(1):]
    return app_text[: menu.end()] + new_body + app_text[close:]




def apply_patch(patch: InstallPatch) -> None:
    """Apply planned changes to the export directory."""
    # 1. Write text file changes
    for rel_path, content in patch.after_files.items():
        dst = patch.export_dir / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8", newline="\n")

    # 2. Perform staged copies
    for src, dst in patch.staged_copies:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    # 3. Perform staged deletions
    for target in patch.staged_deletions:
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
