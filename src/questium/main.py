"""Puts the engine, the search and the window together."""

from pathlib import Path
from typing import ClassVar

from iumkit.manifest import Manifest
from iumkit.module import Module, run
from iumkit.paths import module_root
from PySide6.QtCore import QRect, Slot
from PySide6.QtGui import QCursor, QGuiApplication

from .search import Search

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT, TOP = 760, 720, 0.14  # the box, the room below it for results, and how far down the screen it sits


def place(screen: QRect) -> tuple[QRect, dict]:
    """Across the middle of the screen, a little below the top."""
    width = min(WIDTH, screen.width() - 20)
    height = min(HEIGHT, screen.height() - 20)
    top = screen.top() + min(int(screen.height() * TOP), screen.height() - height)
    return QRect(screen.left() + (screen.width() - width) // 2, top, width, height), {}


class Questium(Module):
    defaults: ClassVar[dict] = {"shortcut": "alt+space", "files": True, "clips": True, "engine": "google"}

    def __init__(self, qt, manifest=None, folder=HERE, host=None, backend=None) -> None:
        super().__init__(qt, manifest or Manifest.load(HERE / "module.json"), folder, host=host)
        self.search = Search(self.i18n, module_root(self.manifest.id), backend=backend, neighbour=self.neighbour, own_id=self.manifest.id, option=self.settings.get)
        self.search.closing.connect(self._close)
        self._typed = ""

    def context(self):
        return {"search": self.search, "questium": self}

    def area(self, command: str):
        point = self.anchor.center() if self.anchor is not None else QCursor.pos()
        screen = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        if command != "settings":
            self.search.opening()
        typed, self._typed = self._typed, ""
        return place(screen.availableGeometry())[0], {"typed": typed}

    def search_for(self, text: str) -> None:
        """Opens the box with `text` already typed: another module (Domium) hands over what was typed in it."""
        if self.window and self.window.isVisible():
            self.window.root().setProperty("typed", text)
            self.window.call("take")
            return
        self._typed = text
        self.handle("show")

    def _close(self) -> None:
        if self.window and self.window.isVisible():
            self.window.call("dismiss")

    @Slot()
    def closed(self) -> None:
        super().closed()
        self.search.closed()

    def stop(self) -> None:
        self.search.stop()
        super().stop()


def main() -> int:
    return run(Questium, HERE)
