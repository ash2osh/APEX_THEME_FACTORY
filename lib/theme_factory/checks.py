"""Quiet, composed author-lane checks."""

from dataclasses import dataclass
import hashlib
import re
import json
from pathlib import Path
import struct
import tempfile
import time

from lib.theme_factory.adapters import COPY_SHARE_WARNING, copied_block_share
from lib.theme_factory.archive import build_package_from_root, verify_package
from lib.theme_factory.css_bundle import build_theme_css
from lib.theme_factory.css_policy import scan_package
from lib.theme_factory.discovery import discover_themes
from lib.theme_factory.errors import PackageError
from lib.theme_factory.fingerprint import _css_declarations, _parse_rgb, _resolve_color, check_uniqueness
from lib.theme_factory.manifest import NAME_REGEX, ThemeManifest, load_manifest
from lib.theme_factory.recipe import ThemeRecipe, contrast_ratio, load_recipe, validate_core_contrast


SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass(frozen=True)
class CheckIssue:
    severity: str
    code: str
    message: str
    path: str = ""
    line: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "path": self.path,
            "line": self.line,
        }


@dataclass(frozen=True)
class CheckReport:
    status: str
    theme: str
    duration_ms: int
    issues: tuple[CheckIssue, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "theme": self.theme,
            "durationMs": self.duration_ms,
            "issues": [issue.to_dict() for issue in self.issues],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), separators=(",", ":"), sort_keys=True)

    def to_human(self) -> str:
        summary = (
            f"THEME_CHECK theme={self.theme} status={self.status} "
            f"duration_ms={self.duration_ms} issues={len(self.issues)}"
        )
        if not self.issues:
            return summary
        details = [
            f"{issue.severity.upper()} {issue.code} {issue.path}:{issue.line} {issue.message}".strip()
            for issue in self.issues
        ]
        return "\n".join((summary, *details))


