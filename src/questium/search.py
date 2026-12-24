"""The search itself. What answers at once (apps, settings, commands, windows, sums, emoji, modules) is found on Qt's
thread; files and the clipboard history come from a worker thread and are added when they arrive."""

import hashlib
import json
import logging
import os
import queue
import re
import sys
import threading
import time
import unicodedata
from pathlib import Path
from typing import ClassVar

from iumkit import registry
from PySide6.QtCore import Property, QAbstractListModel, QBuffer, QByteArray, QModelIndex, QObject, QRect, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

from . import calc, catalog
from .match import fold, score

log = logging.getLogger("questium")
MODES = ("all", "apps", "files", "windows", "clipboard", "emoji")
PICTURE_FILES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic"}
OWN_ICONS = {".exe", ".lnk", ".ico", ".url", ".appref-ms"}
APPS_AGE = 300  # seconds before the app list is read again, at the next opening
MOST = {"all": 40, "files": 120, "emoji": 150}
EMOJI = Path(__file__).resolve().parent / "emoji.json"


class Rows(QAbstractListModel):
    """The results. Rows are moved, changed and taken out one by one, so the list animates instead of being rebuilt."""

    ROLES = ("key", "kind", "title", "subtitle", "icon", "glyph", "emoji", "hint")

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict] = []

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + i: QByteArray(role.encode()) for i, role in enumerate(self.ROLES)}

    def rowCount(self, parent=QModelIndex()):  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        number = role - Qt.ItemDataRole.UserRole
        return self.rows[index.row()].get(self.ROLES[number], "") if 0 <= number < len(self.ROLES) else None

    def apply(self, rows: list[dict]) -> None:
        wanted = {r["key"] for r in rows}
        for i in reversed(range(len(self.rows))):
            if self.rows[i]["key"] not in wanted:
                self.beginRemoveRows(QModelIndex(), i, i)
                del self.rows[i]
                self.endRemoveRows()
        for i, row in enumerate(rows):
            at = next((j for j in range(i, len(self.rows)) if self.rows[j]["key"] == row["key"]), -1)
            if at < 0:
                self.beginInsertRows(QModelIndex(), i, i)
                self.rows.insert(i, row)
                self.endInsertRows()
                continue
            if at != i:
                self.beginMoveRows(QModelIndex(), at, at, QModelIndex(), i)
                self.rows.insert(i, self.rows.pop(at))
                self.endMoveRows()
            if self.rows[i] != row:
                self.rows[i] = row
                self.dataChanged.emit(self.index(i), self.index(i))

    def replace(self, rows: list[dict]) -> None:
        """The answer to another question: every place shows its new row at once. Moving the rows that happen to be in both would send
        them flying across the list at every key pressed."""
        both = min(len(rows), len(self.rows))
        if len(self.rows) > both:
            self.beginRemoveRows(QModelIndex(), both, len(self.rows) - 1)
            del self.rows[both:]
            self.endRemoveRows()
        for i in range(both):
            if self.rows[i] != rows[i]:
                self.rows[i] = rows[i]
                self.dataChanged.emit(self.index(i), self.index(i))
        if len(rows) > both:
            self.beginInsertRows(QModelIndex(), both, len(rows) - 1)
            self.rows.extend(rows[both:])
            self.endInsertRows()

    def find(self, key: str) -> int:
        return next((i for i, r in enumerate(self.rows) if r["key"] == key), -1)


class Pictures:
    """Icons, thumbnails and emoji, saved as PNG once, made on a thread of their own (the shell wants a single-threaded one)."""

    def __init__(self, folder: Path, make, done, newest_first: bool = True) -> None:
        self.folder, self.make, self.done = folder, make, done  # make(source, icon only) -> PNG bytes; done(picture key, file url), on this thread
        self.newest_first = newest_first  # apps and files: what was asked last is on screen; emoji: the grid fills from the top
        self._wanted: list[tuple[str, str, bool]] = []
        self._asked: set[str] = set()
        self._wake = threading.Event()
        self._stopped = False
        self._thread: threading.Thread | None = None

    def path(self, key: str) -> Path:
        return self.folder / (hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + ".png")

    def url(self, key: str, source: str, icon_only: bool = True) -> str:
        """The picture's address if it is there; otherwise it is made and done() says when."""
        if not key:
            return ""
        path = self.path(key)
        if path.is_file():
            return path.as_uri()
        if key not in self._asked:
            self._asked.add(key)
            self._wanted.append((key, source, icon_only))
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name="Questium pictures")
                self._thread.start()
            self._wake.set()
        return ""

    def stop(self) -> None:
        self._stopped = True
        self._wake.set()

    def _run(self) -> None:
        from .system import com

        if sys.platform == "win32":
            com(sta=True)
        self.folder.mkdir(parents=True, exist_ok=True)
        while not self._stopped:
            self._wake.wait()
            self._wake.clear()
            while self._wanted and not self._stopped:
                key, source, icon_only = self._wanted.pop() if self.newest_first else self._wanted.pop(0)
                try:
                    data = self.make(source, icon_only)
                except OSError as error:
                    log.debug("No picture for %s: %s", source, error)
                    data = None
                if data:
                    path = self.path(key)
                    path.write_bytes(data)
                    self.done(key, path.as_uri())


