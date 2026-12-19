#!/usr/bin/env python3
"""Lint a consumer app's own CSS for rules that break under Theme Factory themes (docs/CONSUMER_CSS.md).

    python3 tools/consumer_css_lint.py app.css [more.css ...] [--json] [--strict]

Exit 0 when there are no errors (warnings too with --strict), 1 otherwise, 2 on a usage or read error.
Rules:
  BRAND_TOKEN_SCOPE  error    a --brand-c-* token defined outside the brand scope html:not([class*="app-theme-"])
  LITERAL_COLOR      warning  a literal colour (also in a custom property) outside the brand and theme-only scopes; write var(--brand-c-<hex>, var(--tf-...))
  WHITE_ON_FILL      warning  white text on a var() fill; use the fill's contrast colour (--tf-on-primary ...)
  INTERNAL_TOKEN     warning  reads a package-internal token (--app-*); read the versioned --tf-* API instead
  CARD_OUTER_LEVEL   warning  border/radius on li.a-CardView-item or a fill on .a-CardView-badgeValue (pitfalls §1.15)
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sys

BRAND_SCOPE = re.compile(r'html:not\(\[class\*=["\']?app-theme-?["\']?\]\)')
THEME_SCOPE = re.compile(r'html\[class\*=["\']?app-theme-?["\']?\]|\.app-theme-[a-z0-9-]+|html\.app-theme-[a-z0-9-]+')
NOT_RE = re.compile(r":not\((?:[^()]|\([^()]*\))*\)")
# CSS named colours (CSS Color 4), so `color: red` is a literal colour too.
NAMED_COLORS = (
    "aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood "
    "cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray "
    "darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen "
    "darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue "
    "firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew "
    "hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan "
    "lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray "
    "lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue "
    "mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred "
    "midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid "
    "palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple "
    "rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue "
    "slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white "
    "whitesmoke yellow yellowgreen"
).split()
COLOR_FN_NAME = r"(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)"
HEX_OR_FN_COLOR = re.compile(rf"(?i)#[0-9a-f]{{3,8}}\b|\b{COLOR_FN_NAME}\([^)]*\)")
COLOR = re.compile(rf"(?i)#[0-9a-f]{{3,8}}\b|\b{COLOR_FN_NAME}\([^)]*\)|"
                   r"(?<![\w-])(?:" + "|".join(NAMED_COLORS) + r")(?![\w-])")
WHITE = re.compile(
    r"(?i)^(?:#fff(?:f)?|#ffffff(?:ff)?|white|"
    r"rgba?\(\s*255[\s,]+255[\s,]+255\s*(?:[,/]\s*1(?:\.0*)?\s*|[,/]\s*100%\s*)?\)|"
    r"hsla?\(\s*\d+(?:\.\d+)?(?:deg|grad|rad|turn)?[\s,]+\d+(?:\.\d+)?%[\s,]+100%\s*"
    r"(?:[,/]\s*1(?:\.0*)?\s*|[,/]\s*100%\s*)?\))$"
)
NEUTRAL = {"transparent", "inherit", "currentcolor", "initial", "unset", "none"}
FONT_CUSTOM_PROP = re.compile(r"(?i)(?:^--|[-_])font(?:-family|-heading|-body|-mono|-ui|-display|-stack|-face|-name)?(?:$|[-_])")
NON_FONT_PROP_HINT = re.compile(r"(?i)(?:color|colour|bg|background|fill|stroke|border|shadow|tint)")
COLOR_PROPERTIES = re.compile(r"^(?:color|background(?:-[a-z-]+)?|border(?:-[a-z-]+)?|outline(?:-[a-z-]+)?|fill|stroke|"
                              r"(?:box|text)-shadow|text-decoration(?:-color)?|caret-color|accent-color|"
                              r"column-rule(?:-color)?|text-emphasis(?:-color)?)$")

@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    severity: str
    code: str
    message: str

    def human(self) -> str:
        return f"{self.path}:{self.line}: {self.severity.upper()} {self.code} {self.message}"


@dataclass(frozen=True)
class Rule:
    selector: str
    body: str
    line: int
    body_line: int


def _strip_comments(text: str) -> str:
    """Blank out comments, and braces or semicolons inside strings (content: "{"), keeping every newline so line
    numbers survive and every string's other characters so selectors such as [class*="app-theme-"] still read."""
    out, index, quote = [], 0, ""
    while index < len(text):
        character = text[index]
        if quote:
            if character == "\\" and index + 1 < len(text):
                out.append("  " if text[index + 1] != "\n" else " \n")
                index += 2
                continue
            if character == quote:
                quote = ""
            out.append(" " if character in "{};" else character)
        elif text.startswith("/*", index):
            end = text.find("*/", index + 2)
            end = len(text) if end < 0 else end + 2
            out.append(re.sub(r"[^\n]", " ", text[index:end]))
            index = end
            continue
        else:
            if character in "\"'":
                quote = character
            out.append(character)
        index += 1
    return "".join(out)


