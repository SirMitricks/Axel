import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import extras  # noqa: E402
from commands.numparse import numbers  # noqa: E402
from commands.phrases import PHRASES  # noqa: E402
from core import dispatcher  # noqa: E402
from core.dispatcher import detect, respond  # noqa: E402


@pytest.mark.parametrize("text,value", [
    ("двадцать пять", 25), ("сто двадцать три", 123), ("две тысячи двадцать шесть", 2026),
    ("одного", 1), ("ста", 100), ("ten", 10), ("twenty five", 25), ("42", 42),
])
def test_numbers(text, value):
    assert numbers(text)[0][0] == value


@pytest.mark.parametrize("text,seconds", [
    ("поставь таймер на десять минут", 600), ("таймер на минуту", 60), ("засеки полчаса", 1800),
    ("таймер на один час двадцать минут", 4800), ("таймер на пять минут тридцать секунд", 330),
    ("set a timer for ten minutes", 600), ("set a timer for a minute", 60), ("таймер на час", 3600),
])
def test_duration(text, seconds):
    assert extras.parse_duration(text) == seconds


def test_timer_rings_through_notifier(monkeypatch):
    heard = []
    dispatcher.set_notifier(lambda reply: heard.append(reply))
    started = []

    class FakeTimer:
        def __init__(self, seconds, fn):
            self.seconds, self.fn, self.daemon = seconds, fn, False
            started.append(self)

        def start(self):
            pass

        def cancel(self):
            pass
    monkeypatch.setattr(extras.threading, "Timer", FakeTimer)
    reply = respond("поставь таймер на пять минут")
    assert "5 минут" in reply.text and "пять минут" in reply.to_speak
    assert started[0].seconds == 300
    started[0].fn()
    assert heard and heard[0].lang == "ru"
    respond("отмени таймер")


def test_coin_dice_random():
    assert respond("подбрось монетку").text in PHRASES["ru"]["coin_heads"] + PHRASES["ru"]["coin_tails"]
    reply = respond("брось кубик")
    assert any(str(n) in reply.text for n in range(1, 7)) and not any(c.isdigit() for c in reply.to_speak)
    for _ in range(20):
        reply = respond("случайное число от одного до десяти")
        n = int("".join(c for c in reply.text if c.isdigit()))
        assert 1 <= n <= 10


@pytest.mark.parametrize("phrase,intent", [
    ("что ты умеешь", "abilities"), ("отмени таймер", "timer_cancel"),
    ("сколько осталось", "timer_left"), ("случайное число", "random"),
    ("запусти клод код", "open_app"), ("перенеси папку курсовая на флешку", "file_op"),
    ("удали файл отчет", "file_op"),
])
def test_intents(phrase, intent):
    assert detect(phrase)[0].name == intent


def test_claude_code_opens_claude():
    from commands import apps
    assert apps.find_app("запусти клод код", apps.DEFAULT_APPS)["process"] == "claude.exe"


def test_timer_grammar(monkeypatch):
    class FakeTimer:
        def __init__(self, s, fn):
            self.fn, self.daemon = fn, False
            FakeTimer.last = self

        def start(self):
            pass

        def cancel(self):
            pass
    monkeypatch.setattr(extras.threading, "Timer", FakeTimer)
    heard = []
    dispatcher.set_notifier(lambda r: heard.append(r))
    reply = respond("поставь таймер на одну минуту")
    assert "1 минуту" in reply.text and "одну минуту" in reply.to_speak
    assert "минута" not in reply.text
    FakeTimer.last.fn()
    assert "прошло" not in heard[0].text and not any(c.isdigit() for c in heard[0].to_speak)
    reply = respond("таймер на двадцать одну секунду")
    assert "двадцать одну секунду" in reply.to_speak
    respond("отмени таймер")


def test_claude_code_beats_vs_code():
    from commands import apps
    launched = []
    import pytest as _p  # noqa
    mp = _p.MonkeyPatch()
    mp.setattr(apps, "_launch", lambda app: launched.append(app["process"]) or True)
    try:
        respond("запусти клад код", {"names": "claude code"})
        respond("запусти код", {"names": "claude code"})
        respond("запусти вс код")
    finally:
        mp.undo()
    assert launched == ["claude.exe", "claude.exe", "Code.exe"]
