"""Balanced APEXLang block parsing and owned-fragment helpers."""

import re
from typing import List, Optional, Tuple

from lib.theme_factory.errors import PackageError


MARKER = "APEX_THEME_FACTORY_MANAGED"
# Ownership must live in data APEX stores and re-exports. APEXLang comment lines are not
# part of the APEX metadata model and never come back from `apex export`, so the managed
# Page 0 regions carry an HTML comment inside their source plus a fixed Static ID, and the
# switcher list entries live in the `theme-factory-` static-id namespace.
MARKER_HTML = f"<!-- {MARKER}:BOOTSTRAP -->"
BOOTSTRAP_REGION_IDS = ("theme_factory_bootstrap", "theme_factory_bootstrap_dialog")
BOOTSTRAP_REGION_NAME_PREFIX = "Theme Factory Bootstrap"
SWITCHER_ENTRY_PREFIX = "theme-factory-"
SWITCHER_PARENT_ID = f"{SWITCHER_ENTRY_PREFIX}switcher-parent"
SWITCHER_ITEM_CLASS = "theme-factory-managed-switcher"
RUNTIME_JS_URL = "#APP_FILES#theme-factory/runtime/theme-factory-runtime.js"
# Optional server-side preference: one hidden Page 0 item with Storage "Per User (Persistent)". APEX keeps its value
# as the workspace user preference PERSISTENT_ITEM_<name>; the item's Comments attribute (stored and re-exported by
# APEX) proves that the installer owns it.
PREFERENCE_ITEM = "P0_THEME_FACTORY_THEME"
PREFERENCE_MARKER = f"{MARKER}:PREFERENCE"


_MATCHING_CLOSE = {"{": "}", "(": ")", "[": "]"}


def _find_matching_brace(text: str, open_pos: int) -> int:
    opener = text[open_pos] if 0 <= open_pos < len(text) else ""
    if opener not in _MATCHING_CLOSE:
        return -1
    stack = [_MATCHING_CLOSE[opener]]
    pos = open_pos + 1
    in_str = False
    in_fence = False

    while pos < len(text) and stack:
        c = text[pos]
        if in_fence:
            if text[pos:pos + 3] == "```":
                in_fence = False
                pos += 3
                continue
        elif text[pos:pos + 3] == "```":
            in_fence = True
            pos += 3
            continue
        elif in_str:
            if c == "\\" and pos + 1 < len(text):
                pos += 2
                continue
            if c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif text[pos:pos + 2] == "//":
                nl = text.find("\n", pos + 2)
                if nl == -1:
                    return -1
                pos = nl + 1
                continue
            elif c in _MATCHING_CLOSE:
                stack.append(_MATCHING_CLOSE[c])
            elif c in "})]":
                if stack[-1] == c:
                    stack.pop()
                    if not stack:
                        return pos
        pos += 1
    return -1


def _fence_ranges(text: str) -> List[Tuple[int, int]]:
    ranges: List[Tuple[int, int]] = []
    pos = 0
    while True:
        start = text.find("```", pos)
        if start == -1:
            break
        end = text.find("```", start + 3)
        if end == -1:
            ranges.append((start, len(text)))
            break
        ranges.append((start, end + 3))
        pos = end + 3
    return ranges


def _iter_blocks(text: str, keyword: str):
    """Yield (start, end, identifier, body) for top-level `<keyword> <id> ( ... )` blocks.

    Blocks are consumed whole and fenced code blocks are skipped, so nested occurrences
    (for example `pageItem` inside a region's fenced HTML/JS) are never matched.
    """
    pattern = re.compile(rf"^[ \t]*{keyword}[ \t]+(\"[^\"\n]+\"|[^\s(]+)[ \t]*\(", re.MULTILINE)
    fences = _fence_ranges(text)
    position = 0
    while True:
        match = pattern.search(text, position)
        if not match:
            return
        fence_hit = next((end for start, end in fences if start <= match.start() < end), None)
        if fence_hit is not None:
            position = fence_hit
            continue
        close = _find_matching_brace(text, match.end() - 1)
        if close == -1:
            raise PackageError(f"Unbalanced {keyword} block in APEXLang source")
        end = close + 1
        yield match.start(), end, match.group(1).strip('"'), text[match.start():end]
        position = end


