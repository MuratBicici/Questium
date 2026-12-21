"""Questium's window inside a host, on Qt's offscreen platform, with a made-up Windows: nothing appears, nothing is opened or pasted."""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path


def test_the_window(tmp_path):
    script = tmp_path / "offscreen.py"
    script.write_text(textwrap.dedent("""
        import json, sys, time
        from PySide6.QtCore import QPointF, Qt, qInstallMessageHandler
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtTest import QTest
        app = QGuiApplication([])
        warnings = []
        qInstallMessageHandler(lambda kind, where, text: warnings.append(text))
        sys.path.insert(0, sys.argv[1])
        from fake import FakeBackend
        from iumkit.theme import Theme
        from questium.main import Questium
        import iumkit.outside
        iumkit.outside.OutsideClicks.start = lambda self: None  # it reads the real mouse: a click on the real screen would close this window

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

        fake = FakeBackend(apps=[("Spotify", "SpotifyAB.Spotify"), ("Steam", "C:\\\\Steam\\\\steam.exe"), ("Paint", "Microsoft.Paint!App")],
                           files=[("C:\\\\Users\\\\m\\\\spotify notes.txt", False)], windows=[(501, "Groovium", "C:\\\\g.exe")], seed={"microsoft.paint!app": 50})
        module = Questium(app, host=Host(), backend=fake)
        module.settings.set("language", "tr")
        events(0.5)
        module.handle("show")
        events(0.9)
        root = module.window.root()
        window = root.window()
        named = lambda name: [i for i in tree(root) if i.objectName() == name and i.isVisible()]
        starting = lambda text: [i.objectName() for i in tree(root) if i.objectName().startswith(text) and i.isVisible()]
        click = lambda item: QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                                              item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
        def type_(text):
            for letter in text:
                QTest.keyClick(window, letter)
        key = lambda k, mods=Qt.KeyboardModifier.NoModifier: QTest.keyClick(window, k, mods)

        result = {"focus": named("input")[0].hasActiveFocus(), "frequent": starting("frequent ")}
        type_("spot")
        events(0.8)
        result["rows"] = starting("row ")
        key(Qt.Key.Key_Return)
        events(0.6)
        result["done"] = list(fake.done)
        result["closed"] = not module.window.isVisible()

        module.handle("show")
        events(0.9)
        key(Qt.Key.Key_Tab); key(Qt.Key.Key_Tab); key(Qt.Key.Key_Tab)  # windows
        events(0.5)
        result["windows"] = starting("row ")
        key(Qt.Key.Key_Tab); key(Qt.Key.Key_Tab)  # emoji
        type_("ates")
        events(0.6)
        result["emoji"] = named("emoji")[0].property("count")
        key(Qt.Key.Key_Return)
        events(0.6)
        result["pasted"] = QGuiApplication.clipboard().text()
        result["paste"] = fake.windows.done

        module.handle("show")
        events(0.9)
        type_("kapat")
        events(0.5)
        first = starting("row command:shutdown")
        while root.property("chosen") != "command:shutdown" and first:
            key(Qt.Key.Key_Down)
            events(0.05)
            if len(result.setdefault("steps", [])) > 30:
                break
            result["steps"].append(1)
        key(Qt.Key.Key_Return)
        events(0.3)
        result["asking"] = module.search.confirm
        result["still_open"] = module.window.isVisible()
        key(Qt.Key.Key_Escape)  # clears the text
        key(Qt.Key.Key_Escape)  # closes
        events(0.6)
        result["no_power"] = not any(d[0] == "power" for d in fake.done)

        module.handle("show")
        events(0.9)
        click(named("settingsButton")[0])
        events(0.5)
        result["settings"] = root.property("panel")
        key(Qt.Key.Key_Escape)
        events(0.3)
        result["back"] = root.property("panel")
        key(Qt.Key.Key_Escape)  # closes
        events(0.6)
        module.search_for("ste")  # what Domium does when a letter is typed in it
        events(0.9)
        root = module.window.root()
        result["handed"] = [named("input")[0].property("text"), starting("row ")[:1], module.window.isVisible()]
        module.search_for("spo")  # while it is open
        events(0.5)
        result["handed_open"] = [named("input")[0].property("text"), starting("row ")[:1]]
        result["warnings"] = [w for w in warnings if "qml" in w.lower() or "binding" in w.lower() or "undefined" in w.lower()]
        module.stop()
        print(json.dumps(result, ensure_ascii=False))
    """), encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "IUM_HOME": str(tmp_path / "ium"), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, str(script), str(Path(__file__).parent)], env=env, capture_output=True, text=True, encoding="utf-8", timeout=90, check=False)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert result["warnings"] == [], result["warnings"]
    assert result["focus"]
    assert result["frequent"] == ["frequent app:Microsoft.Paint!App"], result
    assert result["rows"][0] == "row app:SpotifyAB.Spotify", result
    assert "row file:C:\\Users\\m\\spotify notes.txt" in result["rows"], result
    assert result["done"] == [["open", "shell:AppsFolder\\SpotifyAB.Spotify", False]], result
    assert result["closed"]
    assert result["windows"] == ["row window:501"], result
    assert result["emoji"] > 0 and result["pasted"] == "🔥", result
    assert result["paste"][0] == ["bring", 111], result
    assert result["asking"] == "command:shutdown" and result["still_open"], result
    assert result["no_power"]
    assert result["settings"] == "settings" and result["back"] == "", result
    assert result["handed"] == ["ste", ["row app:C:\\Steam\\steam.exe"], True], result
    assert result["handed_open"] == ["spo", ["row app:SpotifyAB.Spotify"]], result
