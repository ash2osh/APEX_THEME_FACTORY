"""Assemble app 102's static files into its APEXLang export (scripts/sync-static.sh).

  static-files/css/**, static-files/js/**   -> applications/ut/shared-components/static-files/css|js/**
  sample-themes/<name>/css/theme.css (+ its @imports) -> …/css/themes/<name>/theme.css  (one flattened file,
                                                          + generated @font-face; 1 request instead of 9)
  sample-themes/<name>/fonts/**/*.woff2     -> …/css/themes/<name>/fonts/  (only when the theme declares fonts)
  static-files/css/app.css + every theme   -> …/css/app.bundle.css  (one flattened stylesheet, no @import; the app's
                                                          CSS file URL. css/app.css stays for backward compatibility)
  sample-themes/<name>/theme.json           -> …/css/themes/<name>/theme.json  (read by the switcher and page 405)
  sample-themes/<name>/artwork/hero.jpg     -> …/css/themes/<name>/artwork/hero.jpg (optional)
  sample-themes/<name>/preview/cover.jpg    -> …/css/themes/<name>/cover.jpg

Also regenerates the @themes block in static-files/css/app.css and the THEMES allow-list in the two page-0
bootstrap regions (applications/ut/pages/p00000-global-page.apx), registers every synced file in
static-files.apx, and prunes export files under css/ and js/ that no longer have a source.
Sources are the only editable copies. check=True reports drift and writes nothing.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from lib.theme_factory.apexlang_parser import find_file_block, last_close_paren, remove_file_blocks, strip_preference_item
from lib.theme_factory.apexlang_runtime import build_bootstrap_html, build_preference_item, script_json
from lib.theme_factory.css_bundle import build_app_bundle, flatten_css, render_font_css, render_hero_artwork_css
from lib.theme_factory.manifest import load_manifest
from lib.theme_factory.static_files import file_block

THEMES_BLOCK_RE = re.compile(r"/\* @themes:start \*/.*?/\* @themes:end \*/", re.S)
PAGE_ZERO = Path("applications/ut/pages/p00000-global-page.apx")
THEME_FACTORY_JSON = Path("applications/ut/theme-factory.json")
FENCE_OPEN_RE = re.compile(r"^(?P<indent>[ \t]*)```html[ \t]*$", re.M)
FENCE_CLOSE_RE = re.compile(r"^[ \t]*```[ \t]*$", re.M)
DIALOG_NOTE = (
    "<!-- Page 0 may only use Standard-template slots; APEX maps them by position number, and\n"
    "     breadcrumbBar = #REGION_POSITION_01# = the first position of the Modal Dialog, Drawer and\n"
    "     Wizard Modal Dialog templates (those have no banner slot). Idempotent with region \"theme\". -->\n"
)


def _with_preference_item(text: str, enabled: bool) -> str:
    """Page 0 with the server-side preference item in the `theme` region when the flag is on, without it when off."""
    text = strip_preference_item(text)
    if not enabled:
        return text
    close = last_close_paren(text, "Page 0")
    return text[:close].rstrip() + "\n\n" + build_preference_item("theme") + "\n" + text[close:]


def _replace_region_html(text: str, region: str, html: str) -> str:
    """Replace the ```html block of `region <name> (` in an APEXLang page, wherever the export puts
    it: found by region name and fences, not by indentation or property order."""
    heads = list(re.finditer(rf"^[ \t]*region {re.escape(region)} \([ \t]*$", text, re.M))
    if len(heads) != 1:
        raise ValueError(f"{PAGE_ZERO}: expected one region '{region}', found {len(heads)}")
    start = heads[0].end()
    next_region = re.compile(r"^[ \t]*region [A-Za-z0-9_]+ \(", re.M).search(text, start)
    limit = next_region.start() if next_region else len(text)
    opening = FENCE_OPEN_RE.search(text, start, limit)
    closing = FENCE_CLOSE_RE.search(text, opening.end(), limit) if opening else None
    if not opening or not closing:
        raise ValueError(f"{PAGE_ZERO}: region '{region}' has no ```html source block")
    body = "\n".join(opening["indent"] + line if line.strip() else line for line in html.splitlines())
    return text[:opening.end()] + "\n" + body + "\n" + text[closing.start():]


def _server_preference(root: Path) -> bool:
    """The optional "serverPreference" flag in applications/ut/theme-factory.json (default false)."""
    path = root / THEME_FACTORY_JSON
    if not path.is_file():
        return False
    value = json.loads(path.read_text(encoding="utf-8")).get("serverPreference", False)
    if not isinstance(value, bool):
        raise ValueError(f"{THEME_FACTORY_JSON}: serverPreference must be true or false")
    return value


def _default_theme(root: Path, themes: list[str]) -> str:
    """The app default from applications/ut/theme-factory.json (written by scripts/apply-theme.sh)."""
    path = root / THEME_FACTORY_JSON
    try:
        default = json.loads(path.read_text(encoding="utf-8"))["defaultTheme"]
    except FileNotFoundError:
        raise ValueError(f"{THEME_FACTORY_JSON} is missing: run scripts/apply-theme.sh <theme>") from None
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"{THEME_FACTORY_JSON} must be JSON with a \"defaultTheme\" string: {exc}") from None
    if default != "iris" and default not in themes:
        raise ValueError(f"{THEME_FACTORY_JSON}: default theme '{default}' is not installed "
                         f"(sample-themes: {', '.join(themes)})")
    return default