def _remove_spans(text: str, spans: List[Tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        # swallow the line break that followed the block and any blank line before it
        while end < len(text) and text[end] in "\r\n":
            end += 1
        while start > 0 and text[start - 1] in " \t":
            start -= 1
        text = text[:start] + text[end:]
    return re.sub(r"\n{3,}", "\n\n", text)


def iter_file_blocks(text: str):
    """Yield (start, end, path, block) for each top-level `file "<path>" ( ... )` block.

    The one parser every static-files edit goes through: parentheses are balanced, so a `)` inside a block
    body (or on a line of its own) never ends the block early.
    """
    return _iter_blocks(text, "file")


def remove_file_blocks(text: str, predicate) -> str:
    """`text` without the file blocks whose path satisfies `predicate(path)`."""
    spans = [(start, end) for start, end, path, _block in iter_file_blocks(text) if predicate(path)]
    return _remove_spans(text, spans) if spans else text


def find_file_block(text: str, path: str) -> Optional[Tuple[int, int]]:
    """The (start, end) of the file block for `path` (start excludes its indentation), or None."""
    for start, end, block_path, block in iter_file_blocks(text):
        if block_path == path:
            return start + len(block) - len(block.lstrip(" \t")), end
    return None


def last_close_paren(text: str, what: str) -> int:
    """Index of the closing `)` of a component file, or a typed error when the export has none."""
    close = text.rfind(")")
    if close == -1:
        raise PackageError(f"{what}: export shape not recognized (no closing parenthesis)", exit_code=3)
    return close


def _is_bootstrap_identity(identifier: str, body: str) -> bool:
    if identifier in BOOTSTRAP_REGION_IDS:
        return True
    dom_id = re.search(r"htmlDomId:\s*([A-Za-z0-9_-]+)", body)
    if dom_id and dom_id.group(1) in BOOTSTRAP_REGION_IDS:
        return True
    name = re.search(r"^\s*name:\s*(.+?)\s*$", body, re.MULTILINE)
    return bool(name and name.group(1).startswith(BOOTSTRAP_REGION_NAME_PREFIX))


def _is_bootstrap_owned(body: str) -> bool:
    return MARKER_HTML in body or "window.APEX_THEME_FACTORY_CONFIG" in body


def strip_bootstrap_regions(p0_text: str) -> str:
    """Remove the Theme Factory bootstrap regions from Page 0 APEXLang text.

    Ownership is proven by content APEX round-trips (the HTML marker / config object
    inside the region source), never by APEXLang comments. A region that claims the
    managed identity (static id, DOM id or name) without that content is a collision;
    a region that carries our content under a foreign identity is refused as well.
    """
    cleaned = re.sub(
        rf"\s*(?:--|//) {MARKER}:BEGIN:REGIONS[\s\S]*?(?:--|//) {MARKER}:END:REGIONS\s*",
        "\n",
        p0_text,
    )
    spans: List[Tuple[int, int]] = []
    for start, end, identifier, body in _iter_blocks(cleaned, "region"):
        identity = _is_bootstrap_identity(identifier, body)
        owned = _is_bootstrap_owned(body)
        if identity and owned:
            spans.append((start, end))
        elif identity:
            raise PackageError(
                f"Managed Page 0 region name collision: region '{identifier}' uses the Theme Factory "
                "identity but does not contain Theme Factory content"
            )
        elif owned:
            raise PackageError(
                f"Theme Factory bootstrap content found in unmanaged Page 0 region '{identifier}'"
            )
    return _remove_spans(cleaned, spans)


def strip_preference_item(p0_text: str) -> str:
    """Remove the managed server-side preference item from Page 0 APEXLang text (absent: unchanged).

    An item with the managed name but without the marker in its comments is a collision, and the marker on an
    item with another name is refused, as for the bootstrap regions.
    """
    spans: List[Tuple[int, int]] = []
    for start, end, identifier, body in _iter_blocks(p0_text, "pageItem"):
        identity = identifier.upper() == PREFERENCE_ITEM
        owned = PREFERENCE_MARKER in body
        if identity and owned:
            spans.append((start, end))
        elif identity:
            raise PackageError(
                f"Managed Page 0 item name collision: item '{identifier}' uses the Theme Factory name "
                "but was not created by the Theme Factory"
            )
        elif owned:
            raise PackageError(f"Theme Factory preference marker found on unmanaged Page 0 item '{identifier}'")
    return _remove_spans(p0_text, spans) if spans else p0_text


def strip_switcher_entries(nav_text: str) -> str:
    """Remove Theme Factory switcher entries (static-id namespace `theme-factory-`)."""
    cleaned = re.sub(
        rf"\s*(?:--|//) {MARKER}:BEGIN:SWITCHER[\s\S]*?(?:--|//) {MARKER}:END:SWITCHER\s*",
        "\n",
        nav_text,
    )
    spans = [
        (start, end)
        for start, end, identifier, _body in _iter_blocks(cleaned, "entry")
        if identifier.startswith(SWITCHER_ENTRY_PREFIX)
    ]
    return _remove_spans(cleaned, spans)


def _list_block_span(lists_text: str, alias: str) -> Optional[Tuple[int, int]]:
    for start, end, identifier, _body in _iter_blocks(lists_text, "list"):
        if identifier == alias:
            return start, end
    return None


def list_is_static(list_body: str) -> bool:
    source = re.search(r"\bsource\s*\{", list_body)
    if not source:
        return True
    close = _find_matching_brace(list_body, source.end() - 1)
    source_body = list_body[source.end():close if close != -1 else len(list_body)]
    kind = re.search(r"\btype:\s*([A-Za-z]+)", source_body)
    return kind is None or kind.group(1).lower() == "static"


def insert_switcher_entries(lists_text: str, alias: str, entries_code: str) -> str:
    span = _list_block_span(lists_text, alias)
    if span is None:
        raise PackageError(f"Navigation bar list '{alias}' not found in lists source")
    start, end = span
    block = lists_text[start:end]
    last_paren = last_close_paren(block, f"Navigation bar list '{alias}'")
    new_block = block[:last_paren].rstrip() + "\n\n" + entries_code.rstrip("\n") + "\n\n)"
    return lists_text[:start] + new_block + lists_text[end:]
