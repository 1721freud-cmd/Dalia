# Contributing to Dalia

Thanks for helping out. Bug reports, translations and pull requests are all welcome. The second half of this page, [Architecture](#architecture), explains how the pieces fit together.

## Reporting bugs

Include your Dalia version, League patch, region and game mode, the message in the **Troubleshooting** panel, and the latest log from **Open Logs Folder**.

## Development setup

You need Windows 10 or 11 and Python 3.11 or newer (CI uses 3.12).

```powershell
cd Dalia
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Dalia needs Pengu Loader built before it can run from source. Building it needs [Visual Studio Build Tools](#build-tools).

```powershell
python scripts/build_pengu_loader.py   # Pengu Loader.exe, from vendor/PenguLoader-1.1.6/
```

Then run Dalia from an **elevated** terminal:

```powershell
python main.py --dev --verbose
```

`--dev` skips the launcher (update check, skin sync) and writes no log files unless you add `--logs`. `--debug` logs even more.

## Building

`scripts/build_pyinstaller.py` is the build entry point: it builds Pengu Loader, then packages Dalia with PyInstaller. Don't run `pyinstaller Dalia.spec` directly.

| Command | Output |
| --- | --- |
| `python scripts/build_pyinstaller.py` | `dist/Dalia/` (add `--skip-pengu-loader` to reuse the current loader build) |
| `python scripts/build_all.py` | The above, plus `installer/Dalia_Setup_<version>.exe` |

### Build tools

- **Visual Studio Build Tools** with:
  - .NET desktop build tools, WPF, and the .NET Framework 4.7.2 targeting pack (Pengu Loader)
- **Inno Setup 6**, only for the installer

## Tests and checks

CI runs all of these on every pull request and every push to `main`. Run the ones for what you touched before opening a pull request.

```powershell
# Python unit tests: test/ and every package's tests/ folder (Windows only)
$suites = @('test') + (Get-ChildItem -Directory | ForEach-Object { Join-Path $_.Name 'tests' } | Where-Object { Test-Path $_ })
foreach ($suite in $suites) { python -m unittest discover -s $suite -t . }

# Python lint: syntax errors and undefined names only
python -m pip install ruff
python -m ruff check . --select E9,F63,F7,F82

# Plugins: syntax check, then the JS regression tests (Node.js 22+)
git ls-files 'Pengu Loader/plugins/*.js' | ForEach-Object { node --check $_ }
node --test "test/*.test.cjs"
```

- Python tests need Windows: several modules call `ctypes.windll` when imported.
- A plugin with a syntax error doesn't fail loudly; it just never loads in the client. Always run `node --check`.
- Put Python tests in the `tests/` folder (with an `__init__.py`) of the package they cover. CI picks up a new package's `tests/` folder by itself.
- `scripts/test_startup_diagnostics.ps1` is a manual check for the diagnostics collector.

CI also lints the workflows in `.github/` (actionlint, zizmor) and reviews dependency changes.

## Pull requests

- Branch off `main`: `fix/chroma-crash`, `feat/skin-preview`, `docs/readme`.
- Write commits as `type(scope): summary`, like the history: `fix(ui): ...`, `feat(mods): ...`.
- Keep one change per pull request, and make sure CI passes.
- Skin package bugs (a broken model, missing sounds) belong in [LeagueSkins](https://github.com/Alban1911/LeagueSkins), not here.

## Writing plugins

Plugins live in `Pengu Loader/plugins/DALIA-<Name>/index.js`. `DALIA-SkinMonitor` hosts the WebSocket connection to Dalia and exposes it as `window.__daliaBridge` once it knows the port. Wait for that object to appear, then use:

| Method | Use |
| --- | --- |
| `send(payload)` | Send a message to Dalia |
| `subscribe(type, cb)` / `unsubscribe(type, cb)` | Receive Dalia's messages of a type |
| `onReady(cb)` | Run once the bridge is connected |
| `onDisconnect(cb)` | Run when an open connection to Dalia closes (not on each failed reconnect), so a plugin waiting for an answer can give up |

Messages from the plugins are routed in `pengu/communication/message_handler.py`.

## Translations

Dalia's menus are translated in `Pengu Loader/plugins/DALIA-I18n/locales/`, one `<language>.json` per language, keyed by the English text. A missing text falls back to English. Both the plugins and the Python side (`utils/core/i18n.py`) read these files. To add a language, copy an existing file and translate the values.

---

# Architecture

How Dalia is put together.

## Overview

```mermaid
flowchart LR
    subgraph Client["League client"]
        Plugins["DALIA-* plugins<br/>(Pengu Loader)"]
    end

    subgraph Dalia["Dalia (Python tray app)"]
        Bridge["Plugin bridge<br/>pengu/"]
        ChampSelect["Champion select<br/>threads/ · lcu/"]
        Injection["Injection<br/>injection/"]
    end

    Plugins <-->|"WebSocket, localhost"| Bridge
    ChampSelect <-->|"LCU API"| Client
    Injection -->|"writes before the game,<br/>restores after"| Game["Game files<br/>(DATA/FINAL/*.wad.client)"]
```

Dalia has two parts:

| Part | Where | Role |
| --- | --- | --- |
| Python backend | repository root | The tray app: follows champion select, decides what to inject, writes the skin into the game's files |
| Client plugins | `Pengu Loader/plugins/` | Dalia's menus inside the League client |

## Python backend

`main.py` starts the **launcher** (`launcher/`), which runs before the app proper:

1. **Update check**: looks for a newer GitHub release, downloads its update package, and hands it to a Windows helper that stages it beside the installation (`<install>.update`) before switching.
2. **Skin sync**: syncs the skin library from the [LeagueSkins](https://github.com/Alban1911/LeagueSkins) manifest, downloading only the files that differ.

The app (`main/`) then requires administrator rights, takes a single-instance lock, puts back the game files a killed or crashed Dalia left patched (after the game, if one runs), indexes the game's files for this game version, starts the tray icon, activates Pengu Loader, and starts its threads. It talks to:

- **the League client** through the LCU API: REST calls, and the client's WebSocket for events. Credentials come from the client's lockfile, or from `LeagueClientUx.exe`'s command line when a regional client leaves it empty (`lcu/core/lockfile.py`). Dalia waits for the lockfile with a folder change notification instead of a timer.
- **the plugins** through a WebSocket server on localhost (`pengu/core/websocket_server.py`), plus an HTTP handler for skin previews and assets. Only loopback origins are accepted (`utils/core/security.py`).
- **the game's files**, which it patches around each game (below).

Dalia's data lives in `%LOCALAPPDATA%\Rose` (`utils/core/paths.py`): the skin library (`skins/`), the custom mods (`mods/`), the injection's kept placements and applied patch (`wadalign/`), state, logs, and the last skin and mods used.

## Client plugins

Dalia activates [Pengu Loader](https://github.com/PenguLoader/PenguLoader) at startup, which loads `core.dll` into the League client and runs the plugins. If the client is already open, Dalia restarts it so the plugins load (during champion select, it waits for the lobby or the end of the game). `utils/integration/startup_verifier.py` checks, read-only, that they did.

Pengu Loader is vendored in `vendor/PenguLoader-1.1.6/` and built with Dalia.

| Plugin | Role |
| --- | --- |
| `DALIA-SkinMonitor` | Reports the hovered skin to Dalia, and hosts the bridge the other plugins use (`window.__daliaBridge`) |
| `DALIA-UI` | Unlocks locked skins in champion select so they can be hovered |
| `DALIA-ChromaWheel` | Chroma picker for any skin |
| `DALIA-FormsWheel` | Form picker (Elementalist Lux, Sahn-Uzal Mordekaiser, Spirit Blossom Morgana, Radiant Sett) |
| `DALIA-RandomSkin` | Random skin pick |
| `DALIA-HistoricMode` | The last skin used on each champion |
| `DALIA-LightClient` | Makes the client lighter while Dalia runs: no transitions or blurred backgrounds, animations paused during games |
| `DALIA-NoNotices` | Hides the client's "Your party is open" notice |
| `DALIA-CleanClient` | Hides the home screen news, offers and video, and the TFT and Classic tabs, and puts one blurred moving background behind every screen, still during games or when its option is off; the lobby has no player banners, challenge tokens or Progress / Invited panel, the friends' groups have no background and the version reads 17FREUD |
| `DALIA-SettingsPanel` | Dalia's settings: the injection threshold, Manage custom mods (adding, deleting and refreshing mods), Patch notes and the Troubleshooting panel |
| `DALIA-I18n` | Translations, in `locales/<language>.json` |

The Python `ui/` package is headless: it keeps chroma, random and historic state for these plugins.

## Injection

Dalia applies a skin or a mod by writing it into the game's own archives on disk, the WADs in `DATA/FINAL`, just before the game starts, and puts the original bytes back when the game closes. Nothing runs inside the game, and nothing else needs to be installed.

**The patch.** `injection/wadalign/` turns packages into one patch of the game's WADs (`build.py`). A package is one of Dalia's skins (a `.fantome` whose champion WAD holds the skin as skin 0) or a custom mod of any kind (`.fantome`, `.zip`, `.modpkg`): a skin, a map, a font, an announcer, interface, effects, sounds (`mods.py` holds their rules). Nothing in an archive's table of contents changes: each changed slot gets new bytes with the slot's exact compressed size, uncompressed size and XXH3_64 checksum, so every archive's header and table of contents stay byte for byte the game's. A file that does not fit its own slot goes into a slot the game leaves unused (in `Global.wad.client`, among the champion's other skins, or lent by another archive the game has open), and the BINs that name it are re-pointed; a texture the game would not take in place is converted (`textures.py`). Several packages share one patch. A part that fits nowhere is left out, and the user is told when the mod is added.

**Kept placements.** Placing a package takes seconds: hundreds of files to fit and BINs to re-point. `plans.py` keeps the result in `%LOCALAPPDATA%\Rose\wadalign\plans` (2 GiB at most, the oldest go first): the bytes the package writes and the slots it takes. A build reuses any kept placement whose slots are free, which takes about a tenth of a second. A package keeps several placements, its own and those made around other packages, so selecting or deselecting a mod places nothing again. A placement stays valid for the game version it was made on, while every slot it writes is the slot it was made on: a small patch of the game that leaves those slots alone changes nothing, and a slot it only moved is found again. A mod without a valid placement **needs a refresh**: it cannot be selected until the user refreshes it (Settings, **Manage custom mods**). Dalia places nothing at startup.

**Writing and restoring.** `patch.py` writes the patch in place. Before the first byte of a game file changes, the original bytes of every slot it touches are on disk in `%LOCALAPPDATA%\Rose\wadalign` (`originals.pack`, filled while the patch is built ahead, and `applied.bin`), and `applied.json` records the patch: its presence marks a patch as applied. Nothing is written unless every slot still holds the game's own bytes. Since a slot keeps its checksum, the original bytes always fit back. A WAD that a game update or a repair replaced holds nothing of Dalia's anymore, and is skipped.

**When.** `injection/core/backend.py` drives it:

- When a mod is added or refreshed, it is placed and the placement kept; a champion's mod is also placed around the mods selected for every game (map, font, announcer...).
- In champion select, each time the selection changes, the patch is built ahead in the background, and nothing is written. Before a build that has to place a package anew, two smaller patches are made ready from kept placements: the skin alone, and the skin with every other mod that fits beside it.
- At the injection threshold, it restores anything left from an earlier game and writes the patch built ahead, in about a tenth of a second. When the selection changed too late to be built, it writes what is ready (the skin first) rather than start a build that would end after the game started. Nothing is written once the game runs.
- When the game process exits, whatever ends it (its end, a crash, Alt+F4), and when Dalia quits, it writes the original bytes back. It waits for the process with an OS wait, not polling.
- At startup, a Dalia that was killed or crashed has its patch restored before anything else touches the game.

One lock serializes everything that writes the game's files. When a restore can't be done (the saved record is lost, or the game's files still hold an old patch), Troubleshooting asks the user to repair the game from the Riot Client.

## A game, step by step

1. **Champion select.** `threads/` follows the gameflow phase and the client's events. `DALIA-SkinMonitor` reports the hovered skin name, and `pengu/processing/` maps it to a skin ID. Chroma and form selections arrive through the same bridge. The custom mods selected in the last game are selected again.
2. **Owned skins are skipped.** If the client lets you select the skin, Dalia doesn't inject anything for it.
3. **Building ahead.** From the start of champion select, the backend builds the patch of the selected mods in the background. Once the champion is locked, `injection/core/` resolves the chosen skin from the library and the patch is built with it, again each time the selection changes.
4. **Injection threshold.** `threads/utilities/loadout_ticker.py` follows the loadout countdown. At the threshold (0.5 seconds before the end by default, 0.35 to 2 in Settings), `threads/handlers/injection_trigger.py` forces the base skin through the LCU and takes the selection, and the backend writes the patch into the game's WADs before the client starts the game. The plugins are told: the Custom mods button and the open wheel are greyed out, and later changes are ignored.
5. **The game** loads the skin and the mods from its own files: nothing runs inside it.
6. **After the game.** Dalia writes the original bytes back the moment the game process exits. If Dalia was closed meanwhile, it does so at its next start.

## Code map

| Path | Content |
| --- | --- |
| `main.py`, `main/` | Entry point, startup, single-instance lock, main loop, shutdown |
| `config.py` | Constants and defaults |
| `launcher/` | Startup sequences (skin sync, game index) |
| `lcu/` | League Client API: lockfile, connection, skin scraping, game mode, Swiftplay |
| `threads/` | Phase, champion, lobby and countdown threads, the injection trigger, and the restore when a game is left |
| `pengu/` | WebSocket and HTTP server for the plugins, message routing, skin name mapping |
| `injection/core/` | Injection manager, injector, and the backend that builds the patch ahead, writes it at the threshold and restores the game's files |
| `injection/wadalign/` | Builds a patch of the game's WADs from skins and mods (`build.py`, `mods.py`), keeps each package's placement (`plans.py`), writes the patch in place and takes it back out (`patch.py`) |
| `injection/mods/` | Custom mod storage, manifests, `.fantome` packing |
| `injection/game/` | Game process detection, and when a game is over |
| `ui/` | Headless chroma, random and historic state for the plugins |
| `state/` | Shared state and the tray status |
| `utils/` | Logging, paths, downloads, tray, Pengu Loader integration, diagnostics, Win32 helpers |
| `Pengu Loader/` | Loader runtime files and the `DALIA-*` plugins |
| `vendor/PenguLoader-1.1.6/` | Vendored Pengu Loader source |
| `assets/` | Icons, fonts, form button art, the diagnostics collector |
| `scripts/` | Build scripts and manual PowerShell checks |
| `installer.iss`, `Dalia.spec` | Inno Setup installer and PyInstaller spec |
| `test/`, `*/tests/` | Cross-package and JS tests, and each package's unit tests |
