#!/usr/bin/env python3
"""Lint a consumer app's own CSS for rules that break under Theme Factory themes (docs/CONSUMER_CSS.md).

    python3 tools/consumer_css_lint.py app.css [more.css ...] [--json] [--strict]

Exit 0 when there are no errors (warnings too with --strict), 1 otherwise, 2 on a usage or read error.
Rules:
  BRAND_TOKEN_SCOPE  error    a --brand-c-* token defined outside the brand scope html:not([class*="app-theme-"])
  LITERAL_COLOR      warning  a literal colour outside the brand and theme-only scopes; write var(--brand-c-<hex>, var(--tf-...))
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

BRAND_SCOPE = re.compile(r'html:not\(\[class\*=["\']?app-theme-["\']?\]\)')
THEME_SCOPE = re.compile(r'html\[class\*=["\']?app-theme-["\']?\]|\.app-theme-[a-z0-9-]+|html\.app-theme-')
COLOR = re.compile(r"(?i)#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?)\([^)]*\)|\b(?:white|black)\b")
WHITE = re.compile(r"(?i)^(?:#fff(?:f)?|#ffffff(?:ff)?|white|rgba?\(\s*255\s*,\s*255\s*,\s*255\s*(?:,\s*1(?:\.0*)?\s*)?\))$")
NEUTRAL = {"transparent", "inherit", "currentcolor", "initial", "unset", "none"}
COLOR_PROPERTIES = re.compile(r"^(?:color|background(?:-color)?|border(?:-[a-z-]+)?-color|border(?:-[a-z]+)?|outline(?:-color)?|"
                              r"fill|stroke|box-shadow|text-decoration-color|caret-color|accent-color)$")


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
    """Blank out comments, keeping newlines so line numbers survive."""
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.DOTALL)


def parse_rules(text: str) -> list[Rule]:
    """Style rules with their selector, flattening @media/@supports/@layer blocks; at-rules without rules are skipped."""
    text = _strip_comments(text)
    rules: list[Rule] = []

    def walk(start: int, end: int) -> None:
        index = start
        while index < end:
            brace = text.find("{", index, end)
            if brace < 0:
                return
            prelude = text[index:brace]
            # A ';' in the prelude ends statements such as @import; the selector starts after the last one.
            cut = prelude.rfind(";")
            selector_start = index + cut + 1 if cut >= 0 else index
            selector = text[selector_start:brace].strip()
            depth, cursor = 1, brace + 1
            while cursor < end and depth:
                depth += {"{": 1, "}": -1}.get(text[cursor], 0)
                cursor += 1
            body_end = cursor - 1
            if selector.startswith("@"):
                if re.match(r"@(media|supports|layer|container|document)\b", selector):
                    walk(brace + 1, body_end)
            else:
                lead = len(text[selector_start:brace]) - len(text[selector_start:brace].lstrip())
                rules.append(Rule(selector, text[brace + 1:body_end],
                                  text.count("\n", 0, selector_start + lead) + 1, text.count("\n", 0, brace) + 1))
            index = cursor

    walk(0, len(text))
    return rules


def _declarations(rule: Rule) -> list[tuple[str, str, int]]:
    found = []
    for match in re.finditer(r"([A-Za-z-][\w-]*)\s*:\s*([^;]+?)\s*(?:;|$)", rule.body):
        line = rule.body_line + rule.body.count("\n", 0, match.start())
        found.append((match.group(1).lower() if not match.group(1).startswith("--") else match.group(1),
                      match.group(2).strip(), line))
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


def _literal_colours(value: str) -> list[str]:
    """Literal colours in a value, ignoring the fallbacks of var() (var(--brand-c-x, #fff) is the intended form)."""
    without_vars = value
    while True:
        reduced = re.sub(r"var\([^()]*(?:\([^()]*\)[^()]*)*\)", "", without_vars)
        if reduced == without_vars:
            break
        without_vars = reduced
    return [match.group(0) for match in COLOR.finditer(without_vars)]


def lint_text(text: str, path: str = "<css>") -> list[Finding]:
    findings: list[Finding] = []
    for rule in parse_rules(text):
        selectors = _selectors(rule.selector)
        brand = bool(selectors) and all(BRAND_SCOPE.search(s) for s in selectors)
        theme_only = bool(selectors) and all(THEME_SCOPE.search(s) and not BRAND_SCOPE.search(s) for s in selectors)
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
            backgrounds = [props.get("background-color"), props.get("background")]
            background_literal = any(v and _literal_colours(v) for v in backgrounds)
            text_literal = bool(props.get("color") and _literal_colours(props["color"]))
            # A fixed status tint keeps its fixed text colour; a theme-only section is deliberate per-theme CSS.
            fixed_tint = (background_literal and text_literal) or theme_only
            for name, value, line in declarations:
                if name.startswith("--") or not COLOR_PROPERTIES.match(name) or fixed_tint:
                    continue
                literals = [c for c in _literal_colours(value) if c.lower() not in NEUTRAL]
                if literals:
                    findings.append(Finding(path, line, "warning", "LITERAL_COLOR",
                                            f"{name}: {literals[0]} is fixed under every theme; write "
                                            f"var(--brand-c-<hex>, var(--tf-...)) with the token defined in the brand "
                                            f"scope, or move it to a theme-only section"))
            colour = props.get("color", "").strip()
            fill = next((v for v in backgrounds if v and "var(" in v), None)
            if WHITE.match(colour) and fill:
                line = next(line for name, _v, line in declarations if name == "color")
                findings.append(Finding(path, line, "warning", "WHITE_ON_FILL",
                                        "white text on a themed fill fails AA in themes with light fills "
                                        "(2.4-2.9:1 seen); use the fill's contrast colour, e.g. var(--tf-on-primary)"))

        if not brand and not theme_only:
            for selector in selectors:
                last = re.split(r"\s*[>+~\s]\s*", selector.strip())[-1]
                if ".a-CardView-item" in last:
                    for name, _value, line in declarations:
                        if name.startswith("border"):
                            findings.append(Finding(path, line, "warning", "CARD_OUTER_LEVEL",
                                                    f"{name} on .a-CardView-item doubles the themes' own card outline "
                                                    "(they style .a-CardView); set --a-cv-* atoms on the region instead "
                                                    "(pitfalls §1.15)"))
                if ".a-CardView-badgeValue" in last:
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