def _combine_selectors(parents: list[str], nested: str) -> str:
    if not parents:
        return nested
    combined: list[str] = []
    for parent in parents:
        for child in _selectors(nested):
            if "&" in child:
                combined.append(child.replace("&", parent))
            else:
                combined.append(f"{parent} {child}")
    return ", ".join(combined)


def _find_top_level_semicolon(text: str, start: int, end: int) -> int:
    """Return the index of the last `;` at paren/bracket depth 0 in text[start:end], or -1."""
    depth = 0
    last = -1
    for i in range(start, end):
        ch = text[i]
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth > 0:
            depth -= 1
        elif ch == ";" and depth == 0:
            last = i
    return last


def parse_rules(text: str) -> list[Rule]:
    """Style rules with their selector, flattening @media/@supports/@layer and native CSS nesting without merging scopes."""
    text = _strip_comments(text)
    rules: list[Rule] = []

    def walk(start: int, end: int, parent_selectors: list[str] | None = None) -> None:
        index = start
        own_chunks: list[str] = []
        own_start = start
        nested_calls: list[tuple[int, int, list[str] | None]] = []
        while index < end:
            brace = text.find("{", index, end)
            if brace < 0:
                if parent_selectors is not None:
                    own_chunks.append(text[index:end])
                break
            cut = _find_top_level_semicolon(text, index, brace)
            selector_start = cut + 1 if cut >= 0 else index
            selector = text[selector_start:brace].strip()
            depth, cursor = 1, brace + 1
            while cursor < end and depth:
                depth += {"{": 1, "}": -1}.get(text[cursor], 0)
                cursor += 1
            body_end = cursor - 1
            if parent_selectors is not None:
                own_chunks.append(text[index:selector_start])
                own_chunks.append(re.sub(r"[^\n]", " ", text[selector_start:cursor]))
            if selector.startswith("@"):
                if re.match(r"@(media|supports|layer|container|document|scope)\b", selector):
                    nested_calls.append((brace + 1, body_end, parent_selectors))
            else:
                effective = _combine_selectors(parent_selectors, selector) if parent_selectors else selector
                lead = len(text[selector_start:brace]) - len(text[selector_start:brace].lstrip())
                rule_line = text.count("\n", 0, selector_start + lead) + 1
                body_line = text.count("\n", 0, brace) + 1
                # Walk the rule body to separate its own declarations from any nested blocks.
                own_body = walk_rule_body(brace + 1, body_end, _selectors(effective))
                rules.append(Rule(effective, own_body, rule_line, body_line))
            index = cursor
        if parent_selectors is not None:
            _ = own_start
        for n_start, n_end, n_parents in nested_calls:
            walk(n_start, n_end, n_parents)

    def walk_rule_body(start: int, end: int, current_selectors: list[str]) -> str:
        index = start
        own_chunks: list[str] = []
        nested_calls: list[tuple[int, int, list[str]]] = []
        while index < end:
            brace = text.find("{", index, end)
            if brace < 0:
                own_chunks.append(text[index:end])
                break
            cut = _find_top_level_semicolon(text, index, brace)
            selector_start = cut + 1 if cut >= 0 else index
            selector = text[selector_start:brace].strip()
            depth, cursor = 1, brace + 1
            while cursor < end and depth:
                depth += {"{": 1, "}": -1}.get(text[cursor], 0)
                cursor += 1
            body_end = cursor - 1
            own_chunks.append(text[index:selector_start])
            own_chunks.append(re.sub(r"[^\n]", " ", text[selector_start:cursor]))
            if selector.startswith("@"):
                if re.match(r"@(media|supports|layer|container|document|scope)\b", selector):
                    nested_calls.append((brace + 1, body_end, current_selectors))
            else:
                effective = _combine_selectors(current_selectors, selector)
                lead = len(text[selector_start:brace]) - len(text[selector_start:brace].lstrip())
                rule_line = text.count("\n", 0, selector_start + lead) + 1
                body_line = text.count("\n", 0, brace) + 1
                nested_own = walk_rule_body(brace + 1, body_end, _selectors(effective))
                rules.append(Rule(effective, nested_own, rule_line, body_line))
            index = cursor
        for n_start, n_end, n_parents in nested_calls:
            walk(n_start, n_end, n_parents)
        return "".join(own_chunks)

    walk(0, len(text))
    return rules


