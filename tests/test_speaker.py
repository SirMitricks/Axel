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


def test_wpm_to_sapi_rate():
    from core.speaker import wpm_to_sapi_rate

    assert wpm_to_sapi_rate(180) == 0
    assert wpm_to_sapi_rate(150) == -2
    assert wpm_to_sapi_rate(1000) == 10
    assert wpm_to_sapi_rate(0) == -10


def test_default_engine_by_platform(monkeypatch):
    from core import speaker

    monkeypatch.setattr(speaker.sys, "platform", "win32")
    assert isinstance(speaker.default_engine(), speaker.SapiEngine)
    monkeypatch.setattr(speaker.sys, "platform", "linux")
    assert isinstance(speaker.default_engine(), speaker.Pyttsx3Engine)


class FakeToken:
    def __init__(self, desc):
        self.Id = "TOKEN_" + desc
        self._desc = desc

    def GetDescription(self):
        return self._desc


class FakeVoices:
    def __init__(self, tokens):
        self._t = tokens
        self.Count = len(tokens)

    def Item(self, i):
        return self._t[i]


class FakeSpVoice:
    instances = []

    def __init__(self):
        self.Voice = None
        self.Rate = self.Volume = None
        self.spoken = []
        FakeSpVoice.instances.append(self)

    def GetVoices(self):
        return FakeVoices([FakeToken("Microsoft Zira Desktop - English"),
                           FakeToken("Microsoft Irina Desktop - Russian")])

    def Speak(self, text, flags):
        self.spoken.append((text, flags))


def test_sapi_engine_speaks_every_phrase(monkeypatch):
    from core.speaker import SapiEngine

    FakeSpVoice.instances = []
    _fake_comtypes(monkeypatch, onecore=False)

    eng = SapiEngine(rate=150, volume=0.5)
    eng.say("раз")
    eng.say("два")
    sp = FakeSpVoice.instances[0]
    assert len(FakeSpVoice.instances) == 1
    assert sp.spoken == [("раз", 0), ("два", 0)]
    assert sp.Voice.GetDescription().startswith("Microsoft Irina")
    assert sp.Rate == -2 and sp.Volume == 50


class FakeCategory:
    def __init__(self):
        self.id = None

    def SetId(self, cat_id, create):
        self.id = cat_id

    def EnumerateTokens(self):
        assert "Speech_OneCore" in self.id
        return FakeVoices([FakeToken("Microsoft Irina - Russian (Russia)"),
                           FakeToken("Microsoft Pavel - Russian (Russia)")])


def _fake_comtypes(monkeypatch, onecore=True):
    import sys
    import types

    def create(name):
        if name == "SAPI.SpVoice":
            return FakeSpVoice()
        if name == "SAPI.SpObjectTokenCategory" and onecore:
            return FakeCategory()
        raise OSError("class not registered")

    client = types.SimpleNamespace(CreateObject=create)
    comtypes = types.ModuleType("comtypes")
    comtypes.CoInitialize = lambda: None
    comtypes.client = client
    monkeypatch.setitem(sys.modules, "comtypes", comtypes)
    monkeypatch.setitem(sys.modules, "comtypes.client", client)


def test_sapi_engine_finds_onecore_voice(monkeypatch):
    from core.speaker import SapiEngine

    FakeSpVoice.instances = []
    _fake_comtypes(monkeypatch)
    eng = SapiEngine(voice="Pavel")
    eng.say("привет")
    assert FakeSpVoice.instances[0].Voice.GetDescription().startswith("Microsoft Pavel")
    names = [n for n, _ in eng.voices()]
    assert "Microsoft Pavel - Russian (Russia)" in names
    assert "Microsoft Zira Desktop - English" in names


def test_sapi_engine_without_onecore(monkeypatch):
    from core.speaker import SapiEngine

    FakeSpVoice.instances = []
    _fake_comtypes(monkeypatch, onecore=False)
    eng = SapiEngine(voice="Pavel")  # Павла нет — берётся первый русский
    eng.say("привет")
    assert FakeSpVoice.instances[0].Voice.GetDescription().startswith("Microsoft Irina Desktop")
