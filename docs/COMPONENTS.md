# Component Catalog

Registry of reusable application components (spec §36–§38). **Search here before creating a
component.** One row per component; the contract block lives in the component's own section.

Priority reminder (spec §7): existing app component → native APEX → native + CSS → native + Alpine
→ reusable custom component → custom HTML.

## Index

| Component | Kind | CSS | Alpine | Status | Pages |
|---|---|---|---|---|---|
| themeFactoryDisclosure | Alpine Disclosure | n/a | `static-files/js/components/themeFactoryDisclosure.js` | in-use | 409 |
| ApexThemeFactory | Runtime switcher API | n/a | `installer/theme-factory-runtime.js` | in-use | Page 0 / all |
| ApexThemePatterns | Background pattern preference API | n/a | Page 0 bootstrap (`installer/templates/bootstrap.html.tmpl`) | in-use | Page 0 / all |
| Gallery specimen iframe | Theme preview card iframe | `static-files/css/pages/gallery-specimen.css` | `static-files/js/app.js` | in-use | 405 |

## Reusable Components

### themeFactoryDisclosure

```text
COMPONENT       themeFactoryDisclosure
PURPOSE         Refresh-resilient disclosure widget demonstrating Alpine and APEX item state synchronization across region refreshes
CSS             n/a (uses Universal Theme button/region styling)
ALPINE          themeFactoryDisclosure(itemName)  static-files/js/components/themeFactoryDisclosure.js
APEX INPUT      itemName (e.g. P409_DISCLOSURE_OPEN, Y/N string value)
EVENTS          none
SERVER PROCESS  none
TEMPLATE OPTS   #DEFAULT#
RESPONSIVE      inherits container width
ACCESSIBILITY   Native button with type="button", x-bind:aria-expanded="open.toString()", aria-controls="theme_factory_disclosure_panel"; keyboard navigable (Enter/Space)
REFRESH         Refresh-safe: component owns no global refresh listener; Alpine reinitializes replacement markup via mutation lifecycle, reading initial state from APEX item
STATUS          in-use
```

#### Page 409 Verification Steps
1. Navigate to Page 409 (`Theme Factory Lifecycle` under Design).
2. Confirm disclosure button is rendered, initial item `P409_DISCLOSURE_OPEN` is `N`, and panel is hidden with `x-cloak`.
3. Activate toggle with Enter/Space or click: panel appears, `aria-expanded` transitions to `"true"`, and `P409_DISCLOSURE_OPEN` synchronizes to `Y`.
4. Click native `REFRESH_FIXTURE` button (`apex.region('theme_factory_disclosure_region').refresh()`):
   Dynamic content region refreshes via APEX AJAX; newly inserted DOM nodes initialize through Alpine's DOM mutation observer, executing `init()` which reads `P409_DISCLOSURE_OPEN === 'Y'` to restore open state without duplicate listeners or errors.
5. Click toggle to close: panel hides, item synchronizes to `N`. Refresh region: panel correctly remains closed.

### ApexThemeFactory

```text
COMPONENT       ApexThemeFactory
PURPOSE         Frozen runtime API for querying the active theme, listing choices, and switching themes with localStorage/server preference persistence
CSS             n/a (toggles html.app-theme-<name> and dataset.appThemeCurrent)
ALPINE          n/a (loaded via installer/theme-factory-runtime.js; assembled into static-files/js/theme-factory-runtime.js)
APEX INPUT      Optional P0_THEME_FACTORY_THEME (when config.serverPreference === true)
EVENTS          Dispatches CustomEvent("apexthemechange") when applying without reload (isChanged() or blocked storage)
SERVER PROCESS  Optional Ajax call THEME_FACTORY_SAVE_PREFERENCE (submits config.serverItem)
TEMPLATE OPTS   Nav bar switcher menu with .theme-factory-managed-switcher [data-menu] or .app-theme-switcher [data-menu]
RESPONSIVE      native APEX menu
ACCESSIBILITY   Populates native APEX menu radioGroup; translates labels via apex.lang.getMessage with English fallbacks
REFRESH         Bound to window theme42ready.apexThemeFactory; normalizes "none" to "iris" and defaults non-array config.themes to []
STATUS          in-use
```

### ApexThemePatterns

```text
COMPONENT       ApexThemePatterns
PURPOSE         Frozen pre-paint API controlling per-app canvas background pattern visibility (dataset.appPatterns)
CSS             n/a (packages scope pattern CSS to html.app-theme-<name>:not([data-app-patterns="off"]))
ALPINE          n/a (defined inline by Page 0 bootstrap before first paint)
APEX INPUT      none (localStorage key apex.themeFactory.<APP_ID>.patterns)
EVENTS          none (read/updated via getPreference() and setEnabled(true|false|null))
SERVER PROCESS  none
TEMPLATE OPTS   none
RESPONSIVE      inherits package mobile rules (640px and below)
ACCESSIBILITY   Exposed in the Theme switcher submenu as Background pattern (App default / On / Off)
REFRESH         Available immediately on standard and dialog pages before paint
STATUS          in-use
```

