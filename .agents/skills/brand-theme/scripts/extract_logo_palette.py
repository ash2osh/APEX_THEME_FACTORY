#!/usr/bin/env python3
"""Extract candidate brand colors from a logo file with WCAG 2.1 contrast scores.

Zero mandatory third-party dependencies:
- SVG files are parsed via XML/regex for #RGB, #RRGGBB, and rgb(...) colors.
- Raster images (.png/.jpg/.jpeg/.webp) use Pillow if installed; otherwise exit 0
  with a structured fallback message instructing visual inspection.
"""

from __future__ import annotations

import argparse
from collections import Counter
import colorsys
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

SUPPORTED_SVG = {".svg"}
SUPPORTED_RASTER = {".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED_EXTS = SUPPORTED_SVG | SUPPORTED_RASTER

LIGHT_SURFACE = "#FFFFFF"
DARK_SURFACE = "#151B26"
WHITE_TEXT = "#FFFFFF"
DARK_TEXT = "#111827"

HEX_6_RE = re.compile(r"#([0-9a-fA-F]{6})(?![0-9a-fA-F])")
HEX_3_RE = re.compile(r"#([0-9a-fA-F]{3})(?![0-9a-fA-F])")
RGB_RE = re.compile(
    r"rgb\(\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*,\s*([0-9]{1,3})\s*\)",
    re.IGNORECASE,
)


def clamp_byte(value: int) -> int:
    return max(0, min(255, value))


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{clamp_byte(r):02X}{clamp_byte(g):02X}{clamp_byte(b):02X}"


def normalize_color_token(token: str) -> str | None:
    s = token.strip()
    if not s or s.lower() in {"none", "transparent", "currentcolor", "inherit"}:
        return None
    if s.startswith("url("):
        return None
    m6 = HEX_6_RE.fullmatch(s)
    if m6:
        return f"#{m6.group(1).upper()}"
    m3 = HEX_3_RE.fullmatch(s)
    if m3:
        h = m3.group(1).upper()
        return f"#{h[0]}{h[0]}{h[1]}{h[1]}{h[2]}{h[2]}"
    mrgb = RGB_RE.fullmatch(s)
    if mrgb:
        return rgb_to_hex(int(mrgb.group(1)), int(mrgb.group(2)), int(mrgb.group(3)))
    return None


def _channel_luminance(value: int) -> float:
    s = value / 255.0
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    r, g, b = hex_to_rgb(color)
    return 0.2126 * _channel_luminance(r) + 0.7152 * _channel_luminance(g) + 0.0722 * _channel_luminance(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def is_neutral_noise(color: str) -> bool:
    """Return True for near-white, near-black, or low-saturation neutral grays."""
    r, g, b = hex_to_rgb(color)
    _, lum, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if lum >= 0.93 or lum <= 0.07:
        return True
    if sat < 0.12:
        return True
    return False


def recommend_role(
    contrast_light: float,
    contrast_dark: float,
    contrast_white_text: float,
    contrast_dark_text: float,
    mode: str,
) -> str:
    surface_contrast = contrast_light if mode == "light" else contrast_dark
    best_on_fill = max(contrast_white_text, contrast_dark_text)
    if surface_contrast >= 4.5 and best_on_fill >= 4.5:
        return "accent_fill"
    if surface_contrast >= 4.5:
        return "accent_text"
    if best_on_fill >= 4.5 and surface_contrast >= 3.0:
        return "accent_fill"
    return "surface_tint"


def analyze_color(hex_color: str, count: int, mode: str) -> dict[str, object]:
    c_light = contrast_ratio(hex_color, LIGHT_SURFACE)
    c_dark = contrast_ratio(hex_color, DARK_SURFACE)
    c_white_text = contrast_ratio(WHITE_TEXT, hex_color)
    c_dark_text = contrast_ratio(DARK_TEXT, hex_color)
    surface_contrast = c_light if mode == "light" else c_dark
    return {
        "hex": hex_color,
        "count": count,
        "relative_luminance": round(relative_luminance(hex_color), 4),
        "contrast": {
            "on_light_card": c_light,
            "on_dark_card": c_dark,
            "white_text_on_color": c_white_text,
            "dark_text_on_color": c_dark_text,
        },
        "aa_text_on_surface": surface_contrast >= 4.5,
        "aa_large_or_ui": surface_contrast >= 3.0,
        "recommended_role": recommend_role(c_light, c_dark, c_white_text, c_dark_text, mode),
    }


def _collect_colors_from_text(text: str, counter: Counter[str]) -> None:
    for m in HEX_6_RE.finditer(text):
        counter[f"#{m.group(1).upper()}"] += 1
    # Mask 6-digit hexes so we do not double-count their prefixes as #RGB
    masked = HEX_6_RE.sub(" ", text)
    for m in HEX_3_RE.finditer(masked):
        h = m.group(1).upper()
        counter[f"#{h[0]}{h[0]}{h[1]}{h[1]}{h[2]}{h[2]}"] += 1
    for m in RGB_RE.finditer(text):
        counter[rgb_to_hex(int(m.group(1)), int(m.group(2)), int(m.group(3)))] += 1


def extract_svg_colors(path: Path) -> Counter[str]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    counter: Counter[str] = Counter()
    try:
        root = ET.fromstring(raw)
        for elem in root.iter():
            for attr in ("fill", "stroke", "stop-color", "color"):
                val = elem.attrib.get(attr)
                if val:
                    norm = normalize_color_token(val)
                    if norm:
                        counter[norm] += 1
            style = elem.attrib.get("style")
            if style:
                for decl in style.split(";"):
                    if ":" not in decl:
                        continue
                    prop, val = decl.split(":", 1)
                    if prop.strip().lower() in {"fill", "stroke", "stop-color", "color"}:
                        norm = normalize_color_token(val)
                        if norm:
                            counter[norm] += 1
        # Pick up colors embedded inside <style> blocks too
        for elem in root.iter():
            if elem.tag.split("}")[-1].lower() == "style" and elem.text:
                _collect_colors_from_text(elem.text, counter)
    except ET.ParseError:
        _collect_colors_from_text(raw, counter)

    if not counter:
        _collect_colors_from_text(raw, counter)
    return counter


def extract_raster_colors(path: Path, limit: int) -> tuple[Counter[str] | None, str | None]:
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError:
        return None, "Pillow not installed"

    with Image.open(path) as img:
        rgba = img.convert("RGBA")
        # Composite transparent pixels onto white so alpha-0 backgrounds do not appear as black
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        composited = Image.alpha_composite(background, rgba).convert("RGB")
        composited.thumbnail((256, 256))
        palette_size = max(16, limit * 4)
        quantized = composited.quantize(colors=palette_size)
        palette = quantized.getpalette() or []
        color_counts = quantized.getcolors(maxcolors=palette_size * 2) or []
        counter: Counter[str] = Counter()
        for count, idx in color_counts:
            base = idx * 3
            if base + 2 < len(palette):
                hex_color = rgb_to_hex(palette[base], palette[base + 1], palette[base + 2])
                counter[hex_color] += int(count)
        return counter, None


def build_report(
    path: Path,
    counter: Counter[str],
    mode: str,
    limit: int,
) -> dict[str, object]:
    accent_items: list[tuple[str, int]] = []
    neutral_items: list[tuple[str, int]] = []
    for hex_color, count in counter.most_common():
        if is_neutral_noise(hex_color):
            neutral_items.append((hex_color, count))
        else:
            accent_items.append((hex_color, count))

    colors = [analyze_color(h, c, mode) for h, c in accent_items[:limit]]
    neutrals = [analyze_color(h, c, mode) for h, c in neutral_items[:limit]]
    return {
        "file": str(path),
        "format": path.suffix.lower().lstrip("."),
        "mode": mode,
        "colors": colors,
        "neutrals": neutrals,
        "surfaces": {
            "light_card": LIGHT_SURFACE,
            "dark_card": DARK_SURFACE,
            "white_text": WHITE_TEXT,
            "dark_text": DARK_TEXT,
        },
    }


def print_text_report(report: dict[str, object]) -> None:
    if report.get("fallback"):
        print(f"File: {report['file']}")
        print(f"Fallback: {report['fallback']} ({report.get('reason', 'unavailable')})")
        print("Inspect the logo visually and pick 1-2 dominant brand hex colors to evaluate.")
        return

    print(f"File: {report['file']} ({report['format']}, mode={report['mode']})")
    colors = report.get("colors", [])
    if colors:
        print("\nAccent candidates:")
        for item in colors:
            c = item["contrast"]
            flags = []
            flags.append("AA-text" if item["aa_text_on_surface"] else "no-AA-text")
            flags.append("AA-ui" if item["aa_large_or_ui"] else "low-ui")
            print(
                f"  {item['hex']}  count={item['count']:<5} role={item['recommended_role']:<12} "
                f"on_light={c['on_light_card']:.2f}:1 on_dark={c['on_dark_card']:.2f}:1 "
                f"white_txt={c['white_text_on_color']:.2f}:1 dark_txt={c['dark_text_on_color']:.2f}:1 "
                f"[{', '.join(flags)}]"
            )
    else:
        print("\nAccent candidates: (none found after filtering neutral noise)")

    neutrals = report.get("neutrals", [])
    if neutrals:
        print("\nNeutrals:")
        for item in neutrals:
            print(f"  {item['hex']}  count={item['count']:<5}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract brand palette candidates and WCAG 2.1 contrast scores from a logo file."
    )
    parser.add_argument("logo", help="Path to logo file (.svg, .png, .jpg, .jpeg, .webp)")
    parser.add_argument("--mode", choices=("light", "dark"), default="light", help="Target theme mode")
    parser.add_argument("--limit", type=int, default=6, help="Maximum colors per group (default: 6)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    path = Path(args.logo)
    if not path.exists() or not path.is_file():
        print(f"Error: logo file not found: {path}", file=sys.stderr)
        return 1

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTS:
        supported = ", ".join(sorted(SUPPORTED_EXTS))
        print(f"Error: unsupported file extension '{ext}'. Supported: {supported}", file=sys.stderr)
        return 1

    try:
        if ext in SUPPORTED_SVG:
            counter = extract_svg_colors(path)
        else:
            counter, reason = extract_raster_colors(path, max(1, args.limit))
            if counter is None:
                fallback = {
                    "file": str(path),
                    "format": ext.lstrip("."),
                    "mode": args.mode,
                    "fallback": "inspect_visually",
                    "reason": reason or "Raster extraction unavailable",
                    "colors": [],
                    "neutrals": [],
                }
                if args.json:
                    print(json.dumps(fallback, indent=2))
                else:
                    print_text_report(fallback)
                return 0
    except OSError as exc:
        print(f"Error: could not read logo file: {exc}", file=sys.stderr)
        return 1

    report = build_report(path, counter, args.mode, max(1, args.limit))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_text_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
