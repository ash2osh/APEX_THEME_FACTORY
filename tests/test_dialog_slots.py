"""A dialog button in a footer slot must sit in a footer region (uc-apx validate warns otherwise)."""

from pathlib import Path
import unittest

from lib.theme_factory.dialog_slots import page_issues, pages_issues

ROOT = Path(__file__).resolve().parents[1]


def page(mode="modalDialog", region_slot="dialogFooter", button_slot="create", parent="", template="buttons-container"):
    parent_line = f"            parentRegion: @{parent}\n" if parent else ""
    return f"""page 50 (
    pageMode: {mode}

    region outer (
        layout {{
            slot: {region_slot}
        }}
    )

    region buttons (
        layout {{
{parent_line}            slot: {"body" if parent else region_slot}
        }}
        appearance {{
            template: @/{template}
        }}
    )

    button save (
        layout {{
            region: @buttons
            slot: {button_slot}
        }}
    )
)
"""


class DialogSlotTests(unittest.TestCase):
    def test_footer_slot_in_a_footer_region_is_fine(self):
        self.assertEqual(page_issues(page()), [])
        self.assertEqual(page_issues(page(region_slot="wizardButtons", button_slot="next")), [])

    def test_footer_slot_in_a_content_region_is_flagged(self):
        issues = page_issues(page(region_slot="contentBody"), "p00050-x.apx")
        self.assertEqual([(i.button, i.slot, i.region_slot) for i in issues], [("save", "create", "contentBody")])
        self.assertIn("renders inside the content", issues[0].message())

    def test_sub_region_takes_its_ancestors_position(self):
        self.assertEqual(len(page_issues(page(region_slot="contentBody", parent="outer"))), 1)
        self.assertEqual(page_issues(page(region_slot="dialogFooter", parent="outer")), [])

    def test_normal_pages_and_other_slots_are_ignored(self):
        self.assertEqual(page_issues(page(mode="normal", region_slot="contentBody")), [])
        self.assertEqual(page_issues(page(region_slot="contentBody", button_slot="body")), [])

    def test_a_standard_regions_header_buttons_are_not_footer_buttons(self):
        self.assertEqual(page_issues(page(region_slot="contentBody", button_slot="edit", template="standard")), [])

    def test_app_102_dialogs_keep_footer_buttons_in_the_footer(self):
        self.assertEqual([i.message() for i in pages_issues(ROOT / "applications/ut/pages")], [])

    def test_quoted_names_and_fenced_close_paren_parse_accurately(self):
        text = '''page 60 (
    pageMode: modalDialog

    region "Dialog Buttons" (
        source {
            htmlCode: ```html
    )
    region fake (
        layout { slot: dialogFooter }
    )
```
        }
        layout {
            slot: contentBody
        }
        appearance {
            template: @/buttons-container
        }
    )

    button "Save Changes" (
        layout {
            region: @"Dialog Buttons"
            slot: create
        }
    )
)
'''
        issues = page_issues(text, "p00060-q.apx")
        self.assertEqual([(i.button, i.region, i.slot, i.region_slot) for i in issues],
                         [("Save Changes", "Dialog Buttons", "create", "contentBody")])

    def test_extracts_slot_from_layout_and_template_from_appearance_only(self):
        text = """page 61 (
    pageMode: modalDialog

    region buttons (
        layout {
            slot: contentBody
        }
        options {
            template: @/buttons-container
        }
        appearance {
            template: @/standard
        }
    )

    button save (
        source {
            slot: create
        }
        layout {
            region: @buttons
            slot: create
        }
    )
)
"""
        self.assertEqual(page_issues(text, "p00061-x.apx"), [])


if __name__ == "__main__":
    unittest.main()
