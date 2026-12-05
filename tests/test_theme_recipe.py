import json
import shutil
import tempfile
import unittest
from pathlib import Path

from lib.theme_factory.errors import PackageError
from lib.theme_factory.recipe import contrast_ratio, load_recipe, validate_core_contrast


class ThemeRecipeTests(unittest.TestCase):
    fixtures = Path(__file__).parent / "fixtures/recipes"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def valid_raw(self) -> dict:
        return json.loads((self.fixtures / "valid-dark.json").read_text(encoding="utf-8"))

    def load(self, raw: dict, directory: str | None = None):
        theme_name = directory or raw["identity"]["name"]
        root = self.tmp / theme_name
        root.mkdir(parents=True, exist_ok=True)
        path = root / "theme.recipe.json"
        path.write_text(json.dumps(raw), encoding="utf-8")
        return load_recipe(path)

    def load_fixture(self, name: str):
        raw = json.loads((self.fixtures / name).read_text(encoding="utf-8"))
        return self.load(raw)

    def v2_raw(self) -> dict:
        raw = self.valid_raw()
        raw["schemaVersion"] = 2
        raw["rhythm"] = {"density": "compact", "spacing": "technical", "typeScale": "compact"}
        raw["interaction"] = {"hover": "shift", "selected": "outline", "motion": "precise"}
        raw["responsive"] = {"strategy": "compress", "compactControlsAt": 768}
        return raw

    def test_version_two_axes_are_parsed(self):
        recipe = self.load(self.v2_raw())
        self.assertEqual(recipe.schema_version, 2)
        self.assertEqual(recipe.rhythm.density, "compact")
        self.assertEqual(recipe.rhythm.spacing, "technical")
        self.assertEqual(recipe.rhythm.type_scale, "compact")
        self.assertEqual(recipe.interaction.hover, "shift")
        self.assertEqual(recipe.interaction.selected, "outline")
        self.assertEqual(recipe.interaction.motion, "precise")
        self.assertEqual(recipe.responsive.strategy, "compress")
        self.assertEqual(recipe.responsive.compact_controls_at, 768)

    def test_version_one_receives_compatibility_defaults(self):
        recipe = self.load(self.valid_raw())
        self.assertEqual(recipe.schema_version, 1)
        self.assertEqual(recipe.rhythm, type(recipe.rhythm)("balanced", "technical", "balanced"))
        self.assertEqual(recipe.interaction, type(recipe.interaction)("none", "fill", "precise"))
        self.assertEqual(recipe.responsive, type(recipe.responsive)("reflow", 768))

    def test_version_two_rejects_invalid_axis_values(self):
        cases = (
            ("rhythm", "density", "wide"),
            ("rhythm", "spacing", "airy"),
            ("rhythm", "typeScale", "huge"),
            ("interaction", "hover", "bounce"),
            ("interaction", "selected", "stripe"),
            ("interaction", "motion", "fast"),
            ("responsive", "strategy", "shrink"),
        )
        for section, key, value in cases:
            with self.subTest(section=section, key=key):
                raw = self.v2_raw()
                raw[section][key] = value
                with self.assertRaisesRegex(PackageError, f"{section}/{key}"):
                    self.load(raw)

    def test_version_two_rejects_unsupported_compact_width(self):
        raw = self.v2_raw()
        raw["responsive"]["compactControlsAt"] = 640
        with self.assertRaisesRegex(PackageError, "compactControlsAt"):
            self.load(raw)

    def test_unknown_recipe_property_fails(self):
        raw = self.valid_raw()
        raw["identity"]["surprise"] = True
        with self.assertRaisesRegex(PackageError, "identity/surprise"):
            self.load(raw)

    def test_theme_name_rejects_path_escape(self):
        raw = self.valid_raw()
        raw["identity"]["name"] = "../escape"
        with self.assertRaisesRegex(PackageError, "must match"):
            self.load(raw, directory="safe-directory")

    def test_recipe_name_must_match_parent_directory(self):
        with self.assertRaisesRegex(PackageError, "does not match recipe directory"):
            self.load(self.valid_raw(), directory="different-name")

    def test_colors_are_normalized_and_collections_are_immutable(self):
        recipe = self.load(self.valid_raw())
        self.assertEqual(recipe.palette.page, "#0A0D0B")
        self.assertEqual(recipe.typography.weights, (400, 500, 600, 700))
        self.assertEqual(recipe.identity.keywords, ("technical", "dense"))

    def test_duplicate_or_unknown_weights_fail(self):
        duplicate = self.valid_raw()
        duplicate["typography"]["weights"] = [400, 400, 700]
        with self.assertRaisesRegex(PackageError, "unique"):
            self.load(duplicate)

        unknown = self.valid_raw()
        unknown["identity"]["name"] = "unknown-weight"
        unknown["typography"]["weights"] = [400, 450, 700]
        with self.assertRaisesRegex(PackageError, "valid font weight"):
            self.load(unknown)

    def test_primary_text_below_4_5_is_an_error(self):
        recipe = self.load_fixture("invalid-low-contrast.json")
        issues = validate_core_contrast(recipe)
        pairs = {(issue.code, issue.severity) for issue in issues}
        self.assertIn(("CONTRAST_PRIMARY_CARD", "error"), pairs)
        self.assertIn(("CONTRAST_PRIMARY_PAGE", "error"), pairs)
        self.assertIn(("CONTRAST_FOCUS_CARD", "error"), pairs)

    def test_valid_fixture_has_no_core_contrast_errors(self):
        recipe = self.load_fixture("valid-dark.json")
        self.assertEqual(validate_core_contrast(recipe), ())

    def test_wcag_ratios_match_known_pairs(self):
        self.assertEqual(round(contrast_ratio("#000000", "#FFFFFF"), 2), 21.00)
        self.assertEqual(round(contrast_ratio("#777777", "#FFFFFF"), 2), 4.48)


    def test_shared_adapters_is_an_optional_list_of_known_families(self):
        raw = self.valid_raw()
        self.assertEqual(self.load(raw).identity.name, raw["identity"]["name"])  # absent: fine
        cases = [
            (["dark-chrome"], None),
            ([], None),
            ("dark-chrome", "must be a list"),
            ([1], "must be a list"),
            (["dark-chrome", "dark-chrome"], "unique"),
            (["no-such-family"], "Unknown shared adapter family"),
        ]
        for index, (value, message) in enumerate(cases):
            raw = self.valid_raw()
            directory = f"shared-adapters-{index}"
            raw["identity"]["name"] = directory
            raw["sharedAdapters"] = value
            if message is None:
                self.load(raw, directory)
            else:
                with self.assertRaisesRegex(PackageError, message):
                    self.load(raw, directory)


if __name__ == "__main__":
    unittest.main()
