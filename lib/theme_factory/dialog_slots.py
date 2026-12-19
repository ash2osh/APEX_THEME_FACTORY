"""Dialog footer slots: a dialog button in a footer slot must sit in a footer region.

`uc-apx validate` warns when a modal-dialog button uses a footer slot (create, next, previous, close ...) of a
region that is placed in the dialog's content body: the button then renders inside the content, not in the dialog's
button bar. This checks the APEXLang export offline, so the offline gate catches it before an import.

    python3 -m lib.theme_factory.dialog_slots applications/ut/pages
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import sys

from lib.theme_factory.apexlang_parser import _fence_ranges, _find_matching_brace, _iter_blocks

DIALOG_MODES = {"modalDialog", "nonModalDialog", "drawer"}
# Button slots of the Buttons Container region template that belong in the dialog's button bar. The same slot
# names are header button positions of the Standard region template, so only Buttons Container regions are checked.
BUTTONS_CONTAINER_TEMPLATES = {"buttons-container"}
FOOTER_BUTTON_SLOTS = {"create", "next", "previous", "close", "change", "delete", "edit", "help", "copy"}
# Page positions of the dialog and wizard page templates that render as the footer button bar.
FOOTER_REGION_SLOTS = {"dialogFooter", "wizardButtons"}

_PAGE_MODE = re.compile(r"^\s*pageMode:\s*(\w+)", re.MULTILINE)
_SLOT = re.compile(r"^\s*slot:\s*(\S+)", re.MULTILINE)
_REGION = re.compile(r'^\s*region:\s*@("[^"\n]+"|\S+)', re.MULTILINE)
_PARENT = re.compile(r'^\s*parentRegion:\s*@("[^"\n]+"|\S+)', re.MULTILINE)
_TEMPLATE = re.compile(r"^\s*template:\s*@/(\S+)", re.MULTILINE)


@dataclass(frozen=True)
class SlotIssue:
    page_file: str
    button: str
    slot: str
    region: str
    region_slot: str

    def message(self) -> str:
        return (f"{self.page_file}: button {self.button} uses the footer slot '{self.slot}' of region {self.region}, "
                f"which sits in '{self.region_slot}', not in the dialog footer "
                f"({' or '.join(sorted(FOOTER_REGION_SLOTS))}); it renders inside the content")


def _subblock_body(text: str, subblock_name: str) -> str:
    """Return the body of the first top-level `<subblock_name> { ... }` outside fenced blocks."""
    pattern = re.compile(rf"^\s*{subblock_name}\s*\{{", re.MULTILINE)
    fences = _fence_ranges(text)
    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            return ""
        fence_hit = next((end for start, end in fences if start <= match.start() < end), None)
        if fence_hit is not None:
            pos = fence_hit
            continue
        close = _find_matching_brace(text, match.end() - 1)
        if close == -1:
            return ""
        return text[match.end():close]


def page_issues(text: str, page_file: str = "") -> list[SlotIssue]:
    fences = _fence_ranges(text)
    mode = None
    pos = 0
    while True:
        candidate = _PAGE_MODE.search(text, pos)
        if not candidate:
            break
        fence_hit = next((end for start, end in fences if start <= candidate.start() < end), None)
        if fence_hit is not None:
            pos = fence_hit
            continue
        mode = candidate
        break
    if not mode or mode.group(1) not in DIALOG_MODES:
        return []
    regions: dict[str, tuple[str, str]] = {}
    templates: dict[str, str] = {}
    for _start, _end, name, body in _iter_blocks(text, "region"):
        layout = _subblock_body(body, "layout")
        appearance = _subblock_body(body, "appearance")
        slot = _SLOT.search(layout)
        parent = _PARENT.search(layout)
        template = _TEMPLATE.search(appearance)
        regions[name] = (
            slot.group(1) if slot else "",
            parent.group(1).strip('"') if parent else "",
        )
        templates[name] = template.group(1) if template else ""

    def page_slot(region: str) -> str:
        """The page position a region renders in: a sub-region renders where its top-level ancestor does."""
        seen = set()
        while region in regions and regions[region][1] and region not in seen:
            seen.add(region)
            region = regions[region][1]
        return regions.get(region, ("", ""))[0]

    issues = []
    for _start, _end, name, body in _iter_blocks(text, "button"):
        layout = _subblock_body(body, "layout")
        slot, region = _SLOT.search(layout), _REGION.search(layout)
        if not slot or not region or slot.group(1) not in FOOTER_BUTTON_SLOTS:
            continue
        region_name = region.group(1).strip('"')
        if templates.get(region_name) not in BUTTONS_CONTAINER_TEMPLATES:
            continue   # a Standard region's own header button positions share these names
        where = page_slot(region_name)
        if where and where not in FOOTER_REGION_SLOTS:
            issues.append(SlotIssue(page_file, name, slot.group(1), region_name, where))
    return issues


def pages_issues(pages_dir: Path) -> list[SlotIssue]:
    issues: list[SlotIssue] = []
    for path in sorted(Path(pages_dir).glob("p*.apx")):
        issues.extend(page_issues(path.read_text(encoding="utf-8"), path.name))
    return issues


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    pages_dir = Path(args[0] if args else "applications/ut/pages")
    if not pages_dir.is_dir():
        print(f"Error: {pages_dir} is not a directory", file=sys.stderr)
        return 2
    issues = pages_issues(pages_dir)
    for issue in issues:
        print("  " + issue.message())
    print(f"DIALOG_SLOTS status={'FAIL' if issues else 'PASS'} issues={len(issues)}")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