@dataclass
class SyncReport:
    themes: list[str]
    copied: int = 0
    registered: int = 0
    pruned: int = 0
    drift: list[str] = field(default_factory=list)


def _byte_order(path: Path) -> bytes:
    return path.as_posix().encode("utf-8")


def _theme_names(themes_root: Path) -> list[str]:
    # Sorting "<name>/" as bytes keeps the historical order (estate-slate-dark before estate-slate).
    names = [path.parent.name for path in themes_root.glob("*/theme.json") if path.is_file()]
    return sorted(names, key=lambda name: (name + "/").encode("utf-8"))


def _skipped(rel: str) -> bool:
    return (
        rel.endswith("README.md")
        or "/.about" in "/" + rel
        or "LICENSE" in rel
        or rel == "js/vendor/alpine.js"
    )


def _files(root: Path) -> list[Path]:
    return sorted((path for path in root.rglob("*") if path.is_file()), key=_byte_order) if root.is_dir() else []


def _theme_files(theme_root: Path, name: str) -> dict[str, bytes]:
    manifest = load_manifest(theme_root / "theme.json", theme_root)
    font_css = render_font_css(manifest).rstrip("\n")
    wanted: dict[str, bytes] = {}
    css_root = theme_root / "css"
    bundled = flatten_css(css_root / "theme.css", (css_root,)).encode("utf-8")
    if font_css:
        bundled += b"\n" + font_css.encode("utf-8") + b"\n"
    if manifest.hero_artwork is not None:
        artwork = manifest.hero_artwork
        wanted[f"css/themes/{name}/{artwork.as_posix()}"] = (theme_root / artwork).read_bytes()
        bundled += b"\n" + render_hero_artwork_css(manifest).encode("utf-8")
    wanted[f"css/themes/{name}/theme.css"] = bundled
    if font_css:
        for font in (path for path in _files(theme_root / "fonts") if path.suffix == ".woff2"):
            wanted[f"css/themes/{name}/fonts/{font.name}"] = font.read_bytes()
    wanted[f"css/themes/{name}/theme.json"] = (theme_root / "theme.json").read_bytes()
    cover = theme_root / "preview/cover.jpg"
    if cover.is_file():
        wanted[f"css/themes/{name}/cover.jpg"] = cover.read_bytes()
    return wanted


def _reconcile_block(text: str, rel: str) -> tuple[str, str]:
    want = file_block(rel)
    span = find_file_block(text, rel)
    if span and text[span[0]:span[1]] == want:
        return text, "same"
    if span:
        text = remove_file_blocks(text, lambda path: path == rel)
        text = re.sub(r"\n{3,}", "\n\n", text)
    return text.rstrip("\n") + "\n\n" + want + "\n", "changed" if span else "new"


def _remove_block(text: str, rel: str) -> str:
    return re.sub(r"\n{2,}\Z", "\n", remove_file_blocks(text, lambda path: path == rel))