def jpeg_dimensions_from_bytes(data: bytes) -> tuple[int, int] | None:
    if not data.startswith(b"\xff\xd8"):
        return None
    offset = 2
    size_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    standalone_markers = {0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8, 0xD9}
    while offset + 1 < len(data):
        if data[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset >= len(data):
            return None
        marker = data[offset]
        offset += 1
        if marker == 0x00 or marker in standalone_markers:
            continue
        if offset + 2 > len(data):
            return None
        length = struct.unpack(">H", data[offset:offset + 2])[0]
        if marker in size_markers and offset + 7 <= len(data):
            height, width = struct.unpack(">HH", data[offset + 3:offset + 7])
            return width, height
        if length < 2:
            return None
        offset += length
    return None


def _jpeg_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return jpeg_dimensions_from_bytes(data)


def _relative(repo_root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return str(path)


def _cover_issues(repo_root: Path, theme_root: Path, manifest: ThemeManifest | None) -> list[CheckIssue]:
    cover = theme_root / (manifest.cover if manifest else Path("preview/cover.jpg"))
    relative = _relative(repo_root, cover)
    if not cover.is_file():
        return [CheckIssue("error", "COVER_MISSING", "Declared 960px gallery cover is missing", relative)]
    dimensions = _jpeg_dimensions(cover)
    if dimensions is None:
        return [CheckIssue("error", "COVER_INVALID", "Gallery cover is not a readable JPEG", relative)]
    if dimensions[0] != 960:
        return [
            CheckIssue(
                "error",
                "COVER_WIDTH",
                f"Gallery cover width is {dimensions[0]}px; expected 960px",
                relative,
            )
        ]
    return []


def _font_provenance_issues(repo_root: Path, theme_root: Path, recipe: ThemeRecipe | None) -> list[CheckIssue]:
    if recipe is None or recipe.font_provenance is None:
        return []
    issues = []
    for face in recipe.font_provenance.faces:
        path = theme_root / face.file
        relative = _relative(repo_root, path)
        if not path.is_file():
            issues.append(CheckIssue("error", "FONT_FILE_MISSING", "Provenance font file is missing", relative))
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != face.sha256:
            issues.append(
                CheckIssue("error", "FONT_HASH_MISMATCH", f"Expected SHA-256 {face.sha256}, got {actual}", relative)
            )
    return issues


# Text pairs every theme must pass as shipped (WCAG AA 4.5:1), read from css/tokens.css rather than the recipe.
TOKEN_CONTRAST_PAIRS = (
    ("--app-text-primary", "--app-surface-page"),
    ("--app-text-primary", "--app-surface-card"),
    ("--app-text-secondary", "--app-surface-page"),
    ("--app-text-secondary", "--app-surface-card"),
    ("--app-text-on-accent", "--app-color-primary"),
)
# Recipe palette anchor -> the token that carries it in css/tokens.css.
RECIPE_TOKEN_ROLES = (
    ("page", "page", "--app-surface-page"),
    ("card", "card", "--app-surface-card"),
    ("chrome", "chrome", "--app-surface-chrome"),
    ("textPrimary", "text_primary", "--app-text-primary"),
    ("textSecondary", "text_secondary", "--app-text-secondary"),
    ("accent", "accent", "--app-color-primary"),
    ("onAccent", "on_accent", "--app-text-on-accent"),
    ("danger", "danger", "--app-color-danger"),
)


# The app-facing --tf-* pairs (docs/CONSUMER_CSS.md), WCAG AA 4.5:1, resolved from the foundation plus the theme's
# css/tokens.css: what a consumer app gets when it puts one on the other.
THEME_PAIR_CONTRAST = (
    ("--tf-on-primary", "--tf-primary"),
    ("--tf-on-success", "--tf-success"),
    ("--tf-on-warning", "--tf-warning"),
    ("--tf-on-danger", "--tf-danger"),
    ("--tf-on-info", "--tf-info"),
    ("--tf-text", "--tf-surface-page"),
    ("--tf-text", "--tf-surface-raised"),
    ("--tf-text-muted", "--tf-surface-page"),
    ("--tf-text-muted", "--tf-surface-raised"),
    ("--tf-primary-text", "--tf-surface-raised"),
    ("--tf-sidebar-text", "--tf-sidebar-background"),
    ("--tf-sidebar-text-muted", "--tf-sidebar-background"),
    ("--tf-sidebar-text-selected", "--tf-sidebar-background"),
)
FOUNDATION_TOKENS = Path("static-files/css/foundation/tokens.css")
# Side-menu labels read from css/apex/shell.css: text property -> its fill, drawn over --app-surface-chrome.
NAV_STATE_PAIRS = (
    ("--a-treeview-node-selected-text-color", "--a-treeview-node-selected-background-color"),
    ("--a-treeview-node-focused-text-color", "--a-treeview-node-focused-background-color"),
)
_VAR_RE = re.compile(r"^var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*(.+))?\)$", re.DOTALL)


_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_CUSTOM_DECL_OPT_SEMI_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;{}]+?)\s*(?:;|(?=\})|$)")
_RULE_BLOCK_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")


def _custom_declarations(content: str) -> dict[str, str]:
    """Custom property declarations from CSS text, allowing an optional trailing semicolon."""
    cleaned = _COMMENT_RE.sub(" ", content)
    return {name: value.strip() for name, value in _CUSTOM_DECL_OPT_SEMI_RE.findall(cleaned)}


def _shell_treenav_declarations(content: str) -> dict[str, str]:
    """Custom property declarations from `.t-TreeNav` rules in `shell.css` (avoids unrelated selectors masking them)."""
    cleaned = _COMMENT_RE.sub(" ", content)
    declarations: dict[str, str] = {}
    for selector, body in _RULE_BLOCK_RE.findall(cleaned):
        if ".t-TreeNav" not in selector:
            continue
        for name, value in _CUSTOM_DECL_OPT_SEMI_RE.findall(body):
            declarations[name] = value.strip()
    return declarations


