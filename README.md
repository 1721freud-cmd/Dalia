<div align="center">

# Dalia

<img src="./assets/icon.png" alt="Dalia" width="112" height="112">

**League of Legends skins, right from champion select.**

<img src="./docs/demo.webp" alt="Dalia demo" width="720">

[Download the full video with sound](https://github.com/1721freud-cmd/Dalia/raw/main/docs/demo.mp4)

</div>

Dalia stays in the system tray, adds its menus to the League client and applies the skin you choose when the game loads. Only you see the skin.

## Features

- **Skins and chromas** from champion select.
- **Appear offline** to your friends, in League and in the Riot Client.
- **Auto-accept matches**, one second after they pop up.
- **Clean client**: no news, no tabs for other games and an uncluttered lobby.
- **Custom background** across the whole client, moving and blurred so menus are easier to read. It can be stopped.
- **Light client** and an option to close the client while you play.

## Download

Get `Dalia.exe` from the [latest release](https://github.com/1721freud-cmd/Dalia/releases/latest). It is a single file with everything it needs: there is nothing to install.

Windows may show an "unknown publisher" warning, because the program is not signed.

## How to use

1. Open `Dalia.exe` (it asks for administrator permission and takes a few seconds) and leave it running while you play.
2. In champion select, hover over the skin you want.
3. The options are in the client's **DALIA** tab, next to **LOL**.

If something goes wrong: right-click the tray icon and choose **Diagnose Dalia startup**. See [docs/troubleshooting.md](docs/troubleshooting.md).

## Build

    python scripts/build_pyinstaller.py

The program is created as a single file, `dist/Dalia.exe`, and as a folder, `dist/Dalia/`.

## Legal

Dalia is based on [Rose](https://github.com/Alban1911/Rose) by Alban and Florent, used under the MIT License.

MIT License: see [LICENSE](LICENSE). Dalia is not endorsed by or affiliated with Riot Games. Riot does not allow custom skins that reproduce its own: use it at your own risk.
