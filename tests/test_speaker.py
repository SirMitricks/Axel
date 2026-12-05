from types import SimpleNamespace

import pytest

from core.speaker import Speaker, pick_voice

IRINA = SimpleNamespace(id=r"HKEY_LOCAL_MACHINE\...\TTS_MS_RU-RU_IRINA_11.0",
                        name="Microsoft Irina Desktop - Russian", languages=[])
ZIRA = SimpleNamespace(id=r"HKEY_LOCAL_MACHINE\...\TTS_MS_EN-US_ZIRA_11.0",
                       name="Microsoft Zira Desktop - English (United States)", languages=[])


class FakeEngine:
    def __init__(self, log, fail=False):
        self.log, self.fail = log, fail

    def say(self, text):
        self.log.append(("say", text))
        if self.fail:
            raise RuntimeError("boom")


class FakeListener:
    def __init__(self, log):
        self.log = log

    def pause(self):
        self.log.append("pause")

    def resume(self):
        self.log.append("resume")


def test_pick_voice_prefers_russian():
    assert pick_voice([ZIRA, IRINA]) is IRINA


def test_pick_voice_by_name():
    assert pick_voice([IRINA, ZIRA], "zira") is ZIRA


def test_pick_voice_unknown_name_falls_back_to_russian():
    assert pick_voice([ZIRA, IRINA], "pavel-nope") is IRINA


def test_pick_voice_none():
    assert pick_voice([ZIRA]) is None


def test_say_pauses_listener():
    log = []
    sp = Speaker(engine=FakeEngine(log), listener=FakeListener(log), tail_pause=0)
    sp.say("Привет")
    assert log == ["pause", ("say", "Привет"), "resume"]


def test_say_resumes_on_error():
    log = []
    sp = Speaker(engine=FakeEngine(log, fail=True), listener=FakeListener(log), tail_pause=0)
    with pytest.raises(RuntimeError):
        sp.say("x")
    assert log[-1] == "resume"


def test_say_empty_is_noop():
    log = []
    Speaker(engine=FakeEngine(log), listener=FakeListener(log)).say("  ")
    assert log == []