def _remove_empty_dirs(base: Path) -> None:
    if not base.is_dir():
        return
    for directory in sorted((p for p in base.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(directory.iterdir()):
            directory.rmdir()
    if not any(base.iterdir()):
        base.rmdir()


def sync(root: Path, *, check: bool = False) -> SyncReport:
    root = Path(root).resolve()
    source = root / "static-files"
    dst = root / "applications/ut/shared-components/static-files"
    apx = root / "applications/ut/shared-components/static-files.apx"
    app_css = source / "css/app.css"
    themes = _theme_names(root / "sample-themes")
    report = SyncReport(themes)

    # (1) themes block in app.css
    block = "\n".join(["/* @themes:start */", *(f'@import "themes/{name}/theme.css";' for name in themes),
                       "/* @themes:end */"])
    current_css = app_css.read_text(encoding="utf-8")
    new_css = THEMES_BLOCK_RE.sub(lambda _match: block, current_css)
    if new_css != current_css:
        if check:
            report.drift.append("static-files/css/app.css: @themes block")
        else:
            app_css.write_text(new_css, encoding="utf-8", newline="\n")

    # (1b) page-0 bootstrap regions
    page_zero = root / PAGE_ZERO
    if page_zero.is_file():
        current_p0 = page_zero.read_text(encoding="utf-8")
        themes_data = []
        for name in themes:
            manifest = load_manifest(root / "sample-themes" / name / "theme.json", root / "sample-themes" / name)
            themes_data.append({"name": manifest.name, "title": manifest.title, "className": manifest.class_name})
        boot = build_bootstrap_html(
            _default_theme(root, themes),
            True,
            script_json(themes_data),
            hash_links=True,
            server_preference=_server_preference(root),
        )
        new_p0 = _replace_region_html(current_p0, "theme", boot)
        new_p0 = _replace_region_html(new_p0, "theme_dialog", DIALOG_NOTE + boot)
        new_p0 = _with_preference_item(new_p0, _server_preference(root))
        if new_p0 != current_p0:
            if check:
                report.drift.append(f"{PAGE_ZERO.as_posix()}: bootstrap regions")
            else:
                page_zero.write_text(new_p0, encoding="utf-8", newline="\n")

    # (1c) runtime script in static-files/js
    runtime_src = root / "installer/theme-factory-runtime.js"
    runtime_dst = source / "js/theme-factory-runtime.js"
    if runtime_src.is_file():
        runtime_bytes = runtime_src.read_bytes()
        if not runtime_dst.is_file() or runtime_dst.read_bytes() != runtime_bytes:
            if check:
                report.drift.append("static-files/js/theme-factory-runtime.js")
            else:
                runtime_dst.parent.mkdir(parents=True, exist_ok=True)
                runtime_dst.write_bytes(runtime_bytes)

    # (2) desired export content
    wanted: dict[str, bytes] = {}
    for path in _files(source / "css") + _files(source / "js"):
        rel = path.relative_to(source).as_posix()
        if not _skipped(rel):
            wanted[rel] = new_css.encode("utf-8") if path == app_css else path.read_bytes()
    for name in themes:
        wanted.update(_theme_files(root / "sample-themes" / name, name))
    # (2b) one bundle for the app: foundation, pages and every theme, in app.css order (see build_app_bundle)
    theme_bundles = {name: wanted[f"css/themes/{name}/theme.css"].decode("utf-8") for name in themes}
    wanted["css/app.bundle.css"] = build_app_bundle(source / "css", new_css, theme_bundles).encode("utf-8")

    # (3) copy + register
    original_apx = apx.read_text(encoding="utf-8")
    apx_text = original_apx
    for rel, data in wanted.items():
        target = dst / rel
        if not target.is_file() or target.read_bytes() != data:
            report.copied += 1
            if check:
                report.drift.append(f"{rel}: content")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        apx_text, status = _reconcile_block(apx_text, rel)
        if status == "new":
            report.registered += 1
        if status != "same" and check:
            report.drift.append(f"{rel}: registration {status}")

    # (4) prune
    for path in _files(dst / "css") + _files(dst / "js"):
        rel = path.relative_to(dst).as_posix()
        if rel not in wanted:
            report.pruned += 1
            if check:
                report.drift.append(f"{rel}: stale")
            else:
                path.unlink()
                apx_text = _remove_block(apx_text, rel)

    if not check:
        if apx_text != original_apx:
            apx.write_text(apx_text, encoding="utf-8", newline="\n")
        _remove_empty_dirs(dst / "css")
        _remove_empty_dirs(dst / "js")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble app 102 static files into the APEXLang export")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--check", action="store_true", help="Report drift between sources and export; write nothing")
    args = parser.parse_args(argv)
    report = sync(args.repo_root, check=args.check)
    if args.check:
        for item in report.drift:
            print(f"SYNC_STATIC drift {item}")
        print(f"SYNC_STATIC status={'FAIL' if report.drift else 'PASS'} drift={len(report.drift)}")
        return 1 if report.drift else 0
    print(f"sync-static: themes=[{' '.join(report.themes)}] copied={report.copied} "
          f"registered={report.registered} pruned={report.pruned}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
