"""The search without a window and without Windows."""

import json
import time
from pathlib import Path

import pytest
from fake import FakeBackend
from iumkit.i18n import I18n

from questium import calc, catalog
from questium.match import fold, score
from questium.search import Rows, Search, _emoji_title, load_emoji, module_command

HERE = Path(__file__).resolve().parents[1] / "src" / "questium"
APPS = [("Visual Studio Code", "Microsoft.VisualStudioCode"), ("Spotify", "SpotifyAB.Spotify"), ("Steam", "C:\\Steam\\steam.exe"),
        ("Hesap Makinesi", "Microsoft.WindowsCalculator!App"), ("Paint", "Microsoft.Paint!App")]


def wait(qt, until, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qt.processEvents()
        if until():
            return True
        time.sleep(0.005)
    return False


@pytest.fixture
def make(qt, tmp_path):
    made = []

    def build(language="tr", neighbours=None, modules=(), options={}, **backend):  # noqa: B006  (only read)
        fake = FakeBackend(apps=backend.pop("apps", APPS), **backend)
        search = Search(I18n(HERE / "lang", language), tmp_path / "data", backend=fake, neighbour=lambda i: (neighbours or {}).get(i),
                        modules=lambda: list(modules),
                        option=lambda key: {"files": True, "clips": True, "engine": "google", **options}[key])
        made.append(search)
        assert wait(qt, lambda: search._apps)
        search.opening()
        return search, fake

    yield build
    for search in made:
        search.stop()


def keys(search):
    return [r["key"] for r in search.model.rows]


def test_turkish_letters_fold_and_the_best_match_wins():
    assert fold("Güneş IŞIK") == "gunes isik"
    assert score("gunes", fold("Güneş")) > score("gunes", fold("Kara Güneş"))
    assert score("vsc", "visual studio code") > 0
    assert score("spt", "spotify") > 0
    assert score("xyz", "spotify") == 0


def test_sums_and_conversions():
    assert calc.calculate("2+2") == ("2+2", "4")
    assert calc.calculate("%18 200") == ("%18 200", "36")
    assert calc.calculate("200 + %18")[1] == "236"
    assert calc.calculate("1,5*2")[1] == "3"
    assert calc.calculate("karekök(16)")[1] == "4"
    assert calc.calculate("2**100000") is None
    assert calc.calculate("__import__('os')") is None
    assert calc.calculate("2024") is None
    assert calc.convert("5 km kaç mil", "tr") == ("5 km", "3,106856 mil")  # written the way the language writes it
    assert calc.convert("5.5 km kaç mil", "tr")[1] == "3.417542 mil"  # unless a point was typed
    assert calc.calculate("1/4", "tr")[1] == "0,25"
    assert calc.calculate("1/4")[1] == "0.25"
    assert calc.convert("5 km to mi", "en") == ("5 km", "3.106856 mi")
    assert calc.convert("100 c")[1] == "212 °F"
    assert calc.convert("5 km kaç kg") is None


def test_every_setting_and_command_has_both_languages_and_a_way_to_run():
    for key, names, glyph, words, action in (*catalog.SETTINGS, *catalog.COMMANDS):
        assert set(names) == {"en", "tr"} and glyph and words and action[0] in ("open", "run", "power", "trash"), key
    assert catalog.web_address("g", "kedi köpek", "tr") == "https://www.google.com/search?q=kedi%20k%C3%B6pek"


def test_both_language_files_have_the_same_texts():
    en, tr = (json.loads((HERE / "lang" / f"{n}.json").read_text(encoding="utf-8")) for n in ("en", "tr"))
    assert set(en) == set(tr)
    for key in ("kind", "hint", "second"):
        assert set(en[key]) == set(tr[key])
    assert len(en["modes"]) == len(tr["modes"]) == len(en["hints"]) == 6


def test_emoji_have_names_in_both_languages():
    tr, en = load_emoji(HERE / "emoji.json", "tr"), load_emoji(HERE / "emoji.json", "en")
    assert len(tr) > 1500 and tr[0][1] == "Sırıtan yüz"
    assert en[0][1] == "Grinning face"
    assert _emoji_title("🇹🇷") == "Flag: TR"
    assert _emoji_title("👍🏽") == "Thumbs up sign"


def test_apps_settings_sums_and_the_web_are_found_at_once(make):
    search, _ = make()
    search.ask("spot", "all")
    assert keys(search)[0] == "app:SpotifyAB.Spotify"
    assert keys(search)[-1].startswith("web:https://www.google.com/search?q=spot")
    search.ask("wifi", "all")
    assert "setting:ms-settings:network-wifi" in keys(search)
    search.ask("kablosuz", "all")
    assert "setting:ms-settings:network-wifi" in keys(search)
    search.ask("2*21", "all")
    assert keys(search) == ["sum:42"]
    search.ask("spot", "all")
    assert "setting:ms-settings:network-mobilehotspot" not in keys(search)
    search.ask("yt kedi", "all")
    assert keys(search)[-1] == "web:https://www.youtube.com/results?search_query=kedi"
    search.ask("github.com", "all")
    assert "web:https://github.com" in keys(search)


def test_files_come_later_and_go_below_what_answers_at_once(make, qt):
    search, fake = make(files=[("C:\\Users\\m\\spotify notes.txt", False), ("C:\\Users\\m\\Spotify", True)])
    search.ask("spotify", "all")
    assert search.busy
    assert wait(qt, lambda: not search.busy)
    found = keys(search)
    assert found[0] == "app:SpotifyAB.Spotify"
    assert {"file:C:\\Users\\m\\spotify notes.txt", "folder:C:\\Users\\m\\Spotify"} <= set(found)
    assert found[-1].startswith("web:")
    search.ask("spotify", "files")
    assert wait(qt, lambda: not search.busy)
    assert all(k.startswith(("file:", "folder:")) for k in keys(search))
    fake.index_off = True
    search.ask("plan", "files")
    assert wait(qt, lambda: not search.busy)
    assert keys(search) == ["file:C:\\disk\\plan.txt"]


def test_the_settings_choose_where_to_look(make, qt):
    options = {"files": False, "clips": False, "engine": "duckduckgo"}
    search, _ = make(files=[("C:\\Users\\m\\spotify notes.txt", False)], clips=(0, ["copied"]), options=options)
    search.ask("spotify", "all")
    assert not search.busy  # nobody was sent to look for files
    assert keys(search)[-1] == "web:https://duckduckgo.com/?q=spotify"
    assert {e["id"] for e in search.engines} == set(catalog.ENGINES)
    options["files"] = True
    search.ask("spotify", "all")
    assert wait(qt, lambda: not search.busy)
    assert keys(search)[-1] == "web:https://duckduckgo.com/?q=spotify"  # below the files, whatever the engine


def test_a_slow_answer_to_an_old_search_is_thrown_away(make, qt):
    search, fake = make(files=[("C:\\a\\notes.txt", False), ("C:\\a\\nothing.txt", False)])
    fake.file_delay = 0.2
    search.ask("notes", "files")
    search.ask("nothing", "files")
    assert wait(qt, lambda: not search.busy)
    assert keys(search) == ["file:C:\\a\\nothing.txt"]


def test_enter_before_the_files_runs_the_first_one_when_it_comes(make, qt):
    search, fake = make(files=[("C:\\a\\report.pdf", False)])
    fake.file_delay = 0.1
    search.ask("report", "files")
    assert search.waitForFirst()
    assert wait(qt, lambda: fake.done)
    assert fake.done == [("open", "C:\\a\\report.pdf", False)]


def test_running_opens_with_the_right_way_and_remembers(make, qt):
    search, fake = make()
    closings = []
    search.closing.connect(lambda: closings.append(1))
    search.run("app:SpotifyAB.Spotify", False)
    search.run("app:SpotifyAB.Spotify", True)
    search.run("file:C:\\a\\b.txt", True)
    search.run("setting:ms-settings:display", False)
    search.run("setting:control", False)
    search.run("command:trash", False)
    assert fake.done == [("open", "shell:AppsFolder\\SpotifyAB.Spotify", False), ("open", "shell:AppsFolder\\SpotifyAB.Spotify", True),
                         ("show_in_folder", "C:\\a\\b.txt"), ("open", "ms-settings:display", False), ("run", ["control.exe"]), ("trash",)]
    assert len(closings) == 6
    search.opening()
    assert search.frequent[0]["key"] == "app:SpotifyAB.Spotify"
    usage = json.loads((search.folder / "usage.json").read_text(encoding="utf-8"))
    assert usage["app:SpotifyAB.Spotify"]["n"] == 2


def test_shutting_down_asks_for_a_second_enter(make):
    search, fake = make()
    search.ask("kapat", "all")
    assert "command:shutdown" in keys(search)
    search.run("command:shutdown", False)
    assert search.confirm == "command:shutdown" and fake.done == []
    search.ask("kapat", "all")  # typing again forgets the question
    assert search.confirm == ""
    search.run("command:shutdown", False)
    search.run("command:shutdown", False)
    assert fake.done == [("power", "shutdown")]


def test_windows_are_found_and_brought_to_the_front(make):
    search, fake = make(windows=[(501, "Groovium", "C:\\Apps\\groovium.exe"), (502, "Readme.md - Notepad", "C:\\Windows\\notepad.exe")])
    search.ask("", "windows")
    assert keys(search) == ["window:501", "window:502"]
    search.ask("notepad", "windows")
    assert keys(search) == ["window:502"]
    search.run("window:502", False)
    assert fake.windows.done == [("bring", 502)]


def test_emoji_and_the_clipboard_are_pasted_into_the_window_that_was_in_front(make, qt):
    search, fake = make(clips=(0, ["first copied text", "ikinci metin"]))
    search.ask("kalp", "emoji")
    assert all("kalp" in fold(r["title"]) for r in search.model.rows[:8])
    search.ask(":ateş", "all")
    assert search.model.rows[0]["key"] == "emoji:🔥"
    search.run("emoji:🔥", False)
    from PySide6.QtGui import QGuiApplication

    assert QGuiApplication.clipboard().text() == "🔥"
    search.closed()
    assert fake.windows.done == [("bring", 111)]
    assert wait(qt, lambda: ("paste", 111) in fake.windows.done)
    search.ask("ikinci", "clipboard")
    assert wait(qt, lambda: not search.busy)
    assert keys(search) == ["clip:1"]
    search.run("clip:1", True)  # Ctrl+Enter: copy only
    assert QGuiApplication.clipboard().text() == "ikinci metin"
    search.closed()
    assert fake.windows.done.count(("bring", 111)) == 1


def test_a_switched_off_clipboard_history_says_so(make, qt):
    search, _ = make(clips=(2, []))
    search.ask("", "clipboard")
    assert wait(qt, lambda: not search.busy)
    assert "Win+V" in search.message


class Planner:
    def __init__(self):
        self.done = []

    def setTimer(self, seconds):
        self.done.append(("set", seconds))

    def toggleTimer(self):
        self.done.append(("start",))


class Inbox:
    quiet = False

    def setQuiet(self, on):
        self.quiet = on


class Neighbour:
    def __init__(self, **parts):
        self.__dict__.update(parts)
        self.commands = []

    def handle(self, command):
        self.commands.append(command)


def test_the_timer_and_do_not_disturb_only_with_their_modules(make, qt):
    search, _ = make()
    search.ask("sayaç 10 dk", "all")
    assert not any(k.startswith("timer:") for k in keys(search))
    search.ask("rahatsız etme", "all")
    assert "quiet:toggle" not in keys(search)
    kalendium, nuntium = Neighbour(planner=Planner()), Neighbour(inbox=Inbox())
    search, _ = make(neighbours={"kalendium": kalendium, "nuntium": nuntium})
    search.ask("sayaç 10 dk", "all")
    assert keys(search)[0] == "timer:600" and search.model.rows[0]["title"] == "10 dk sayaç kur"
    search.run("timer:600", False)
    assert kalendium.planner.done == [("set", 600.0), ("start",)]
    search.ask("timer 90 s", "all")
    assert keys(search)[0] == "timer:90"
    search.ask("rahatsız", "all")
    assert keys(search)[0] == "quiet:toggle" and search.model.rows[0]["title"] == "Rahatsız etmeyi aç"
    search.run("quiet:toggle", False)
    assert nuntium.inbox.quiet


def test_modules_open_inside_the_host_or_on_their_own(make, qt):
    entries = [{"id": "kalendium", "name": "Kalendium", "executable": "C:\\ium\\.venv\\Scripts\\pythonw.exe"},
               {"id": "tapetium", "name": "Tapetium", "executable": "C:\\Program Files\\Tapetium\\Tapetium.exe"},
               {"id": "questium", "name": "Questium", "executable": "x"}]
    kalendium = Neighbour()
    search, fake = make(neighbours={"kalendium": kalendium}, modules=entries)
    search.ask("ium", "all")
    assert "module:questium" not in keys(search)
    search.ask("kalend", "all")
    assert keys(search)[0] == "module:kalendium"
    search.run("module:kalendium", False)
    assert wait(qt, lambda: kalendium.commands == ["show"])
    search.run("module:tapetium", False)
    assert fake.done == [("run", ["C:\\Program Files\\Tapetium\\Tapetium.exe"])]
    assert module_command(entries[0]) == ["C:\\ium\\.venv\\Scripts\\pythonw.exe", "-m", "kalendium"]


def test_the_usage_seed_lifts_apps_windows_started_often(make):
    search, _ = make(seed={"microsoft.paint!app": 400})
    assert search.frequent[0]["key"] == "app:Microsoft.Paint!App"
    search.ask("p", "apps")
    assert keys(search)[0] == "app:Microsoft.Paint!App"


def test_the_manifest_can_be_hosted():
    import importlib

    from iumkit import __version__
    from iumkit.manifest import Manifest, engine_fits

    manifest = Manifest.load(HERE / "module.json")
    module_name, _, class_name = manifest.entry.partition(":")
    assert getattr(importlib.import_module(module_name), class_name).__name__ == "Questium"
    assert engine_fits(manifest.engine, __version__) and "show" in manifest.commands


def test_emoji_are_drawn_as_pictures_away_from_the_window_and_the_first_page_early(make, qt):
    search, _ = make()
    first = search.folder / "emoji"
    assert wait(qt, lambda: first.is_dir() and len(list(first.glob("*.png"))) >= 150, seconds=20)
    search.ask("", "emoji")
    assert all(row["icon"].startswith("file:") for row in search.model.rows[:60])
    search.ask("ateş", "emoji")
    assert wait(qt, lambda: search.model.rows[0]["icon"].startswith("file:"))


class Player:
    def __init__(self, playing):
        self.state = {"title": "Song", "artist": "Band", "playing": playing}
        self.done = []

    def toggle(self):
        self.done.append("toggle")

    def next(self):
        self.done.append("next")

    def previous(self):
        self.done.append("previous")


def test_what_plays_through_melodium_or_the_media_keys(make, qt):
    search, fake = make()
    search.ask("sonraki", "all")
    assert keys(search)[0] == "media:next" and search.model.rows[0]["subtitle"] == "Medya"
    search.run("media:next", False)
    search.ask("duraklat", "all")
    search.run("media:pause", False)
    assert [d for d in fake.done if d[0] == "media_key"] == [("media_key", 0xB0), ("media_key", 0xB3)]
    search.ask("o", "all")
    assert not any(k.startswith("media:") for k in keys(search))  # one letter acts on nothing

    melodium = Neighbour(player=Player(playing=True))
    search, fake = make(language="en", neighbours={"melodium": melodium})
    search.ask("pause", "all")
    assert keys(search)[0] == "media:pause" and search.model.rows[0]["subtitle"] == "Song · Band"
    search.run("media:play", False)  # it already plays: nothing to do
    search.run("media:pause", False)
    search.run("media:previous", False)
    assert melodium.player.done == ["toggle", "previous"]
    assert not any(d[0] == "media_key" for d in fake.done)


class Mixer:
    def __init__(self, volume=84, muted=False):
        self._volume, self._muted = volume, muted
        self.done = []

    def volume(self):
        return self._volume

    def muted(self):
        return self._muted

    def setVolume(self, key, value):
        self.done.append(("volume", key, value))

    def setMuted(self, key, on):
        self.done.append(("muted", key, on))


def test_the_volume_through_sonium_or_the_mute_key(make, qt):
    search, fake = make()
    search.ask("ses 40", "all")
    assert not any(k.startswith("volume:set") for k in keys(search))  # setting a number needs Sonium
    search.ask("sessiz", "all")
    assert keys(search)[0] == "volume:mute" and search.model.rows[0]["title"] == "Sessizi aç ya da kapat"
    search.run("volume:mute", False)
    assert ("media_key", 0xAD) in fake.done

    sonium = Neighbour(mixer=Mixer(muted=True))
    search, fake = make(neighbours={"sonium": sonium})
    search.ask("ses 40", "all")
    assert keys(search)[0] == "volume:set:40" and search.model.rows[0]["title"] == "Sesi %40 yap" and search.model.rows[0]["subtitle"] == "Sonium · şu an %84"
    search.run("volume:set:40", False)
    search.ask("sesi aç", "all")
    assert keys(search)[0] == "volume:mute" and search.model.rows[0]["title"] == "Sesi aç"
    search.run("volume:mute", False)
    assert sonium.mixer.done == [("volume", "master", 40), ("muted", "master", False), ("muted", "master", False)]
    assert not any(d[0] == "media_key" for d in fake.done)
    loud = Neighbour(mixer=Mixer(muted=False))
    search, _ = make(neighbours={"sonium": loud})
    search.ask("sesi aç", "all")
    assert "volume:mute" not in keys(search)  # it is already on
    search.ask("sessiz", "all")
    assert keys(search)[0] == "volume:mute" and search.model.rows[0]["title"] == "Sessize al"


class Gubernium:
    def __init__(self, dark=True):
        self._dark = dark
        self.radios = {"wifi": {"has": True, "on": True}, "bt": {"has": True, "on": False}}
        self.done = []

    def radio(self, which):
        return dict(self.radios[which])

    def turn_radio(self, which, on):
        self.done.append(("turn", which, on))

    def dark(self):
        return self._dark

    def set_dark(self, on):
        self.done.append(("dark", on))

    def set_brightness(self, percent):
        self.done.append(("brightness", percent))


def test_quick_settings_only_with_gubernium(make, qt):
    search, _ = make()
    search.ask("parlaklık 50", "all")
    assert not any(k.startswith("quick:") for k in keys(search))
    gubernium = Gubernium()
    search, _ = make(neighbours={"gubernium": gubernium})
    search.ask("parlaklık 50", "all")
    assert keys(search)[0] == "quick:brightness:50" and search.model.rows[0]["title"] == "Parlaklığı %50 yap"
    search.run("quick:brightness:50", False)
    search.ask("wifi", "all")
    assert keys(search)[0] == "quick:wifi" and search.model.rows[0]["title"] == "Wi-Fi'ı kapat"
    search.run("quick:wifi", False)
    search.ask("bluetooth", "all")
    assert keys(search)[0] == "quick:bt" and search.model.rows[0]["title"] == "Bluetooth'u aç"
    search.run("quick:bt", False)
    search.ask("koyu mod", "all")
    assert keys(search)[0] == "quick:dark" and search.model.rows[0]["title"] == "Açık moda geç"
    search.run("quick:dark", False)
    assert gubernium.done == [("brightness", 50), ("turn", "wifi", False), ("turn", "bt", True), ("dark", False)]


def test_another_question_puts_every_row_in_its_place_without_moving_it():
    rows = Rows()
    moved, seen = [], []
    rows.rowsAboutToBeMoved.connect(lambda *a: moved.append(1))
    rows.rowsInserted.connect(lambda parent, first, last: seen.append(("in", first, last)))
    rows.rowsRemoved.connect(lambda parent, first, last: seen.append(("out", first, last)))
    make = lambda *names: [{"key": n, "title": n} for n in names]
    rows.replace(make("a", "b", "c", "d"))
    rows.replace(make("d", "a"))
    rows.replace(make("x", "d", "a"))
    assert [r["key"] for r in rows.rows] == ["x", "d", "a"]
    assert not moved and seen == [("in", 0, 3), ("out", 2, 3), ("in", 2, 2)]
