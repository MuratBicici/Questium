"""On a very short screen the list and the emoji keep to whole lines, and the line at the foot stays inside the box."""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SCRIPT = """
    import json, sys, time
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest
    app = QGuiApplication([])
    sys.path.insert(0, sys.argv[1])
    from fake import FakeBackend
    from iumkit.theme import Theme
    from questium.main import Questium
    import iumkit.outside
    iumkit.outside.OutsideClicks.start = lambda self: None  # it reads the real mouse

    class Host:
        theme = Theme()
        def neighbour(self, module_id):
            return None

    def events(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()

    def tree(item):
        yield item
        for child in item.childItems():
            yield from tree(child)

    module = Questium(app, host=Host(), backend=FakeBackend(apps=[(f"Paint {i}", f"C:\\\\p{i}.exe") for i in range(20)]))
    events(0.5)
    module.handle("show")
    events(0.9)
    root = module.window.root()
    window = root.window()
    named = lambda name: next(i for i in tree(root) if i.objectName() == name)

    def look(name, line):
        box, card = named(name), named("card")
        return {"count": box.property("count") > 8, "lines": box.height() / line, "foot": card.y() + card.height() <= window.height() - 9,
                "over": box.mapToScene(QPointF(0, box.height())).y() <= card.y() + card.height() - 40}

    QTest.keyClick(window, "p")
    events(1.0)
    result = {"list": look("list", 56)}
    for _ in range(12):
        QTest.keyClick(window, Qt.Key.Key_Down)
        events(0.05)
    events(0.5)
    chosen = named("list").property("currentItem")
    top = chosen.mapToItem(named("list"), QPointF(0, 0)).y()
    result["chosen_in_sight"] = -1 <= top <= named("list").height() - 55
    QTest.keyClick(window, Qt.Key.Key_Escape)
    for _ in range(5):
        QTest.keyClick(window, Qt.Key.Key_Tab)
    events(1.0)
    result["emoji"] = look("emoji", 66)
    module.stop()
    print(json.dumps(result))
"""


def test_everything_stays_inside_the_box(tmp_path):
    script = tmp_path / "offscreen.py"
    script.write_text(textwrap.dedent(SCRIPT), encoding="utf-8")
    # Qt finds the file only by a path without a drive letter
    (tmp_path / "screen.json").write_text(json.dumps({"screens": [{"name": "one", "x": 0, "y": 0, "width": 1000, "height": 560, "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}))
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen:configfile=screen.json", "IUM_HOME": str(tmp_path / "ium"), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, str(script), str(Path(__file__).parent)], cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=90, check=False)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    good = {"count": True, "foot": True, "over": True}
    assert result == {"list": {**good, "lines": 6}, "chosen_in_sight": True, "emoji": {**good, "lines": 5}}, result