### Gallery specimen iframe

```text
COMPONENT       Gallery specimen iframe (.app-gallery-specimen)
PURPOSE         Isolated preview iframe rendered inside each Page 405 Themes card showing a report row, text input, and hot Save button under that card's theme
CSS             static-files/css/pages/gallery-specimen.css
ALPINE          n/a (managed by static-files/js/app.js on tablemodelviewpagechange for #theme_packages_cards)
APEX INPUT      window.APEX_THEME_FACTORY_CONFIG.themes (validates theme names against /^[a-z0-9-]+$/ before srcdoc interpolation)
EVENTS          Listens for iframe load (disconnecting prior ResizeObserver/MutationObserver on reload) and dir attribute mutations
SERVER PROCESS  none
TEMPLATE OPTS   Cards region #theme_packages_cards with .app-theme-card and .app-theme-card--<name> / --none
RESPONSIVE      Auto-resizes iframe height to .sample-content bounding rect
ACCESSIBILITY   Unique title ("<Theme Title> component preview" / "Iris component preview"), tabindex="-1", inert, aria-hidden="true"
REFRESH         Re-runs on Cards tablemodelviewpagechange; excludes both app.bundle.css and app.css from inherited stylesheets
STATUS          in-use
```

## Native APEX components used in app 102 (do not rebuild — style them)

Cards, Content Row, Badge, Interactive Report, Interactive Grid, Classic Report, Modal Dialog,
Drawer, Side Navigation (`t-TreeNav`), Navigation Bar, Breadcrumb, Buttons (`t-Button`), Form items.
Reference pages live in app 102 (e.g. 1201 Regions – Standard, 1202 Region – Alert); use them as
the visual baseline for Iris.

## Theme Lab specimen registry

Page 406 is a consolidated native-component test surface. These groups are stable capture/audit targets; add a
native specimen here before expanding one-off browser page lists.

| Static ID | Native specimens covered |
|---|---|
| `theme_lab_typography` | Arabic/Latin samples, headings, links, all declared font weights, Font APEX isolation |
| `theme_lab_surfaces` | page/chrome/card/subtle surfaces, borders, semantic status colours |
| `theme_lab_buttons` | default, hot, primary, icon, disabled, hover and focus-visible states |
| `theme_lab_forms` | text/select/date/Popup LOV/radio/checkbox, required validation and error states |
| `theme_lab_cards` | Cards and content-row density, selection, badges, actions |
| `theme_lab_ir` / `theme_lab_ig` | IR and IG toolbars, grids, paging, selected/edit/error states |
| `theme_lab_calendar` / `theme_lab_chart` | calendar states and JET SVG chart text/tokens |
| `theme_lab_overlays` | menus, date picker, Popup LOV, modal dialog, drawer and focus containment |

## Template-time component profiles

Profiles live in `theme-templates/components/*.css.tmpl` and are copied into a package when it is created or
regenerated. They are not shared runtime CSS: the package owns the rendered selectors and can diverge afterward.

| Recipe key | Profiles | Rendered owner |
|---|---|---|
| `navigation` | rail, pill, editorial, minimal | `css/apex/shell.css` |
| `cards` | flat, layered, offset, buoyant | `css/apex/regions.css` |
| `buttons` | square, rounded, underline, pill | `css/apex/buttons.css` |
| `forms` | dense, comfortable, outlined, soft | `css/apex/forms.css` |
| `reports` | ruled, spacious | `css/apex/reports.css` |
| `dialogs` | flat, layered, offset | `css/apex/dialogs.css` |

## Contract template

```text
COMPONENT       <name>
PURPOSE         <one sentence>
CSS             .app-<name>                     static-files/css/components/<name>.css
ALPINE          <camelCaseName>                 static-files/js/components/<name>.js
APEX INPUT      <page item(s) it reads/writes>
EVENTS          <custom events dispatched>
SERVER PROCESS  <ajax callback / process names>
TEMPLATE OPTS   <UT template options relied on>
RESPONSIVE      <behaviour per breakpoint>
ACCESSIBILITY   <keyboard, ARIA, focus>
REFRESH         <behaviour after apexafterrefresh>
STATUS          draft | in-use | promoted
```

## Promotion log

| Date | Component | From page | Reason |
|---|---|---|---|
