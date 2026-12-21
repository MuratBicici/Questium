# Third-party software in the released files

| Software | Licence | Source |
|---|---|---|
| Qt 6 and PySide6 / Shiboken6 | LGPL-3.0-only | https://code.qt.io |
| Python | PSF-2.0 | https://www.python.org |
| PyWinRT (the `winrt` packages) | MIT | https://github.com/pywinrt/pywinrt |
| comtypes | MIT | https://github.com/enthought/comtypes |
| PyInstaller bootloader | GPL-2.0-or-later with an exception that allows any licence for the packed program | https://github.com/pyinstaller/pyinstaller |

Qt and PySide6 are unmodified and are stored as separate files in the program folder, where they can be replaced with other compatible versions.

## Emoji names

`src/questium/emoji.json` holds the emoji with their Turkish names and their English and Turkish keywords, taken from the
Unicode Common Locale Data Repository (CLDR), https://cldr.unicode.org, under the Unicode License v3:
https://www.unicode.org/license.txt. English titles are made from the character names in Python's own `unicodedata`.

## Methods adapted from YASB

How Windows is asked follows YASB (Yet Another Status Bar), https://github.com/amnweb/yasb, as the author's own gallery for
YASB adapted it: the files come from Windows' file index through `Search.CollatorDSO` (`SystemIndex`), the apps from the
shell's `AppsFolder`, their icons and the files' thumbnails from `IShellItemImageFactory`, how often programs were started from
the `UserAssist` key, and the clipboard history from `Windows.ApplicationModel.DataTransfer.Clipboard`.
The code in `src/questium/system.py` and `src/questium/search.py` is our own; no YASB file was copied.
YASB's licence:

```
MIT License

Copyright (c) 2024 amnweb

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

----

Original project:

Copyright (c) 2021 denBot

(The same MIT licence text as above.)
```
