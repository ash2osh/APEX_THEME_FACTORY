# To-do

## Ideas from a consumer app audit (2026-12-14)

1. Build-time contrast check of each theme's own colour pairs (need 4.5:1).
   - Pairs: primary vs primary-contrast; success vs success-contrast; side-bar (chrome) text vs side-bar background; current/selected tree-nav text vs side-bar background.
   - Evidence: Citrus Pop's current/selected side-menu label uses `--app-color-primary` (teal) on its dark side bar = 2.54:1 (rules in `sample-themes/citrus-pop/css/apex/shell.css`, built into the package `theme.css`, for `.a-TreeView-content.is-current--top` and `--a-treeview-node-selected-text-color` / `--a-treeview-node-focused-text-color`).
   - Evidence: Citrus Pop white on orange #ff6b35 = 2.84:1; white on primary in Velvet Signal 2.96:1 and Solarized Dark 2.4:1.
2. Card View pitfall.
   - The themes style the inner `.a-CardView` (own border + 16px radius) and give the `.a-CardView-badge` holder a coloured background.
   - A consumer app that styles the outer `li.a-CardView-item` (border, radius, top accent) or the `.a-CardView-badgeValue` pill gets a double outline and a pill inside a pill.
   - Document it as a pitfall, and/or style one level only and expose a variable for apps.
3. Publish a small, versioned set of app-facing CSS variables (side-bar text, raised surface, success/danger with their contrast colours), so consumer apps can fix contrast without reaching into package internals such as `--app-text-chrome`.
4. A guide (and optional linter) for consumer-app CSS that follows the themes.
   - Keep the brand look under `html:not([class*="app-theme-"])`.
   - Write colours as `var(--brand-c-<hex>, var(--ut-...))`, with the token defined only in the brand scope.
   - Fixed status tints keep fixed text colours.
   - White text on a coloured fill uses `--ut-palette-primary-contrast`.
   - One section for theme-only overrides under `html[class*="app-theme-"]`.
5. Let `tools/page_audit.py` audit consumer apps on a remote server.
   - Attach to a tab where the user is already signed in, instead of typing f?p URLs (typing them can end the APEX session).
   - Load normal pages that send X-Frame-Options DENY through fetch + iframe `srcdoc` with an injected `<base href>`.
   - Open dialogs by a real click on the parent page's link. Dialog URLs need the `dialogCs` checksum that only the link click adds; the dialog opens in the top window, not in the frame.
6. Fewer audit false positives.
   - The background behind a tree-nav label is a sibling element (`.a-TreeView-row`), invisible to a parent-chain walk. Sample the background at the text's position with `elementsFromPoint`.
   - Re-measure after a redirect: a page reached through a redirect measured differently 2.5 s after load.
7. Check dialog footer button slots in the sample app.
   - `uc-apx validate` warns when a modal-dialog button uses a footer slot (create/next/previous) but sits in a content region.
   - If the factory's own dialogs do the same, add this to the factory's checks.
