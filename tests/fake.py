"""A Windows without Windows, for the tests: nothing is opened, nothing is pasted."""

import time


class FakeWindows:
    def __init__(self, windows=None):
        self.windows = list(windows or [])
        self.done: list[tuple] = []

    def front(self):
        return 111

    def open_windows(self):
        return list(self.windows)

    def bring(self, hwnd):
        self.done.append(("bring", hwnd))

    def paste(self, hwnd):
        self.done.append(("paste", hwnd))


class FakeShell:
    def __init__(self, backend):
        self.backend = backend

    def apps(self):
        return list(self.backend.apps)

    def files(self, words, cancelled):
        if self.backend.index_off:
            return None
        time.sleep(self.backend.file_delay)
        return [(p, d) for p, d in self.backend.files if all(w.lower() in p.lower().rsplit("\\", 1)[-1] for w in words)]


class FakeBackend:
    def __init__(self, apps=(), files=(), windows=(), clips=(0, []), seed=None):
        self.apps, self.files, self.clips, self.seed = list(apps), list(files), clips, seed or {}
        self.windows = FakeWindows(windows)
        self.done: list[tuple] = []
        self.index_off = False
        self.file_delay = 0.0

    def shell(self):
        return FakeShell(self)

    def usage_seed(self):
        return dict(self.seed)

    def disk_files(self, words, cancelled):
        return [("C:\\disk\\" + "-".join(words) + ".txt", False)]

    def clipboard_history(self):
        return self.clips

    def picture(self, name, icon_only=True):
        return None

    def open(self, target, admin=False):
        self.done.append(("open", target, admin))

    def run(self, arguments):
        self.done.append(("run", list(arguments)))

    def show_in_folder(self, path):
        self.done.append(("show_in_folder", path))

    def power(self, kind):
        self.done.append(("power", kind))

    def empty_trash(self):
        self.done.append(("trash",))

    def media_key(self, key):
        self.done.append(("media_key", key))
