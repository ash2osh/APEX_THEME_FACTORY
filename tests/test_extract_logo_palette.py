"""Unit tests for brand-theme logo palette extractor and domains.md enum validity."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from lib.theme_factory.recipe import (
    BORDER_STYLES,
    INTERACTION_VALUES,
    MODES,
    PROFILE_VALUES,
    RESPONSIVE_VALUES,
    RESPONSIVE_WIDTHS,
    RHYTHM_VALUES,
    SHADOW_STYLES,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".agents/skills/brand-theme/scripts/extract_logo_palette.py"
DOMAINS_MD = REPO_ROOT / ".agents/skills/brand-theme/references/domains.md"

_SPEC = importlib.util.spec_from_file_location("extract_logo_palette", SCRIPT_PATH)
assert _SPEC and _SPEC.loader
palette_mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(palette_mod)


class ExtractLogoPaletteTests(unittest.TestCase):
    def _write_temp_file(self, suffix: str, content: str) -> Path:
        tmp = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
        tmp.write(content)
        tmp.flush()
        tmp.close()
        path = Path(tmp.name)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        return path

    def test_svg_extraction_handles_hex6_hex3_and_rgb(self) -> None:
        svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
          <rect width="100" height="100" fill="#ffffff"/>
          <path d="M0 0h50v50H0z" fill="#0B5CAD"/>
          <path d="M50 0h50v50H50z" fill="#0b5cad"/>
          <circle cx="25" cy="75" r="20" fill="#f60"/>
          <rect x="55" y="55" width="40" height="40" style="fill: rgb(20, 120, 90); stroke: #111"/>
        </svg>"""
        svg_path = self._write_temp_file(".svg", svg)
        proc = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), str(svg_path), "--mode", "light", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)

        self.assertEqual(data["format"], "svg")
        self.assertEqual(data["mode"], "light")
        accent_hexes = [c["hex"] for c in data["colors"]]
        self.assertEqual(accent_hexes[0], "#0B5CAD")
        self.assertIn("#FF6600", accent_hexes)
        self.assertIn("#14785A", accent_hexes)

        # Near-white and near-black belong in neutrals, not accent candidates.
        neutral_hexes = [n["hex"] for n in data["neutrals"]]
        self.assertIn("#FFFFFF", neutral_hexes)
        self.assertIn("#111111", neutral_hexes)
        self.assertNotIn("#FFFFFF", accent_hexes)
        self.assertNotIn("#111111", accent_hexes)

    def test_noise_filtering_and_wcag_contrast_roles(self) -> None:
        self.assertTrue(palette_mod.is_neutral_noise("#FFFFFF"))
        self.assertTrue(palette_mod.is_neutral_noise("#F9FAFB"))
        self.assertTrue(palette_mod.is_neutral_noise("#09090B"))
        self.assertTrue(palette_mod.is_neutral_noise("#808080"))
        self.assertFalse(palette_mod.is_neutral_noise("#0B5CAD"))
        self.assertFalse(palette_mod.is_neutral_noise("#B45309"))

        # Exact known black/white contrast ratio is 21:1.
        self.assertEqual(palette_mod.contrast_ratio("#000000", "#FFFFFF"), 21.0)

        cobalt = palette_mod.analyze_color("#0B5CAD", 3, "light")
        self.assertTrue(cobalt["aa_text_on_surface"])
        self.assertTrue(cobalt["aa_large_or_ui"])
        self.assertEqual(cobalt["recommended_role"], "accent_fill")
        self.assertIn("on_light_card", cobalt["contrast"])
        self.assertIn("on_dark_card", cobalt["contrast"])
        self.assertIn("white_text_on_color", cobalt["contrast"])
        self.assertIn("dark_text_on_color", cobalt["contrast"])

    def test_missing_file_and_unsupported_extension_fail(self) -> None:
        missing = REPO_ROOT / "scratch/does-not-exist-logo.svg"
        proc_missing = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), str(missing)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc_missing.returncode, 0)
        self.assertIn("not found", proc_missing.stderr.lower())

        bad_ext = self._write_temp_file(".bmp", "fake")
        proc_bad = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), str(bad_ext)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc_bad.returncode, 0)
        self.assertIn("unsupported", proc_bad.stderr.lower())

    def test_domains_md_enums_match_recipe_py(self) -> None:
        text = DOMAINS_MD.read_text(encoding="utf-8")
        lines = text.splitlines()

        matrix_rows = [
            line for line in lines if re.match(r"^\|\s*\*\*[1-7]\.\s+", line)
        ]
        self.assertEqual(len(matrix_rows), 7, "Expected 7 domain rows in domains.md matrix")

        def parse_ticks(cell: str) -> list[str]:
            return re.findall(r"`([^`]+)`", cell)

        for row in matrix_rows:
            cols = [c.strip() for c in row.strip().strip("|").split("|")]
            self.assertGreaterEqual(len(cols), 10, f"Unexpected column count in row: {row}")

            modes = parse_ticks(cols[1])
            self.assertEqual(len(modes), 1)
            self.assertIn(modes[0], MODES)

            border_style, shadow_style = parse_ticks(cols[2])
            self.assertIn(border_style, BORDER_STYLES)
            self.assertIn(shadow_style, SHADOW_STYLES)

            nav, cards, buttons = parse_ticks(cols[3])
            self.assertIn(nav, PROFILE_VALUES["navigation"])
            self.assertIn(cards, PROFILE_VALUES["cards"])
            self.assertIn(buttons, PROFILE_VALUES["buttons"])

            forms, reports, dialogs = parse_ticks(cols[4])
            self.assertIn(forms, PROFILE_VALUES["forms"])
            self.assertIn(reports, PROFILE_VALUES["reports"])
            self.assertIn(dialogs, PROFILE_VALUES["dialogs"])

            density, spacing, type_scale = parse_ticks(cols[5])
            self.assertIn(density, RHYTHM_VALUES["density"])
            self.assertIn(spacing, RHYTHM_VALUES["spacing"])
            self.assertIn(type_scale, RHYTHM_VALUES["typeScale"])

            hover, selected, motion = parse_ticks(cols[6])
            self.assertIn(hover, INTERACTION_VALUES["hover"])
            self.assertIn(selected, INTERACTION_VALUES["selected"])
            self.assertIn(motion, INTERACTION_VALUES["motion"])

            strategy, width_str = parse_ticks(cols[7])
            self.assertIn(strategy, RESPONSIVE_VALUES)
            self.assertIn(int(width_str), RESPONSIVE_WIDTHS)

            adapters_raw = parse_ticks(cols[8])[0]
            adapters = json.loads(adapters_raw)
            self.assertIsInstance(adapters, list)
            for item in adapters:
                self.assertEqual(item, "dark-chrome")


if __name__ == "__main__":
    unittest.main()