def render_emoji(char: str, size: int = 64) -> bytes:
    """An emoji as a PNG. Windows takes a few milliseconds to draw a colour emoji the first time; done here, on a worker
    thread, the grid only shows finished pictures and never waits for them."""
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    font = QFont("Segoe UI Emoji")
    font.setPixelSize(round(size * 0.78))
    painter.setFont(font)
    painter.drawText(QRect(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, char)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def _emoji_title(char: str) -> str:
    letters = [c for c in char if c not in "️‍" and not 0x1F3FB <= ord(c) <= 0x1F3FF]
    if letters and all(0x1F1E6 <= ord(c) <= 0x1F1FF for c in letters):
        return "Flag: " + "".join(chr(ord(c) - 0x1F1E6 + 65) for c in letters)
    try:
        return " ".join(unicodedata.name(c) for c in letters[:2]).capitalize()
    except ValueError:
        return ""


def load_emoji(path: Path, language: str) -> list[tuple[str, str, str, str]]:
    """(emoji, title, folded title, folded words to find it by). The list has Turkish names and both languages' words (Unicode CLDR)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    found = []
    for char, name_tr, words in data:
        title = name_tr if language == "tr" else (_emoji_title(char) or name_tr)
        found.append((char, title, fold(title), fold(f"{name_tr}, {words}")))
    return found


def module_command(entry: dict) -> list[str]:
    """How a registered module is started on its own: a packaged one is its .exe, one from source is `python -m id`."""
    exe = entry["executable"]
    return [exe] if not Path(exe).stem.lower().startswith("python") else [exe, "-m", entry["id"]]


class Search(QObject):
    """What the window talks to: ask(), run(), the rows, the frequent items."""

    rowsChanged = Signal()
    frequentChanged = Signal()
    stateChanged = Signal()
    listed = Signal()       # the rows changed after a search: the window keeps or resets the selection
    closing = Signal()      # something ran: the window closes
    _came = Signal(str, int, object)  # from the worker: what, for which search, the result
    _picture_came = Signal(str, str)

    def __init__(self, i18n, folder: Path, backend=None, neighbour=None, own_id: str = "questium", modules=registry.installed,
                 option=lambda key: {"files": True, "clips": True, "engine": "google"}[key]) -> None:
        super().__init__()
        if backend is None:
            from .system import Backend

            backend = Backend()
        self.i18n, self.folder, self.backend, self.own_id = i18n, folder, backend, own_id
        self._neighbour = neighbour or (lambda _id: None)
        self._modules, self._option = modules, option
        self.model = Rows()
        self._pictures = Pictures(folder / "pictures", backend.picture, lambda key, url: self._picture_came.emit(key, url))
        self._emoji_pictures = Pictures(folder / "emoji", lambda char, _icon_only: render_emoji(char), lambda key, url: self._picture_came.emit(key, url),
                                        newest_first=False)
        self._picture_came.connect(self._take_picture)
        self._came.connect(self._arrived)
        self._usage_path = folder / "usage.json"
        try:
            self._usage: dict[str, dict] = json.loads(self._usage_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._usage = {}
        self._seed: dict[str, int] = {}
        self._apps: list[tuple[str, str, str]] = []  # (name, app id, folded name)
        self._apps_at = 0.0
        self._windows: list[tuple[int, str, str]] = []
        self._emoji: list[tuple[str, str, str, str]] | None = None
        self._clips: list[str] | None = None
        self._clip_status = 0
        self._frequent: list[dict] = []
        self._text, self._mode, self._generation = "", "all", 0
        self._instant: list[dict] = []
        self._files: list[dict] = []
        self._pics: dict[str, str] = {}  # row key -> picture key
        self._busy = False
        self._message = ""
        self._confirm = ""
        self._run_first = None  # an Enter that came before the files: (second,)
        self._paste_to = 0
        self._previous = 0
        self._jobs: queue.Queue = queue.Queue()
        self._stopped = False
        self._worker = threading.Thread(target=self._work, daemon=True, name="Questium search")
        self._worker.start()
        self._jobs.put(("apps", 0, None))
        self._jobs.put(("emoji", 0, None))  # the list, and the pictures of its first page, before the tab is first opened

    # --- for the window ---
    @Property(QObject, constant=True)
    def rows(self):
        return self.model

    @Property("QVariantList", notify=frequentChanged)
    def frequent(self):
        return self._frequent

    @Property("QVariantList", constant=True)
    def engines(self):
        return [{"id": key, "name": catalog.WEB[shortcut][0]} for key, shortcut in catalog.ENGINES.items()]

    @Property(bool, notify=stateChanged)
    def busy(self):
        return self._busy

    @Property(str, notify=stateChanged)
    def message(self):
        return self._message

    @Property(str, notify=stateChanged)
    def confirm(self):
        return self._confirm

    def opening(self) -> None:
        """The window is about to show: remember where to paste, look at the windows, read the apps again if they are old."""
        windows = getattr(self.backend, "windows", None)
        self._previous = windows.front() if windows else 0
        self._windows = windows.open_windows() if windows else []
        self._clips = None
        self._text, self._mode, self._confirm, self._run_first = "", "all", "", None
        self.model.apply([])
        self._make_frequent()
        if time.monotonic() - self._apps_at > APPS_AGE and self._apps_at:
            self._jobs.put(("apps", 0, None))

    @Slot(str, str)
    def ask(self, text: str, mode: str) -> None:
        self._generation += 1
        self._text, self._mode = text, mode if mode in MODES else "all"
        self._confirm, self._run_first = "", None
        self._files = []
        typed = text.strip()
        wants_files = self._mode in ("all", "files") and self._option("files") and len(typed) >= 2 and not typed.startswith(":") and not calc.calculate(typed)
        if wants_files:
            self._jobs.put(("files", self._generation, typed))
        if self._mode == "clipboard" and self._option("clips") and self._clips is None:
            self._jobs.put(("clips", self._generation, None))
            wants_files = True
        self._busy = wants_files
        self._instant = self._find(typed)
        self._show(asked=True)

    @Slot(result=bool)
    def waitForFirst(self) -> bool:
        """Enter pressed while the files are still coming and nothing is listed yet: run the first one when it comes."""
        if self._busy and not self.model.rows:
            self._run_first = (False,)
            return True
        return False

    @Slot(str, result=int)
    def place(self, key: str) -> int:
        return self.model.find(key) if key else 0

    @Slot(str, bool)
    def run(self, key: str, second: bool = False) -> None:
        kind, _, rest = key.partition(":")
        if key in catalog.CONFIRM and self._confirm != key:
            self._confirm = key
            self.stateChanged.emit()
            return
        self._confirm = ""
        if kind in ("app", "file", "folder", "setting", "module"):
            self._used(key)
        done = True
        if kind == "app":
            self.backend.open("shell:AppsFolder\\" + rest, admin=second)
        elif kind in ("file", "folder"):
            self.backend.show_in_folder(rest) if second else self.backend.open(rest)
        elif kind == "window":
            self.backend.windows.bring(int(rest))
        elif kind in ("setting", "command"):
            done = self._catalog_action(key)
        elif kind == "module":
            self._open_module(rest)
        elif kind in ("sum", "convert"):
            QGuiApplication.clipboard().setText(rest)
        elif kind == "web":
            self.backend.open(rest)
        elif kind in ("emoji", "clip"):
            text = rest if kind == "emoji" else (self._clips or [""])[int(rest)] if rest.isdigit() and int(rest) < len(self._clips or []) else ""
            QGuiApplication.clipboard().setText(text)
            self._paste_to = 0 if second else self._previous
        elif kind == "timer":
            planner = getattr(self._neighbour("kalendium"), "planner", None)
            if planner is not None:
                planner.setTimer(float(rest))
                planner.toggleTimer()
        elif kind == "quiet":
            inbox = getattr(self._neighbour("nuntium"), "inbox", None)
            if inbox is not None:
                inbox.setQuiet(not inbox.quiet)
        elif kind == "media":
            self._media(rest)
        elif kind == "volume":
            self._volume(rest)
        elif kind == "quick":
            self._quick(rest)
        else:
            done = False
        if done:
            self.closing.emit()

    def closed(self) -> None:
        """The window has gone: now the previous window can take the paste."""
        target, self._paste_to = self._paste_to, 0
        windows = getattr(self.backend, "windows", None)
        if target and windows:
            windows.bring(target)
            QTimer.singleShot(120, lambda: windows.paste(target))

    def stop(self) -> None:
        self._stopped = True
        self._pictures.stop()
        self._emoji_pictures.stop()
        self._jobs.put(("stop", 0, None))

    # --- finding ---
    def _language(self) -> str:
        return "tr" if self.i18n.language == "tr" else "en"

    def _find(self, typed: str) -> list[dict]:
        mode, language = self._mode, self._language()
        if mode == "emoji" or (mode == "all" and typed.startswith(":")):
            return self._find_emoji(typed.lstrip(":").strip())
        if mode == "clipboard":
            return self._find_clips(typed)
        if not typed:
            return [self._window_row(w) for w in self._windows[:MOST["all"]]] if mode == "windows" else []
        q = fold(typed)
        rows: list[tuple[float, dict]] = []
        loose: list[tuple[float, float, object]] = []  # (match, weight, how to make the row): rows are made only for those kept
        if mode in ("all", "apps"):
            for name, app, folded in self._apps:
                s = score(q, folded)
                if s:
                    loose.append((s, self._weight(f"app:{app}"), lambda n=name, a=app: self._app_row(n, a)))
        if mode in ("all", "windows"):
            for window in self._windows:
                s = max(score(q, fold(window[1])), score(q, fold(Path(window[2]).stem)) * 0.9) * (0.8 if mode == "all" else 1)
                if s:
                    loose.append((s, 0.0, lambda w=window: self._window_row(w)))
        # letters scattered through a name ("code" in "Sound Recorder") count only while nothing matches better
        good = any(s >= 55 for s, _w, _m in loose)
        rows += [(s + w, make()) for s, w, make in loose if s >= 45 or not good]
        if mode == "all":
            rows += self._find_catalog(q, language)
        rows.sort(key=lambda r: -r[0])
        found = [r for _, r in rows[:MOST["all"]]]
        if mode == "all":
            sums = self._find_sums(typed, language)
            found = sums + found + ([] if sums else self._find_web(typed, language))
        return found

    def _find_sums(self, typed: str, language: str) -> list[dict]:
        found = []
        sum_ = calc.calculate(typed, language)
        if sum_:
            found.append({"key": f"sum:{sum_[1]}", "kind": "sum", "title": sum_[1], "subtitle": sum_[0] + " =", "glyph": "calc", "hint": "copy"})
        converted = calc.convert(typed, language)
        if converted:
            found.append({"key": f"convert:{converted[1]}", "kind": "convert", "title": converted[1], "subtitle": converted[0] + " =", "glyph": "convert", "hint": "copy"})
        return found

    def _find_catalog(self, q: str, language: str) -> list[tuple[float, dict]]:
        found = []
        for key, names, glyph, words, _action in (*catalog.SETTINGS, *catalog.COMMANDS):
            title, subtitle = names[language]
            s = max(score(q, fold(title)), score(q, fold(names["en"][0])) * 0.95)
            folded = fold(words)
            s = max(s, score(q, folded) * 0.85, max(score(q, w) for w in folded.split()) * 0.85)
            if s >= 60:  # a word that starts so, not letters inside one: "spot" is not "hotspot"
                found.append((s * 0.95 + self._weight(key), {"key": key, "kind": key.partition(":")[0], "title": title, "subtitle": subtitle, "glyph": glyph,
                                                            "hint": "run" if key.startswith("command:") else "open"}))
        for entry in self._modules():
            if entry["id"] == self.own_id:
                continue
            s = score(q, fold(entry["name"]))
            if s:
                key = f"module:{entry['id']}"
                found.append((s + self._weight(key), {"key": key, "kind": "module", "title": entry["name"], "subtitle": "ium", "glyph": "module", "hint": "open"}))
        if self._neighbour("kalendium") is not None:
            m = re.fullmatch(r"(?:sayac|timer|zamanlayici)\s+(\d+(?:[.,]\d+)?)\s*(sn|saniye|s|sec|dk|dakika|m|min|sa|saat|h)?", q)  # q is folded
            if m:
                amount = float(m[1].replace(",", "."))
                unit = m[2] or "dk"
                seconds = amount * (1 if unit in ("sn", "saniye", "s", "sec") else 3600 if unit in ("sa", "saat", "h") else 60)
                found.append((200, {"key": f"timer:{seconds:g}", "kind": "timer", "title": self.i18n.text("timer_for", time=self._duration(seconds)),
                                    "subtitle": "Kalendium", "glyph": "timer", "hint": "start"}))
        inbox = getattr(self._neighbour("nuntium"), "inbox", None)
        if inbox is not None:
            s = max(score(q, fold(w)) for w in ("rahatsız etme", "do not disturb", "dnd", "sessiz", "quiet", "odak", "focus"))
            if s >= 50:
                found.append((s + 5, {"key": "quiet:toggle", "kind": "quiet", "title": self.i18n.text("quiet_off" if inbox.quiet else "quiet_on"),
                                      "subtitle": "Nuntium", "glyph": "moon", "hint": "run"}))
        found.extend(self._find_media(q))
        found.extend(self._find_volume(q))
        found.extend(self._find_quick(q))
        return found

    # the sound: Sonium sets it when it is in the same Corium; without it only the mute key can be sent
    MUTE_WORDS = ("sessiz", "sessize al", "sesi kapat", "ses kapat", "mute", "sound off")
    UNMUTE_WORDS = ("sesi aç", "ses aç", "unmute", "sound on")

    def _mixer(self):
        return getattr(self._neighbour("sonium"), "mixer", None)

    def _find_volume(self, q: str) -> list[tuple[float, dict]]:
        found, mixer = [], self._mixer()
        now = self.i18n.text("volume_now", n=mixer.volume()) if mixer is not None and mixer.volume() >= 0 else ""
        subtitle = " · ".join(x for x in ("Sonium" if mixer is not None else "Windows", now) if x)
        m = re.fullmatch(r"(?:ses|sesi|volume|vol)\s*%?\s*(\d{1,3})\s*%?", q)  # q is folded
        if m and mixer is not None and int(m[1]) <= 100:
            found.append((200, {"key": f"volume:set:{int(m[1])}", "kind": "volume", "title": self.i18n.text("volume_to", n=int(m[1])),
                                "subtitle": subtitle, "glyph": "sound", "hint": "run"}))
        off, on = (max(score(q, fold(w)) for w in words) for words in (self.MUTE_WORDS, self.UNMUTE_WORDS))
        if mixer is not None and not mixer.muted() and on > off:
            on = 0  # "sesi aç" while the sound is on: nothing to do, and "Mute" would be the opposite of what was asked
        s = max(off, on)
        if s >= 60 and len(q) >= 3:
            title = "mute_toggle" if mixer is None else "unmute" if mixer.muted() else "mute"
            found.append((s + 4, {"key": "volume:mute", "kind": "volume", "title": self.i18n.text(title), "subtitle": subtitle,
                                  "glyph": "mute" if mixer is None or not mixer.muted() else "sound", "hint": "run"}))
        return found

    def _volume(self, what: str) -> None:
        mixer = self._mixer()
        if what == "mute":
            if mixer is None:
                self.backend.media_key(0xAD)  # VK_VOLUME_MUTE
            else:
                mixer.setMuted("master", not mixer.muted())
        elif what.startswith("set:") and mixer is not None:
            mixer.setVolume("master", int(what[4:]))
            if mixer.muted():
                mixer.setMuted("master", False)

    # quick settings: Gubernium turns them when it is in the same Corium
    QUICK_WORDS: ClassVar[dict] = {"wifi": ("wifi", "wi-fi", "kablosuz ağ", "wireless"), "bt": ("bluetooth",),
                                   "dark": ("koyu mod", "koyu tema", "karanlık mod", "açık mod", "açık tema", "dark mode", "light mode", "dark theme")}

    def _gubernium(self):
        return self._neighbour("gubernium")

    def _find_quick(self, q: str) -> list[tuple[float, dict]]:
        found, gubernium = [], self._gubernium()
        if gubernium is None:
            return found
        m = re.fullmatch(r"(?:parlaklik|brightness|isik)\s*%?\s*(\d{1,3})\s*%?", q)  # q is folded
        if m and int(m[1]) <= 100:
            found.append((200, {"key": f"quick:brightness:{int(m[1])}", "kind": "quick", "title": self.i18n.text("brightness_to", n=int(m[1])),
                                "subtitle": "Gubernium", "glyph": "brightness", "hint": "run"}))
        for what, words in self.QUICK_WORDS.items():
            s = max(score(q, fold(w)) for w in words)
            if s < 60 or len(q) < 2:
                continue
            if what == "dark":
                title, glyph = ("light_on" if gubernium.dark() else "dark_on"), "moon"
            else:
                radio = gubernium.radio(what)
                if not radio.get("has"):
                    continue
                title, glyph = f"{what}_{'off' if radio.get('on') else 'on'}", "wifi" if what == "wifi" else "bluetooth"
            found.append((s + 4, {"key": f"quick:{what}", "kind": "quick", "title": self.i18n.text(title), "subtitle": "Gubernium", "glyph": glyph, "hint": "run"}))
        return found

    def _quick(self, what: str) -> None:
        gubernium = self._gubernium()
        if gubernium is None:
            return
        if what.startswith("brightness:"):
            gubernium.set_brightness(int(what.partition(":")[2]))
        elif what == "dark":
            gubernium.set_dark(not gubernium.dark())
        elif what in ("wifi", "bt"):
            gubernium.turn_radio(what, not gubernium.radio(what).get("on"))

    # what plays: Melodium steers it when it is in the same Corium, otherwise Windows' media keys do
    MEDIA_WORDS: ClassVar[dict] = {"play": ("oynat", "çal", "devam et", "play", "resume"), "pause": ("duraklat", "durdur", "pause"),
                                   "next": ("sonraki", "sonraki şarkı", "atla", "next", "skip"), "previous": ("önceki", "önceki şarkı", "previous", "prev")}
    MEDIA_KEYS: ClassVar[dict] = {"play": 0xB3, "pause": 0xB3, "next": 0xB0, "previous": 0xB1}  # VK_MEDIA_PLAY_PAUSE, _NEXT_TRACK, _PREV_TRACK

    def _player(self):
        return getattr(self._neighbour("melodium"), "player", None)

    def _find_media(self, q: str) -> list[tuple[float, dict]]:
        found, player = [], self._player()
        state = player.state if player is not None else {}
        song = " · ".join(x for x in (state.get("title"), state.get("artist")) if x) if state else ""
        for what, words in self.MEDIA_WORDS.items():
            s = max(score(q, fold(w)) for w in words)
            if s < 60 or (len(q) < 3 and s < 100):  # "o", "s" are too little for a command that acts at once
                continue
            if state and what in ("play", "pause") and bool(state.get("playing")) == (what == "play"):
                s -= 25  # already so: the other one comes first
            found.append((s + 4, {"key": f"media:{what}", "kind": "media", "title": self.i18n.text(f"media_{what}"),
                                  "subtitle": song or ("Melodium" if player is not None else self.i18n.text("media")), "glyph": what, "hint": "run"}))
        return found

    def _media(self, what: str) -> None:
        player = self._player()
        if player is None:
            if what in self.MEDIA_KEYS:
                self.backend.media_key(self.MEDIA_KEYS[what])
            return
        playing = bool(player.state.get("playing"))
        if what == "next":
            player.next()
        elif what == "previous":
            player.previous()
        elif (what == "play") != playing:  # play when paused, pause when playing; never the other way round
            player.toggle()

    def _duration(self, seconds: float) -> str:
        if seconds >= 3600 and not seconds % 3600:
            return self.i18n.text("hours", n=f"{seconds / 3600:g}")
        if seconds >= 60 and not seconds % 60:
            return self.i18n.text("minutes", n=f"{seconds / 60:g}")
        return self.i18n.text("seconds", n=f"{seconds:g}")

    def _find_web(self, typed: str, language: str) -> list[dict]:
        found = []
        shortcut, _, words = typed.partition(" ")
        if shortcut.lower() in catalog.WEB and words.strip():
            name = catalog.WEB[shortcut.lower()][0]
            url = catalog.web_address(shortcut.lower(), words.strip(), language)
            found.append({"key": f"web:{url}", "kind": "web", "title": words.strip(), "subtitle": self.i18n.text("search_on", site=name), "glyph": "globe", "hint": "search"})
        elif re.fullmatch(r"(https?://)?[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?", typed) and not re.fullmatch(r"[\d.,]+", typed):
            url = typed if typed.startswith("http") else "https://" + typed
            found.append({"key": f"web:{url}", "kind": "web", "title": typed, "subtitle": self.i18n.text("open_site"), "glyph": "globe", "hint": "open"})
        if not found:
            engine = catalog.ENGINES.get(self._option("engine"), "g")
            url = catalog.web_address(engine, typed, language)
            found.append({"key": f"web:{url}", "kind": "web", "title": typed, "subtitle": self.i18n.text("search_on", site=catalog.WEB[engine][0]), "glyph": "globe", "hint": "search"})
        return found

    def _find_emoji(self, typed: str) -> list[dict]:
        if self._emoji is None:
            self._emoji = load_emoji(EMOJI, self._language())
        q = fold(typed)
        if not q:
            picked = [(0, e) for e in self._emoji[:MOST["emoji"]]]
        else:
            picked = sorted(((max(score(q, e[2]), score(q, e[3]) * 0.9), e) for e in self._emoji), key=lambda p: -p[0])
            close = [p for p in picked if p[0] >= 55]  # letters scattered through a long list of words are rarely meant
            picked = (close or [p for p in picked if p[0]])[:MOST["emoji"]]
        return [self._emoji_row(char, title) for _, (char, title, *_rest) in picked]

    def _emoji_row(self, char: str, title: str) -> dict:
        key = f"emoji:{char}"
        self._pics[key] = f"emoji|{char}"
        return {"key": key, "kind": "emoji", "title": title, "emoji": char, "hint": "paste", "icon": self._emoji_pictures.url(f"emoji|{char}", char)}

    def _find_clips(self, typed: str) -> list[dict]:
        if self._clips is None:
            return []
        q = fold(typed)
        found = []
        for number, text in enumerate(self._clips):
            if q and q not in fold(text):
                continue
            line = " ".join(text.split())
            found.append({"key": f"clip:{number}", "kind": "clip", "title": line[:200], "subtitle": self.i18n.text("characters", n=len(text)) if len(line) > 90 else "",
                          "glyph": "clipboard", "hint": "paste"})
        return found

    def _app_row(self, name: str, app: str) -> dict:
        key = f"app:{app}"
        return self._pictured({"key": key, "kind": "app", "title": name, "subtitle": "", "glyph": "app", "hint": "open"}, f"app|{app}", "shell:AppsFolder\\" + app)

    def _window_row(self, window: tuple[int, str, str]) -> dict:
        hwnd, title, exe = window
        name = Path(exe).stem if exe else ""
        return self._pictured({"key": f"window:{hwnd}", "kind": "window", "title": title, "subtitle": name, "glyph": "window", "hint": "switch"}, f"exe|{exe}" if exe else "", exe)

    def _file_row(self, path: str, folder: bool) -> dict:
        p = Path(path)
        kind = "folder" if folder else "file"
        row = {"key": f"{kind}:{path}", "kind": kind, "title": p.name or path, "subtitle": str(p.parent), "glyph": kind, "hint": "open"}
        suffix = p.suffix.lower()
        if folder:
            return self._pictured(row, "folder", path)
        if suffix in PICTURE_FILES:
            try:
                stamp = int(os.stat(path).st_mtime)
            except OSError:
                return row
            return self._pictured(row, f"thumb|{path}|{stamp}", path, icon_only=False)
        return self._pictured(row, f"file|{path}" if suffix in OWN_ICONS or not suffix else f"type|{suffix}", path)

    def _pictured(self, row: dict, picture: str, source: str, icon_only: bool = True) -> dict:
        if picture and source:
            self._pics[row["key"]] = picture
            row["icon"] = self._pictures.url(picture, source, icon_only)
        return row

    def _take_picture(self, picture: str, url: str) -> None:
        for i, row in enumerate(self.model.rows):
            if self._pics.get(row["key"]) == picture and row.get("icon") != url:
                row = self.model.rows[i] = {**row, "icon": url}
                self.model.dataChanged.emit(self.model.index(i), self.model.index(i))
        for rows in (self._instant, self._files):
            for row in rows:
                if self._pics.get(row["key"]) == picture:
                    row["icon"] = url
        if any(self._pics.get(f["key"]) == picture for f in self._frequent):
            self._make_frequent()

    def _show(self, asked: bool = False) -> None:
        rows = self._instant
        if self._files:
            seen = {r["key"] for r in rows}
            files = [f for f in self._files if f["key"] not in seen]
            if self._mode == "all":
                engine = catalog.WEB[catalog.ENGINES.get(self._option("engine"), "g")][0]
                web = [r for r in rows if r["kind"] == "web" and r["subtitle"] == self.i18n.text("search_on", site=engine)]
                rest = [r for r in rows if r not in web]
                rows = rest + files[:8] + web
            else:
                rows = files
        (self.model.replace if asked else self.model.apply)(rows)
        message = ""
        if not rows and not self._busy:
            if self._mode == "clipboard" and self._clip_status:
                message = self.i18n.text("clipboard_off" if self._clip_status == 2 else "clipboard_denied")
            elif self._text.strip() or self._mode in ("clipboard", "windows"):
                message = self.i18n.text("nothing")
            elif self._mode in ("apps", "files"):
                message = self.i18n.text("start_typing")
        if message != self._message:
            self._message = message
        self.stateChanged.emit()
        self.rowsChanged.emit()
        self.listed.emit()
        if self._run_first and rows and not self._busy:
            (second,), self._run_first = self._run_first, None
            self.run(rows[0]["key"], second)

    # --- the worker ---
    def _work(self) -> None:
        shell = None
        while True:
            what, generation, payload = self._jobs.get()
            if what == "stop":
                return
            if generation and generation != self._generation:
                continue  # a newer search came in the meantime
            try:
                if shell is None:
                    shell = self.backend.shell()
                if what == "apps":
                    apps = shell.apps()
                    seed = self.backend.usage_seed()
                    self._came.emit("apps", 0, (apps, seed))
                elif what == "files":
                    words = payload.split()
                    cancelled = lambda g=generation: g != self._generation or self._stopped
                    found = shell.files(words, cancelled)
                    if found is None:
                        found = self.backend.disk_files(words, cancelled)
                    self._came.emit("files", generation, found)
                elif what == "emoji":
                    self._came.emit("emoji", 0, load_emoji(EMOJI, self._language()))
                elif what == "clips":
                    self._came.emit("clips", generation, self.backend.clipboard_history())
            except Exception as error:  # noqa: BLE001  (the worker must outlive any one failure; the search goes on without it)
                log.warning("The %s search failed: %s", what, error)
                self._came.emit(what, generation, None)

    def _arrived(self, what: str, generation: int, result) -> None:
        if what == "apps":
            if result:
                apps, self._seed = result
                unique: dict[str, str] = {}
                for name, app in apps:
                    if name and app:
                        unique.setdefault(app, name)
                self._apps = sorted(((n, a, fold(n)) for a, n in unique.items()), key=lambda x: x[2])
                self._apps_at = time.monotonic()
                self._make_frequent()
                if self._text.strip():
                    self.ask(self._text, self._mode)
            return
        if what == "emoji":
            if result and self._emoji is None:
                self._emoji = result
            for char, _title, *_rest in (self._emoji or [])[:MOST["emoji"]]:
                self._emoji_pictures.url(f"emoji|{char}", char)
            return
        if generation != self._generation:
            return
        if what == "clips":
            self._clip_status, self._clips = result if result else (0, [])
            self._busy = False
            self._instant = self._find(self._text.strip())
        elif what == "files":
            self._busy = False
            q = fold(self._text.strip())
            found = []
            for number, (path, folder) in enumerate(result or []):
                s = score(q, fold(Path(path).name)) or 30
                found.append((s - number * 0.05 + self._weight(f"{'folder' if folder else 'file'}:{path}"), path, folder))
            found.sort(key=lambda f: -f[0])
            self._files = [self._file_row(path, folder) for _, path, folder in found[:MOST["files"]]]
        self._show()

    # --- usage ---
    def _weight(self, key: str) -> float:
        """0-25: how often and how lately it was used."""
        use = self._usage.get(key)
        seed = min(6.0, self._seed.get(key[4:].lower(), 0) ** 0.5) if key.startswith("app:") else 0.0
        if not use:
            return seed
        days = max(0.0, (time.time() - use["last"]) / 86400)
        return min(25.0, seed + 5 * min(12, use["n"]) ** 0.6 * 0.5 ** (days / 14))

    def _used(self, key: str) -> None:
        use = self._usage.get(key, {"n": 0})
        self._usage[key] = {"n": use["n"] + 1, "last": time.time()}
        if len(self._usage) > 400:
            self._usage = dict(sorted(self._usage.items(), key=lambda x: -x[1]["last"])[:300])
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._usage_path.write_text(json.dumps(self._usage), encoding="utf-8")
        except OSError as error:
            log.warning("Could not save what was used: %s", error)

    def _make_frequent(self) -> None:
        names = {f"app:{a}": n for n, a, _f in self._apps}
        catalog_names = {key: names_[self._language()][0] for key, names_, *_ in (*catalog.SETTINGS, *catalog.COMMANDS)}
        glyphs = {key: glyph for key, _n, glyph, *_ in catalog.SETTINGS}
        modules = {f"module:{e['id']}": e["name"] for e in self._modules() if e["id"] != self.own_id}
        candidates = {k: self._weight(k) for k in set(self._usage) | set(names)}
        found = []
        for key in sorted((k for k, w in candidates.items() if w > 0.9), key=lambda k: -candidates[k]):
            kind, _, rest = key.partition(":")
            if key in names:
                found.append(self._app_row(names[key], rest))
            elif kind in ("file", "folder") and os.path.exists(rest):
                found.append(self._file_row(rest, kind == "folder"))
            elif key in catalog_names:
                found.append({"key": key, "kind": kind, "title": catalog_names[key], "glyph": glyphs.get(key, "settings")})
            elif key in modules:
                found.append({"key": key, "kind": "module", "title": modules[key], "glyph": "module"})
            if len(found) == 8:
                break
        found = [{"key": f["key"], "title": f["title"], "icon": f.get("icon", ""), "glyph": f.get("glyph", "")} for f in found]
        if found != self._frequent:
            self._frequent = found
            self.frequentChanged.emit()

    # --- actions ---
    def _catalog_action(self, key: str) -> bool:
        entry = next((e for e in (*catalog.SETTINGS, *catalog.COMMANDS) if e[0] == key), None)
        if entry is None:
            return False
        kind, target = entry[4]
        if kind == "open":
            self.backend.open(target)
        elif kind == "run":
            self.backend.run(target)
        elif kind == "power":
            self.backend.power(target)
        elif kind == "trash":
            self.backend.empty_trash()
        return True

    def _open_module(self, module_id: str) -> None:
        neighbour = self._neighbour(module_id)
        if neighbour is not None:
            QTimer.singleShot(0, lambda: neighbour.handle("show"))  # after our window has started to close
            return
        entry = next((e for e in self._modules() if e["id"] == module_id), None)
        if entry:
            self.backend.run(module_command(entry))