def _declarations(rule: Rule) -> list[tuple[str, str, int]]:
    found = []
    body = rule.body
    depth = 0
    seg_start = 0
    segments: list[tuple[int, int]] = []
    for index, ch in enumerate(body):
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth > 0:
            depth -= 1
        elif ch == ";" and depth == 0:
            segments.append((seg_start, index))
            seg_start = index + 1
    if seg_start < len(body):
        segments.append((seg_start, len(body)))
    for start, end in segments:
        raw = body[start:end]
        stripped = raw.strip()
        if not stripped or ":" not in stripped:
            continue
        lead = len(raw) - len(raw.lstrip())
        colon = stripped.find(":")
        prop = stripped[:colon].strip()
        value = stripped[colon + 1:].strip()
        if not re.fullmatch(r"[A-Za-z-][\w-]*", prop) or not value:
            continue
        line = rule.body_line + body.count("\n", 0, start + lead)
        name = prop if prop.startswith("--") else prop.lower()
        found.append((name, value, line))
    return found


def _selectors(selector: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for character in selector:
        depth += {"(": 1, ")": -1, "[": 1, "]": -1}.get(character, 0)
        if character == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += character
    parts.append(current.strip())
    return [part for part in parts if part]


def _strip_balanced_calls(value: str, predicate) -> str:
    """Remove balanced function calls `name(...)` when `predicate(name, inner)` is true."""
    out: list[str] = []
    i = 0
    n = len(value)
    while i < n:
        match = re.match(r"([A-Za-z-]+)\(", value[i:])
        if match:
            name = match.group(1)
            open_idx = i + match.end() - 1
            depth = 1
            cursor = open_idx + 1
            while cursor < n and depth:
                if value[cursor] == "(":
                    depth += 1
                elif value[cursor] == ")":
                    depth -= 1
                cursor += 1
            if depth == 0:
                inner = value[open_idx + 1:cursor - 1]
                if predicate(name.lower(), inner):
                    i = cursor
                    continue
        out.append(value[i])
        i += 1
    return "".join(out)


def _literal_colours(value: str, *, include_named: bool = True) -> list[str]:
    """Literal colours in a value, ignoring var() fallbacks, url() calls, and CSS relative color syntax from var()."""
    without_quotes = re.sub(r"\"[^\"]*\"|'[^']*'", "", value)
    without_urls = _strip_balanced_calls(without_quotes, lambda name, _inner: name == "url")
    color_fns = {"rgb", "rgba", "hsl", "hsla", "hwb", "lab", "lch", "oklab", "oklch", "color"}
    without_rel = _strip_balanced_calls(
        without_urls,
        lambda name, inner: name in color_fns and bool(re.match(r"(?i)^\s*from\s+var\(", inner)),
    )
    without_vars = without_rel
    while True:
        reduced = _strip_balanced_calls(without_vars, lambda name, _inner: name == "var")
        if reduced == without_vars:
            break
        without_vars = reduced
    pattern = COLOR if include_named else HEX_OR_FN_COLOR
    return [match.group(0) for match in pattern.finditer(without_vars)]


def _split_compound_selectors(selector: str) -> list[str]:
    """Split a selector on combinators outside `(...)` and `[...]`."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in selector.strip():
        if ch in "([":
            depth += 1
            current.append(ch)
        elif ch in ")]" and depth > 0:
            depth -= 1
            current.append(ch)
        elif depth == 0 and (ch.isspace() or ch in ">+~"):
            token = "".join(current).strip()
            if token:
                parts.append(token)
            current = []
        else:
            current.append(ch)
    token = "".join(current).strip()
    if token:
        parts.append(token)
    return parts


def _targets_class(selector: str, class_name: str) -> bool:
    """True if the selector's subject matches `.class_name`, including inside `:is(...)` / `:where(...)`."""
    compounds = _split_compound_selectors(selector)
    if not compounds:
        return False
    subject = NOT_RE.sub("", compounds[-1])
    if re.search(rf"\.{re.escape(class_name)}(?![\w-])", subject):
        return True
    for match in re.finditer(r":(?:is|where)\(", subject, re.IGNORECASE):
        open_idx = match.end() - 1
        depth = 1
        cursor = open_idx + 1
        while cursor < len(subject) and depth:
            if subject[cursor] == "(":
                depth += 1
            elif subject[cursor] == ")":
                depth -= 1
            cursor += 1
        if depth == 0:
            inner = subject[open_idx + 1:cursor - 1]
            if any(_targets_class(part, class_name) for part in _selectors(inner)):
                return True
    return False


def lint_text(text: str, path: str = "<css>") -> list[Finding]:
    findings: list[Finding] = []
    for rule in parse_rules(text):
        selectors = _selectors(rule.selector)
        brand = bool(selectors) and all(BRAND_SCOPE.search(s) for s in selectors)
        # A theme named inside :not() is the opposite of theme-only: the rule applies under every other theme.
        theme_only = bool(selectors) and all(THEME_SCOPE.search(NOT_RE.sub("", s)) and not BRAND_SCOPE.search(s)
                                             for s in selectors)
        declarations = _declarations(rule)
        props = {name: value for name, value, _line in declarations}

        for name, value, line in declarations:
            if name.startswith("--brand-c-") and not brand:
                findings.append(Finding(path, line, "error", "BRAND_TOKEN_SCOPE",
                                        f"{name} is defined outside html:not([class*=\"app-theme-\"]); define brand "
                                        "tokens only in the brand scope so themes fall through to their var() fallback"))
            for match in re.finditer(r"var\(\s*(--app-[\w-]+)", value):
                findings.append(Finding(path, line, "warning", "INTERNAL_TOKEN",
                                        f"reads {match.group(1)}, a package-internal token that can change in any "
                                        "release; read the versioned --tf-* API instead (docs/CONSUMER_CSS.md)"))

        if not brand:
            solid_backgrounds = [props.get("background-color"), props.get("background")]
            fill_backgrounds = [*solid_backgrounds, props.get("background-image")]
            background_literal = any(v and _literal_colours(v) for v in solid_backgrounds)
            text_literal = bool(props.get("color") and _literal_colours(props["color"]))
            # A fixed status tint keeps its fixed text/background pair; a theme-only section is deliberate per-theme CSS.
            fixed_tint = background_literal and text_literal
            for name, value, line in declarations:
                if theme_only:
                    continue
                if fixed_tint and (name == "color" or name.startswith("background")):
                    continue
                if name.startswith("--"):
                    # A custom property holding a fixed colour freezes it as surely as a property does.
                    if name.startswith("--brand-c-"):
                        continue
                    is_font_prop = bool(FONT_CUSTOM_PROP.search(name)) and not NON_FONT_PROP_HINT.search(name)
                    literals = [c for c in _literal_colours(value, include_named=not is_font_prop)
                                if c.lower() not in NEUTRAL]
                    if literals:
                        findings.append(Finding(path, line, "warning", "LITERAL_COLOR",
                                                f"{name}: {literals[0]} is fixed under every theme; define it as a "
                                                "--brand-c-<hex> token in the brand scope and read it with a --tf-* "
                                                "fallback, or move it to a theme-only section"))
                    continue
                if not COLOR_PROPERTIES.match(name):
                    continue
                literals = [c for c in _literal_colours(value) if c.lower() not in NEUTRAL]
                if literals:
                    findings.append(Finding(path, line, "warning", "LITERAL_COLOR",
                                            f"{name}: {literals[0]} is fixed under every theme; write "
                                            f"var(--brand-c-<hex>, var(--tf-...)) with the token defined in the brand "
                                            f"scope, or move it to a theme-only section"))
            colour = re.sub(r"(?i)\s*!important$", "", props.get("color", "").strip())
            fill = next((v for v in fill_backgrounds if v and "var(" in v), None)
            if WHITE.match(colour) and fill:
                line = next(line for name, _v, line in declarations if name == "color")
                findings.append(Finding(path, line, "warning", "WHITE_ON_FILL",
                                        "white text on a themed fill fails AA in themes with light fills "
                                        "(2.4-2.9:1 seen); use the fill's contrast colour, e.g. var(--tf-on-primary)"))

        if not brand and not theme_only:
            for selector in selectors:
                if _targets_class(selector, "a-CardView-item"):
                    for name, _value, line in declarations:
                        if name.startswith("border"):
                            findings.append(Finding(path, line, "warning", "CARD_OUTER_LEVEL",
                                                    f"{name} on .a-CardView-item doubles the themes' own card outline "
                                                    "(they style .a-CardView); set --a-cv-* atoms on the region instead "
                                                    "(pitfalls §1.15)"))
                if _targets_class(selector, "a-CardView-badgeValue"):
                    for name, _value, line in declarations:
                        if name.startswith("background"):
                            findings.append(Finding(path, line, "warning", "CARD_OUTER_LEVEL",
                                                    f"{name} on .a-CardView-badgeValue puts a pill inside the themes' "
                                                    "coloured badge holder; set --a-cv-badge-background-color instead "
                                                    "(pitfalls §1.15)"))
    return sorted(set(findings), key=lambda f: (f.path, f.line, f.code))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    args = parser.parse_args(argv)
    findings: list[Finding] = []
    for path in args.files:
        try:
            findings.extend(lint_text(path.read_text(encoding="utf-8"), str(path)))
        except OSError as exc:
            print(f"Error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
    errors = sum(f.severity == "error" for f in findings)
    warnings = len(findings) - errors
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "findings": [asdict(f) for f in findings]}, indent=2))
    else:
        for finding in findings:
            print(finding.human())
        print(f"CONSUMER_CSS status={'FAIL' if errors or (args.strict and warnings) else 'PASS'} "
              f"errors={errors} warnings={warnings}")
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
