# Questium

One search box for Windows. Part of the ium family; runs on its own or inside Corium.

- **Apps** from the Start menu's app list, with their icons. Ctrl+Enter starts one as administrator.
- **Files and folders** from Windows' own file index (when the index is off, the user's own folders are looked through for a moment).
  Ctrl+Enter shows the file in its folder. Program libraries (`site-packages`, `node_modules` and the like) are left out.
- **Open windows**: choosing one brings it to the front.
- **Windows settings** pages and a few commands: lock, sleep, restart, shut down (these three want a second Enter), empty the Recycle Bin.
- **Sums and unit conversion**: `12*3,5`, `%18 200`, `200 + %18`, `5 km kaç mil`, `100 f to c`. Enter copies the result. Only numbers and known functions are evaluated.
- **The web**: an address opens it; `g`, `yt`, `gh`, `w`, `r`, `mal`, `çev`, `harita` followed by words search those sites; anything else can be searched with Google.
- **Emoji** (the Emoji tab, or `:` in front of the words) and **the clipboard history** (the Clipboard tab): Enter pastes into the window
  that was in front, Ctrl+Enter only copies.
- **Other ium modules** are found by name and opened, inside Corium when Corium runs them. With Kalendium in the same Corium,
  `sayaç 10 dk` / `timer 90 s` starts its timer; with Nuntium, "do not disturb" / "rahatsız etme" switches it.
- With nothing typed, the things you open most are shown. On the first day Windows' own count of how often programs were started fills it in.

Tab and Shift+Tab switch between the tabs; the arrow keys, Enter and Escape do the rest.
Nothing leaves the computer except what the web rows open in the browser.

Open it with Alt+Space, from its tray icon, or with `questium --show`.

## Installing it

Windows 10 (1809) or later, 64-bit. With [Corium](https://github.com/MuratBicici/Corium), add Questium from Corium's list; that is the smallest download.
On its own: download `Questium-<version>-setup.exe` from the latest release and open it; no administrator rights are needed.
The files are not signed, so Windows may say that it does not know the publisher. The portable zip runs from any folder and keeps its data there.

## Settings and updates

Whether files and the clipboard are searched, and the search engine. Alone, the settings also hold the shortcut, the language, the look of the ium family (dark or light, the wallpaper's colours or your
own) and the updates; inside Corium those last two are in Corium's settings.

An installed Questium looks once a day on GitHub for a new version and changes over while its window is closed. The settings can turn that into a question, or off.
It is a plain download: nothing about you or your computer is sent. Run from source, it looks for nothing.

## Development

    py -3.12 -m venv .venv
    .venv\Scripts\pip install -e ..\iumkit -e .[dev]
    .venv\Scripts\python -m questium --show
    .venv\Scripts\python -m pytest -q
    .venv\Scripts\pyinstaller --noconfirm packaging\questium.spec

The tests use a made-up Windows: they open nothing, read no files and paste nowhere.

MIT licence. See THIRD_PARTY.md for the software in the released files, the emoji names and the methods adapted from YASB.
