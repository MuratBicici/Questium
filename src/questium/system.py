"""The Windows side of the search: the apps, the file index, open windows, the clipboard history, pictures, power.

Calls that use COM run on Questium's own single-threaded worker threads, never on Qt's. The ways Windows is asked
(the file index, the app list, pictures, the clipboard history) follow YASB (see THIRD_PARTY.md); the code is ours.
"""

import codecs
import ctypes
import logging
import os
import struct
import subprocess
import sys
import threading
import time
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import ClassVar

log = logging.getLogger("questium")
SKIP = {"node_modules", "__pycache__", ".git", "venv", ".venv", "site-packages", "appdata", ".gradle", ".cargo", ".rustup", ".cache", "$recycle.bin"}
_com_lock = threading.Lock()


def com(sta: bool = False) -> None:
    """Opens COM on the calling thread. comtypes sets up only the thread that imports it first, with the flags it finds then."""
    with _com_lock:
        first = "comtypes" not in sys.modules
        if first:
            sys.coinit_flags = 2 if sta else 0
        import comtypes

        if not first:
            comtypes.CoInitializeEx(2 if sta else 0)


def png(bgra: bytes, width: int, height: int) -> bytes:
    """Premultiplied BGRA rows, top first, to a PNG (straight alpha). No alpha at all means opaque. Qt is not used on this thread."""
    rgba = bytearray(len(bgra))
    opaque = not any(bgra[3::4])
    for i in range(0, len(bgra), 4):
        b, g, r, a = bgra[i:i + 4]
        if opaque:
            a = 255
        elif 0 < a < 255:
            r, g, b = (min(255, c * 255 // a) for c in (r, g, b))
        rgba[i:i + 4] = (r, g, b, a)
    rows = b"".join(b"\0" + bytes(rgba[y * width * 4:(y + 1) * width * 4]) for y in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b"")


def shell_picture(name: str, size: int = 64, icon_only: bool = True) -> tuple[bytes, int, int] | None:
    """BGRA pixels of a shell item's icon, or of a picture file's thumbnail (IShellItemImageFactory), or None."""
    from ctypes import wintypes as w

    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class IShellItemImageFactory(comtypes.IUnknown):
        _iid_ = GUID("{BCC18B79-BA16-442F-80C4-8A59C30C463B}")
        _methods_: ClassVar[list] = [COMMETHOD([], HRESULT, "GetImage", (["in"], SIZE, "size"), (["in"], ctypes.c_int, "flags"), (["out"], ctypes.POINTER(w.HBITMAP), "bitmap"))]

    class BITMAP(ctypes.Structure):
        _fields_ = [("type", ctypes.c_long), ("width", ctypes.c_long), ("height", ctypes.c_long), ("stride", ctypes.c_long),
                    ("planes", w.WORD), ("bits_per_pixel", w.WORD), ("bits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("width", ctypes.c_long), ("height", ctypes.c_long), ("planes", w.WORD), ("bit_count", w.WORD),
                    ("compression", w.DWORD), ("image_size", w.DWORD), ("x", ctypes.c_long), ("y", ctypes.c_long), ("used", w.DWORD), ("important", w.DWORD),
                    ("colors", w.DWORD * 3)]  # room for the colour table GetDIBits may write after the header

    shell, gdi, user = ctypes.WinDLL("shell32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    shell.SHCreateItemFromParsingName.argtypes = [w.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.POINTER(IShellItemImageFactory))]
    shell.SHCreateItemFromParsingName.restype = ctypes.c_long
    gdi.GetObjectW.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p]
    gdi.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
    gdi.DeleteObject.argtypes = [w.HANDLE]
    user.GetDC.argtypes, user.GetDC.restype = [w.HWND], w.HDC
    user.ReleaseDC.argtypes = [w.HWND, w.HDC]
    factory = ctypes.POINTER(IShellItemImageFactory)()
    if shell.SHCreateItemFromParsingName(name, None, ctypes.byref(IShellItemImageFactory._iid_), ctypes.byref(factory)) or not factory:
        return None
    bitmap = factory.GetImage(SIZE(size, size), 4 if icon_only else 0)  # SIIGBF_ICONONLY
    if not bitmap:
        return None
    dc = user.GetDC(None)
    try:
        b = BITMAP()
        if not gdi.GetObjectW(bitmap, ctypes.sizeof(b), ctypes.byref(b)) or not 0 < b.width <= 1024 or not 0 < abs(b.height) <= 1024:
            return None
        width, height = b.width, abs(b.height)
        header = BITMAPINFOHEADER(size=40, width=width, height=-height, planes=1, bit_count=32)
        pixels = ctypes.create_string_buffer(width * height * 4)
        if not gdi.GetDIBits(dc, bitmap, 0, height, pixels, ctypes.byref(header), 0):
            return None
        return pixels.raw, width, height
    finally:
        user.ReleaseDC(None, dc)
        gdi.DeleteObject(bitmap)


class Shell:
    """Made on the thread that uses it (single-threaded COM)."""

    def __init__(self) -> None:
        com(sta=True)
        self._index = None
        self._no_index = False

    def apps(self) -> list[tuple[str, str]]:
        """(name, app id) of everything in the Start menu's app list, packaged apps included."""
        import comtypes.client

        shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
        return [(item.Name, item.Path) for item in shell.NameSpace("shell:AppsFolder").Items()]

    def files(self, words: list[str], cancelled) -> list[tuple[str, bool]] | None:
        """(path, is a folder) from Windows' own file index; None when the index is off."""
        if self._no_index:
            return None
        import comtypes.client

        try:
            if self._index is None:
                self._index = comtypes.client.CreateObject("ADODB.Connection", dynamic=True)
                self._index.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
            safe = [w.replace("'", "''").replace("%", "").replace("[", "") for w in words]
            where = " AND ".join(f"System.FileName LIKE '%{w}%'" for w in safe)
            rows = self._index.Execute("SELECT TOP 200 System.ItemUrl, System.ItemType FROM SystemIndex "
                                       f"WHERE {where} AND SCOPE='file:' ORDER BY System.DateModified DESC")
            found = []
            while not rows.EOF and not cancelled() and len(found) < 80:
                url = rows.Fields("System.ItemUrl").Value or ""  # the real path; ItemPathDisplay is translated ("C:\\Kullanıcılar")
                path = url[5:].replace("/", "\\") if url.lower().startswith("file:") else ""
                if path and not SKIP.intersection(part.lower() for part in Path(path).parts[:-1]):  # not inside a program's own library
                    found.append((path, rows.Fields("System.ItemType").Value == "Directory"))
                rows.MoveNext()
            rows.Close()
            return found
        except Exception as error:  # noqa: BLE001  (any failure of the index means: look on the disk instead)
            log.warning("The Windows file index cannot be used: %s", error)
            self._no_index, self._index = True, None
            return None


def usage_seed() -> dict[str, int]:
    """How often Windows saw each program started (UserAssist), so the search is not empty on the first day."""
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist\{CEBFF5CD-ACE2-4F4F-9178-9926F41749EA}\Count"
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                name, data, _ = winreg.EnumValue(key, i)
                if isinstance(data, bytes) and len(data) >= 8:
                    count = int.from_bytes(data[4:8], "little")
                    if 0 < count < 100000:
                        found[codecs.decode(name, "rot13").lower()] = count
    except OSError:
        pass
    return found


def disk_files(words: list[str], cancelled, seconds: float = 1.5) -> list[tuple[str, bool]]:
    """When the index is off: a look through the user's own folders, for at most `seconds`."""
    home = Path.home()
    waiting = deque(str(p) for p in dict.fromkeys(home / a for a in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "OneDrive")) if p.is_dir())
    end, found, small = time.monotonic() + seconds, [], [w.lower() for w in words]
    while waiting and len(found) < 80 and time.monotonic() < end and not cancelled():
        try:
            with os.scandir(waiting.popleft()) as entries:
                for entry in entries:
                    name = entry.name.lower()
                    folder = entry.is_dir(follow_symlinks=False)
                    if folder and name not in SKIP and not name.startswith("."):
                        waiting.append(entry.path)
                    if all(w in name for w in small):
                        found.append((entry.path, folder))
        except OSError:
            continue
    return found


def clipboard_history() -> tuple[int, list[str]]:
    """(0 fine, 1 not allowed, 2 switched off; the texts, newest first). Asked on a thread of its own: the call waits."""
    def read() -> tuple[int, list[str]]:
        from winrt.windows.applicationmodel.datatransfer import Clipboard

        result = Clipboard.get_history_items_async().get()
        status = int(result.status)
        texts = []
        if not status:
            for item in list(result.items)[:30]:
                if "Text" in list(item.content.available_formats):
                    texts.append(item.content.get_text_async().get())
        return status, texts

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(read).result(timeout=5)


class Windows:
    """Open windows: the list, bringing one to the front, pasting into it. Safe on any thread."""

    def __init__(self) -> None:
        from ctypes import wintypes as w

        user, kernel, dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32"), ctypes.WinDLL("dwmapi")
        for name, args, result in (
            ("GetTopWindow", [w.HWND], w.HWND), ("GetWindow", [w.HWND, w.UINT], w.HWND), ("IsWindowVisible", [w.HWND], w.BOOL),
            ("GetWindowTextW", [w.HWND, w.LPWSTR, ctypes.c_int], ctypes.c_int), ("GetWindowLongW", [w.HWND, ctypes.c_int], w.LONG),
            ("GetClassNameW", [w.HWND, w.LPWSTR, ctypes.c_int], ctypes.c_int), ("IsIconic", [w.HWND], w.BOOL), ("IsWindow", [w.HWND], w.BOOL),
            ("GetWindowThreadProcessId", [w.HWND, ctypes.POINTER(w.DWORD)], w.DWORD), ("SetForegroundWindow", [w.HWND], w.BOOL),
            ("ShowWindowAsync", [w.HWND, ctypes.c_int], w.BOOL), ("GetForegroundWindow", [], w.HWND),
            ("AllowSetForegroundWindow", [w.DWORD], w.BOOL), ("keybd_event", [w.BYTE, w.BYTE, w.DWORD, ctypes.c_size_t], None),
            ("LockWorkStation", [], w.BOOL),
        ):
            f = getattr(user, name)
            f.argtypes, f.restype = args, result
        kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
        kernel.CloseHandle.argtypes = [w.HANDLE]
        kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
        dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
        self.user, self.kernel, self.dwm, self._dword = user, kernel, dwm, w.DWORD
        self.own = os.getpid()

    def program(self, hwnd) -> tuple[str, int]:
        pid = self._dword()
        self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = self.kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return "", pid.value
        try:
            text, size = ctypes.create_unicode_buffer(1024), self._dword(1024)
            return (text.value if self.kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ""), pid.value
        finally:
            self.kernel.CloseHandle(handle)

    def open_windows(self) -> list[tuple[int, str, str]]:
        """(handle, title, program) of the windows the taskbar would show, front first. Our own process's are left out."""
        user, found, text, cloaked = self.user, [], ctypes.create_unicode_buffer(512), ctypes.c_int()
        hwnd, n = user.GetTopWindow(None), 0
        while hwnd and n < 2000:
            n += 1
            style = user.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
            # not a tool window, not WS_EX_NOACTIVATE; no owner, or one that asks for a taskbar button (WS_EX_APPWINDOW)
            if user.IsWindowVisible(hwnd) and not style & (0x80 | 0x08000000) and (not user.GetWindow(hwnd, 4) or style & 0x40000) and user.GetWindowTextW(hwnd, text, 512):
                title = text.value
                cloaked.value = 0
                self.dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED: on another desktop, or a hidden store app
                user.GetClassNameW(hwnd, text, 512)
                if not cloaked.value and text.value not in ("Progman", "WorkerW", "Windows.UI.Core.CoreWindow", "Shell_TrayWnd"):
                    exe, pid = self.program(hwnd)
                    if pid != self.own:
                        found.append((int(hwnd), title, exe))
            hwnd = user.GetWindow(hwnd, 2)  # GW_HWNDNEXT
        return found

    def front(self) -> int:
        return int(self.user.GetForegroundWindow() or 0)

    def bring(self, hwnd: int) -> None:
        # Only a window still on the screen: the one in front when the box opened may since have gone (Domium's menu hands over and closes)
        if self.user.IsWindow(hwnd) and self.user.IsWindowVisible(hwnd):
            if self.user.IsIconic(hwnd):
                self.user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
            self.user.SetForegroundWindow(hwnd)

    def paste(self, hwnd: int) -> None:
        """Ctrl+V, only if that window really is in front."""
        if hwnd and self.front() == hwnd:
            for key, up in ((0x11, 0), (0x56, 0), (0x56, 2), (0x11, 2)):
                self.user.keybd_event(key, 0, up, 0)

    def let_front(self) -> None:
        self.user.AllowSetForegroundWindow(0xFFFFFFFF)  # ASFW_ANY: what we open may come to the front



def power(kind: str) -> None:
    if kind == "lock":
        ctypes.windll.user32.LockWorkStation()
    elif kind == "sleep":
        ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
    elif kind in ("restart", "shutdown"):
        subprocess.Popen(["shutdown.exe", "/r" if kind == "restart" else "/s", "/t", "0"], creationflags=0x08000000)  # CREATE_NO_WINDOW


def empty_trash() -> None:
    ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0)  # Windows asks first


class Backend:
    """Everything the search asks of Windows, in one place, so the tests can put a stand-in here."""

    def __init__(self) -> None:
        self.windows = Windows()

    @staticmethod
    def shell() -> Shell:
        """For the calling worker thread."""
        return Shell()

    @staticmethod
    def usage_seed() -> dict[str, int]:
        return usage_seed()

    @staticmethod
    def disk_files(words, cancelled) -> list[tuple[str, bool]]:
        return disk_files(words, cancelled)

    @staticmethod
    def clipboard_history() -> tuple[int, list[str]]:
        return clipboard_history()

    @staticmethod
    def picture(name: str, icon_only: bool = True) -> bytes | None:
        data = shell_picture(name, 64, icon_only)
        return png(*data) if data else None

    def open(self, target: str, admin: bool = False) -> None:
        self.windows.let_front()
        _later(lambda: os.startfile(target, "runas") if admin else os.startfile(target))

    def run(self, arguments: list[str]) -> None:
        self.windows.let_front()
        _later(lambda: subprocess.Popen(arguments))

    def show_in_folder(self, path: str) -> None:
        self.windows.let_front()
        _later(lambda: subprocess.Popen(["explorer.exe", f"/select,{path}"]))

    @staticmethod
    def power(kind: str) -> None:
        power(kind)

    @staticmethod
    def empty_trash() -> None:
        _later(empty_trash)

    def media_key(self, key: int) -> None:
        """A media key, as the keyboard's own: the app Windows chose for it (the one playing) gets it."""
        for up in (0, 2):  # KEYEVENTF_KEYUP
            self.windows.user.keybd_event(key, 0, up | 1, 0)  # KEYEVENTF_EXTENDEDKEY


def _later(job) -> None:
    """Opening a program can take a while: never on Qt's thread."""
    def run() -> None:
        try:
            job()
        except OSError as error:
            log.warning("Could not open it: %s", error)

    threading.Thread(target=run, daemon=True, name="Questium open").start()
