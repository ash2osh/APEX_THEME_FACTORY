# APEX Theme Factory

**[Open the hosted theme demo](https://oracleapex.com/ords/r/orochimaru/theme-factory-demo/themes)**, and switch between them from the Theme menu.

**Eleven ready-made themes for Oracle APEX. Change how an app looks without changing the app.**

Each theme is a small CSS package that sits on top of Universal Theme. Your pages, regions and business logic stay
as they are. Remove the theme, and the app goes back to the standard look.

| | |
|---|---|
| [![Carbon Volt](sample-themes/carbon-volt/preview/cover.jpg)](sample-themes/carbon-volt/)<br>**Carbon Volt** (dark)<br>Graphite surfaces with acid lime and cyan. | [![Citrus Pop](sample-themes/citrus-pop/preview/cover.jpg)](sample-themes/citrus-pop/)<br>**Citrus Pop** (light)<br>Fresh aqua, deep teal and tangerine. |
| [![Cobalt Press](sample-themes/cobalt-press/preview/cover.jpg)](sample-themes/cobalt-press/)<br>**Cobalt Press** (light)<br>Warm paper with cobalt and vermilion. | [![Estate Slate](sample-themes/estate-slate/preview/cover.jpg)](sample-themes/estate-slate/)<br>**Estate Slate** (light)<br>Corporate slate and champagne amber. |
| [![Estate Slate Dark](sample-themes/estate-slate-dark/preview/cover.jpg)](sample-themes/estate-slate-dark/)<br>**Estate Slate Dark** (dark)<br>Deep slate with amber and emerald. | [![Linen](sample-themes/linen/preview/cover.jpg)](sample-themes/linen/)<br>**Linen** (light)<br>Quiet white surfaces and one teal accent. |
| [![Solarized Dark](sample-themes/solarized-dark/preview/cover.jpg)](sample-themes/solarized-dark/)<br>**Solarized Dark** (dark)<br>Terminal cyan and deep Solarized blues. | [![Velvet Signal](sample-themes/velvet-signal/preview/cover.jpg)](sample-themes/velvet-signal/)<br>**Velvet Signal** (dark)<br>Aubergine depth and fuchsia signals. |
| [![Coin Cavern](sample-themes/coin-cavern/preview/cover.jpg)](sample-themes/coin-cavern/)<br>**Coin Cavern** (dark)<br>Pixel details and bright green arcade controls. | [![Ramadan Nights](sample-themes/ramadan-nights/preview/cover.jpg)](sample-themes/ramadan-nights/)<br>**Ramadan Nights** (dark)<br>Midnight indigo with lantern gold and emerald. |
| [![Ramadan Dawn](sample-themes/ramadan-dawn/preview/cover.jpg)](sample-themes/ramadan-dawn/)<br>**Ramadan Dawn** (light)<br>Warm parchment with mosque emerald and brass. | |

In the reference app, open **Themes** (page 405) to compare the same report row, input, and Save button across eleven packages and stock Iris. Choose **Use theme** on a card to apply that theme.

The eight packages in the original audit met WCAG AA text contrast on the reference app's pages, except its palette demo page (see
[Known issues](#known-issues)). All of them work on phones and respect the reduced-motion setting. All eleven bundle fonts
that include Arabic. You can install one theme, or install several and let people switch from a menu.

## Requirements

| You need | Details |
|---|---|
| Oracle APEX 26.1 or 26.2 | With Universal Theme 42 and the **Iris** style (or a custom Theme Roller style built on `Iris.less`). New apps on 26.1 or later already use Iris. An older app needs [a theme refresh](docs/GET_STARTED.md#is-my-app-ready). |
| SQLcl, with a saved connection | [How to set it up](docs/GET_STARTED.md#what-you-need). |
| Python 3.10 or newer | Windows, macOS and Linux all work. |

No SQLcl? You can [install a theme by hand](docs/GET_STARTED.md#installing-by-hand) in App Builder.

## Quick start

Download a theme ZIP from the [Releases page](https://github.com/ash2osh/APEX_THEME_FACTORY/releases), extract it,
and open a terminal in the extracted folder.

**On Linux and macOS:**

```bash
./install.sh --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID>            # preview, changes nothing
./install.sh --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID> --apply    # install
```

**In Windows PowerShell:**

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID>            # preview, changes nothing
powershell -ExecutionPolicy Bypass -File .\install.ps1 --connection <CONNECTION> --workspace <WORKSPACE> --app-id <APP_ID> --apply    # install
```

The installer asks you to type the app ID before it changes anything. Add `--apply` only when you are ready to import.

### Common switches

| Switch | What it does |
|---|---|
| `--apply` | Actually import changes (omit to preview a dry run) |
| `--yes` | Skip the typed app-ID confirmation prompt |
| `--default-theme <name\|iris>` | Pick which theme loads by default (`iris` keeps your app's own Iris / `Iris.less` style) |
| `--with-switcher` / `--without-switcher` | Show or hide the navigation-bar **Theme** menu |
| `--background-patterns <on\|off>` | Default state for canvas background patterns |
| `--server-preference` / `--no-server-preference` | Keep signed-in users' choices in APEX (Per User hidden Page 0 item) |
| `--backup-dir <dir>` | Custom folder for pre-install backups (default: `theme-factory-backups/`) |
| `--discard-translations` | Proceed on legacy Application-Based translations (APEXLang import clears them) |

See the [Command & switch reference](docs/CLI_REFERENCE.md) for **every** switch across install, uninstall, restore, `install-all-themes`, `theme.sh`, `build-demo`, `consumer_css_lint.py`, `page_audit.py`, and environment variables. The [Get started guide](docs/GET_STARTED.md) walks through every step.

### Background patterns

All eleven themes include an optional page background. At viewport widths of 640px or less, each theme softens its pattern for forms and reports. Add `--background-patterns off` to a single-theme or all-themes install to start with a plain canvas. Use `on` to enable it again. Omitting the option preserves the installed default.

In the Theme menu, open **Background pattern** and choose **App default**, **On**, or **Off**.

Call `ApexThemePatterns.setEnabled(false)` to hide the pattern immediately, `true` to show it, or `null` to return to the installed default. The choice follows the visitor across pages and themes in this app, including installations without the switcher. Hero artwork is controlled separately.

## Before you install on a live app

The installer previews first, saves a backup of your app's source, and only adds its own files and regions. It also
sets the navigation menu style, and it puts that back when you remove the last theme.

But APEX imports the whole app in one step, so:

- **Every active session of the app ends.** Install in a quiet period.
- **Private saved reports and role assignments stay.**
- **Translations stay, with one exception.** On APEX 26.1, Oracle's APEXLang format doesn't support the older
  Application-Based translations, so those apps need [a manual install](docs/GET_STARTED.md#if-your-app-is-translated).

Try it on a copy of your app first. [Get started](docs/GET_STARTED.md#before-you-install-on-a-shared-or-production-app)
has the details.

## Guides

| I want to… | Read |
|---|---|
| Install a theme in my app | [Get started](docs/GET_STARTED.md) |
| Look up any command or CLI switch | [Command & switch reference](docs/CLI_REFERENCE.md) |
| Remove a theme, or undo an install | [Undo an install](docs/GET_STARTED.md#undo-an-install) |
| Style your app's own CSS to follow themes | [Consumer CSS guide](docs/CONSUMER_CSS.md) |
| Put a live demo of all the themes online | [Put the demo online](docs/PUBLIC_DEMO.md) |
| Build my own theme | [Building and releasing a theme](docs/BUILDING_A_THEME.md) |
| Fix something or add a theme to this project | [Contributing](CONTRIBUTING.md) |
| Report a security problem | [Security](SECURITY.md) |
| See what changed | [Changelog](CHANGELOG.md) |

## Design skills for contributors

This checkout includes three project-local agent skills. Open a new Codex session from the repository and use the
skill names below. They are available to contributors from the checkout and are separate from the APEX theme ZIPs.

| Skill | How to use it here |
|---|---|
| [`brand-theme`](.agents/skills/brand-theme/) (`/brand-theme` / `$brand-theme`) | Interactive brand-discovery chat to create a custom, WCAG AA-verified theme package from domain, tone, RTL needs, and optional logo. |
| [Hallmark](https://github.com/Nutlope/hallmark) (`$hallmark`) | Browse its material references for typography, surface treatments, and accents that suit a theme. |
| [Taste Skill](https://github.com/Leonxlnx/taste-skill) (`$design-taste-frontend`) | Review spacing, alignment, and mobile overflow on existing APEX pages. |
| [Impeccable](https://github.com/pbakaus/impeccable) (`$impeccable`) | Use `critique`, `typeset`, or `polish` to refine an existing APEX surface. |

For an in-place theme revision, start with **Linen** on Theme Lab (page 406) and a full Interactive Report
(page 1402). Use Hallmark to choose a visual direction, Impeccable to critique the hierarchy, and Taste Skill to
review alignment and responsive behavior. Compare the before and after views through the project Firefox daemon. See the
[design-to-APEX workflow](.agents/skills/design-to-apex/SKILL.md) and
[pinned upstream revisions](.agents/README.md#vendored-design-skills).

## How it was tested

| Check | Coverage |
|---|---|
| Every page of the reference app | 123 pages, the original eight themes, APEX 26.1 and 26.2, desktop and phone width: text contrast, layout overflow and console errors, with stock Iris as the control |
| Real installs | The original eight themes on APEX 26.1 and 26.2; the first nine themes through the 26.1→26.2 upgrade test. Upgrade, uninstall and restore on 26.2. All run on Linux |
| Install scripts on Windows and macOS | Run in CI against a simulated SQLcl, not a real database |
| Right-to-left | A 14-page sample in the original eight themes, using the reference app's RTL switch, not a fully translated Arabic app |
| Translated apps | Both APEX translation methods, with the app checked in a French browser. See [the results](docs/GET_STARTED.md#if-your-app-is-translated) |
| Printing | Checked on a dark theme: dark themes print with their background so the text stays readable, which uses a lot of ink |

## Known issues

You only see these if you browse the reference app. They also happen with stock Iris, so they aren't theme defects.

| Where | What happens |
|---|---|
| Palette page 6302 | Palette colours used as text fail AA contrast. Only a change to the palette itself could fix that. |
| Page 3110 | Automated contrast checks flag card titles over images. This is a false alarm, because the check can't see the image. |
| Dialog pages 1111, 1112 and 1912–1922 | Opened by direct URL, they show APEX's dialog-template error. They work when opened from their buttons. |
| Pages using `EBA_UT_*` tables | They show an error until you [install the sample data](docs/PUBLIC_DEMO.md#step-4-install-the-sample-data). |
| Map page 1906 | The map needs internet access for its tiles. |

## License

The themes and tooling are [MIT licensed](LICENSE). Bundled fonts and other third-party material keep their own
terms, listed in [NOTICE.md](NOTICE.md).

The reference app in `applications/ut/` is based on Oracle's Universal Theme Reference sample, which Oracle publishes
under the Universal Permissive License 1.0. Oracle's Universal Theme runtime files aren't in this project: they ship
with APEX. This project isn't affiliated with or endorsed by Oracle.