def _rgba(value: str, declarations: dict[str, str], depth: int = 0) -> tuple[float, float, float, float] | None:
    """A CSS value resolved to (r, g, b, alpha) in 0..1, following var() and its fallback; None if not a colour."""
    value = value.strip().removesuffix("!important").strip()
    if depth > 16 or not value:
        return None
    match = _VAR_RE.match(value)
    if match:
        name, fallback = match.group(1), match.group(2)
        if name in declarations:
            return _rgba(declarations[name], declarations, depth + 1)
        return _rgba(fallback, declarations, depth + 1) if fallback else None
    hex4 = re.fullmatch(r"#([0-9a-fA-F]{4})", value)
    if hex4:
        digits = hex4.group(1)
        return (
            int(digits[0] * 2, 16) / 255,
            int(digits[1] * 2, 16) / 255,
            int(digits[2] * 2, 16) / 255,
            int(digits[3] * 2, 16) / 255,
        )
    try:
        channels = _parse_rgb(value)
    except ValueError:
        return None
    if channels is None:
        return None
    alpha = 1.0
    hex8 = re.fullmatch(r"#[0-9a-fA-F]{8}", value)
    if hex8:
        alpha = int(value[7:9], 16) / 255
    else:
        parts = re.match(r"(?i)(?:rgb|hsl)a?\(([^)]*)\)", value)
        raw = [part for part in re.split(r"[\s,/]+", parts.group(1).strip()) if part] if parts else []
        if len(raw) >= 4:
            try:
                alpha = float(raw[3][:-1]) / 100 if raw[3].endswith("%") else float(raw[3])
            except ValueError:
                return None
    return (*channels, max(0.0, min(1.0, alpha)))


def _over(top: tuple[float, float, float, float], under: str) -> str:
    """Composite a translucent colour over an opaque #RRGGBB, as #RRGGBB."""
    base = [int(under[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    mixed = [top[i] * top[3] + base[i] * (1 - top[3]) for i in range(3)]
    return "#" + "".join(f"{round(value * 255):02X}" for value in mixed)


def _hex(color: tuple[float, float, float, float]) -> str:
    return "#" + "".join(f"{round(value * 255):02X}" for value in color[:3])


def theme_pair_contrast(theme_root: Path, repo_root: Path | None = None) -> tuple[list, list]:
    """(measured, unresolved): measured pairs as (foreground, background, fg hex, bg hex, ratio); unresolved pairs as
    (foreground, background), left to the live audit (e.g. Iris aliases, translucent fills, color-mix())."""
    tokens_path = theme_root / "css/tokens.css"
    if not tokens_path.is_file():
        return [], []
    theme = _custom_declarations(tokens_path.read_text(encoding="utf-8"))
    foundation_path = (repo_root or theme_root.parent.parent) / FOUNDATION_TOKENS
    foundation = _custom_declarations(foundation_path.read_text(encoding="utf-8")) if foundation_path.is_file() else {}
    declarations = {**foundation, **theme}
    results, unresolved = [], []
    for foreground, background in THEME_PAIR_CONTRAST:
        fg = _rgba(f"var({foreground})", declarations)
        bg = _rgba(f"var({background})", declarations)
        if fg is None or bg is None or bg[3] < 0.999:
            unresolved.append((foreground, background))
            continue
        under = _hex(bg)
        results.append((foreground, background, _over(fg, under), under, contrast_ratio(_over(fg, under), under)))
    shell = theme_root / "css/apex/shell.css"
    chrome = _rgba("var(--app-surface-chrome)", declarations)
    if shell.is_file():
        shell_text = shell.read_text(encoding="utf-8")
        treenav_decls = _shell_treenav_declarations(shell_text)
        merged = {**declarations, **treenav_decls}
        for text_name, fill_name in NAV_STATE_PAIRS:
            if text_name not in treenav_decls:
                continue
            fg = _rgba(f"var({text_name})", merged)
            if fg is None or chrome is None or chrome[3] < 0.999:
                unresolved.append((text_name, f"{fill_name} over --app-surface-chrome"))
                continue
            fill = _rgba(f"var({fill_name})", merged)
            under = _over(fill, _hex(chrome)) if fill is not None else _hex(chrome)
            shown = _over(fg, under)
            results.append((text_name, f"{fill_name} over --app-surface-chrome", shown, under, contrast_ratio(shown, under)))
    return results, unresolved


def _theme_pair_issues(repo_root: Path, theme_root: Path) -> list[CheckIssue]:
    """Build-time contrast of the theme's own colour pairs: the --tf-* API pairs and the selected side-menu labels."""
    issues = []
    measured, unresolved = theme_pair_contrast(theme_root, repo_root)
    for foreground, background, fg, bg, ratio in measured:
        if ratio < 4.5:
            path = "css/apex/shell.css" if foreground.startswith("--a-treeview") else "css/tokens.css"
            issues.append(CheckIssue("error", "THEME_PAIR_CONTRAST",
                                     f"{foreground} on {background} is {ratio:.2f}:1 ({fg} on {bg}); AA needs 4.5:1",
                                     _relative(repo_root, theme_root / path)))
    # As with TOKENS_UNRESOLVED: a theme that aliases Iris for every pair (Linen) is a deliberate design, left to the
    # live audit; only a partial mix, where some pairs escape the check, is worth a note.
    if unresolved and measured:
        issues.append(CheckIssue("info", "THEME_PAIRS_UNRESOLVED",
                                 f"{len(unresolved)} pair(s) could not be resolved statically, so not measured here "
                                 "(the live audit checks them): "
                                 + ", ".join(f"{fg} on {bg}" for fg, bg in unresolved),
                                 _relative(repo_root, theme_root / "css/tokens.css")))
    return issues


def _shipped_hex(name: str, declarations: dict[str, str]) -> str | None:
    """The token's colour as #RRGGBB (any alpha is ignored), or None when it is not a literal colour."""
    literal = _resolve_color(name, declarations)
    channels = _parse_rgb(literal) if literal else None
    return "#" + "".join(f"{round(value * 255):02X}" for value in channels) if channels else None


def _token_issues(repo_root: Path, theme_root: Path, recipe: ThemeRecipe | None) -> list[CheckIssue]:
    """Contrast of the colours the theme actually ships, and drift between its recipe and its tokens."""
    tokens_path = theme_root / "css/tokens.css"
    if not tokens_path.is_file():
        return []
    relative = _relative(repo_root, tokens_path)
    declarations = _css_declarations(tokens_path.read_text(encoding="utf-8"))
    issues: list[CheckIssue] = []
    unresolved: set[str] = set()
    for foreground, background in TOKEN_CONTRAST_PAIRS:
        fg, bg = _shipped_hex(foreground, declarations), _shipped_hex(background, declarations)
        if fg is None or bg is None:
            unresolved.update(name for name, value in ((foreground, fg), (background, bg)) if value is None)
            continue
        ratio = contrast_ratio(fg, bg)
        if ratio < 4.5:
            issues.append(CheckIssue("error", "TOKEN_CONTRAST",
                                     f"{foreground} on {background} is {ratio:.2f}:1 ({fg} on {bg}); AA needs 4.5:1",
                                     relative))
    if recipe is not None:
        for anchor, field, token in RECIPE_TOKEN_ROLES:
            shipped = _shipped_hex(token, declarations)
            if shipped is None:
                unresolved.add(token)
                continue
            expected = getattr(recipe.palette, field)
            if shipped.casefold() != expected.casefold():
                issues.append(CheckIssue("error", "RECIPE_DRIFT",
                                         f"recipe palette.{anchor} is {expected} but {token} ships {shipped}; "
                                         "update the recipe or the token so they agree", relative))
    checked = {token for pair in TOKEN_CONTRAST_PAIRS for token in pair}
    if recipe is not None:
        checked |= {role[2] for role in RECIPE_TOKEN_ROLES}
    # A theme that aliases Iris for every role (Linen) is a deliberate design, left to the live audit;
    # only a partial mix is worth a note.
    if unresolved and unresolved != checked:
        issues.append(CheckIssue("info", "TOKENS_UNRESOLVED",
                                 "not a literal colour in tokens.css (aliases Iris), so not checked here: "
                                 + ", ".join(sorted(unresolved)) + "; the live release smoke audits contrast",
                                 relative))
    return issues


def _sort_issues(issues: list[CheckIssue]) -> tuple[CheckIssue, ...]:
    return tuple(
        sorted(
            issues,
            key=lambda issue: (
                SEVERITY_ORDER.get(issue.severity, 99),
                issue.code,
                issue.path,
                issue.line,
                issue.message,
            ),
        )
    )


def run_theme_checks(repo_root: Path, theme_name: str) -> CheckReport:
    """Run all cheap author checks directly and aggregate every finding."""

    if not isinstance(theme_name, str) or not NAME_REGEX.fullmatch(theme_name):
        raise PackageError(f"Invalid theme name '{theme_name}'")

    started = time.perf_counter()
    repo_root = Path(repo_root).resolve()
    theme_root = repo_root / "sample-themes" / theme_name

    issues: list[CheckIssue] = []
    manifest = None
    recipe = None
    try:
        manifest = load_manifest(theme_root / "theme.json", theme_root)
    except PackageError as exc:
        issues.append(CheckIssue("error", "MANIFEST_INVALID", str(exc), _relative(repo_root, theme_root / "theme.json")))

    recipe_path = theme_root / "theme.recipe.json"
    if recipe_path.is_file():
        try:
            recipe = load_recipe(recipe_path)
            for finding in validate_core_contrast(recipe):
                issues.append(CheckIssue(finding.severity, finding.code, finding.message, _relative(repo_root, recipe_path)))
        except PackageError as exc:
            issues.append(CheckIssue("error", "RECIPE_INVALID", str(exc), _relative(repo_root, recipe_path)))

    if manifest is not None:
        try:
            for violation in scan_package(theme_root, repo_root):
                code = "CSS_" + violation.code.replace("-", "_").upper()
                issues.append(
                    CheckIssue(
                        "error",
                        code,
                        violation.message,
                        _relative(repo_root, violation.path),
                        violation.line,
                    )
                )
        except (PackageError, ValueError) as exc:
            issues.append(CheckIssue("error", "CSS_SCAN_FAILED", str(exc), _relative(repo_root, theme_root / "css")))
        try:
            build_theme_css(repo_root, theme_root, manifest, "author-check")
        except (PackageError, ValueError, OSError) as exc:
            issues.append(CheckIssue("error", "BUNDLE_INVALID", str(exc), _relative(repo_root, theme_root / "css/theme.css")))

    issues.extend(_cover_issues(repo_root, theme_root, manifest))
    issues.extend(_font_provenance_issues(repo_root, theme_root, recipe))
    issues.extend(_token_issues(repo_root, theme_root, recipe))
    issues.extend(_theme_pair_issues(repo_root, theme_root))

    try:
        roots = tuple(theme.root for theme in discover_themes(repo_root))
        if manifest is not None:
            for finding in check_uniqueness(theme_root, roots):
                issues.append(
                    CheckIssue(
                        finding.severity,
                        finding.code,
                        finding.message,
                        _relative(repo_root, theme_root),
                    )
                )
    except (PackageError, ValueError, OSError) as exc:
        issues.append(CheckIssue("error", "UNIQUENESS_FAILED", str(exc), _relative(repo_root, theme_root)))

    if manifest is not None:
        try:
            others = [theme.root for theme in discover_themes(repo_root) if theme.root.resolve() != theme_root.resolve()]
            share, source = copied_block_share(theme_root, others)
            if share >= COPY_SHARE_WARNING:
                issues.append(CheckIssue(
                    "warning", "COPIED_CSS",
                    f"{share:.0%} of this theme's own CSS is copied in blocks from {source}; share those rules "
                    "through a theme-templates/adapters family (docs/BUILDING_A_THEME.md: Shared adapter families) instead",
                    _relative(repo_root, theme_root),
                ))
        except (PackageError, ValueError, OSError) as exc:
            issues.append(CheckIssue("error", "COPY_CHECK_FAILED", str(exc), _relative(repo_root, theme_root)))

    if manifest is not None and not any(issue.code == "COVER_MISSING" for issue in issues):
        try:
            with tempfile.TemporaryDirectory(prefix="theme-author-check-") as temporary:
                package = build_package_from_root(
                    repo_root,
                    theme_root,
                    Path(temporary),
                    source_identity="author-check",
                )
                verify_package(package)
        except (PackageError, ValueError, OSError) as exc:
            issues.append(CheckIssue("error", "ARCHIVE_INVALID", str(exc), _relative(repo_root, theme_root)))

    sorted_issues = _sort_issues(issues)
    status = "ERROR" if any(issue.severity == "error" for issue in sorted_issues) else "PASS"
    elapsed = round((time.perf_counter() - started) * 1000)
    return CheckReport(status, theme_name, elapsed, sorted_issues)
