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

    def say(self, text, lang="ru"):
        self.log.append(("say", text) if lang == "ru" else ("say", text, lang))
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


# --- языки ------------------------------------------------------------------

def test_pick_voice_english():
    assert pick_voice([IRINA, ZIRA], lang="en") is ZIRA


def test_speaker_passes_lang():
    log = []
    Speaker(engine=FakeEngine(log), tail_pause=0).say("Hello", lang="en")
    assert log == [("say", "Hello", "en")]


def test_sapi_engine_switches_voice_by_lang(monkeypatch):
    from core.speaker import SapiEngine

    FakeSpVoice.instances = []
    _fake_comtypes(monkeypatch)
    eng = SapiEngine(voice="Pavel")
    sp_voices = []

    eng.say("привет")
    sp = FakeSpVoice.instances[0]
    sp_voices.append(sp.Voice.GetDescription())
    eng.say("hello", lang="en")
    sp_voices.append(sp.Voice.GetDescription())
    eng.say("пока")
    sp_voices.append(sp.Voice.GetDescription())
    assert sp_voices == ["Microsoft Pavel - Russian (Russia)",
                         "Microsoft Zira Desktop - English",
                         "Microsoft Pavel - Russian (Russia)"]


# --- Silero -------------------------------------------------------------------

class FakeSileroModel:
    def __init__(self, name):
        self.name = name
        self.calls = []

    def apply_tts(self, text, speaker, sample_rate, **options):
        self.calls.append((text, speaker, sample_rate))
        self.options = options
        return [0.5, -0.5]


class FakeAudio(list):
    def __mul__(self, k):
        return FakeAudio(x * k for x in self)


def make_silero(tmp_path, played, loaded, **kw):
    from core.speaker import SileroEngine

    def loader(path, url):
        loaded.append((path, url))
        return FakeSileroModel(path.stem)

    return SileroEngine(
        languages={"ru": {"model": "v5_5_ru", "speaker": "aidar"},
                   "en": {"model": "v3_en", "speaker": "en_0"}},
        model_dir=tmp_path, sample_rate=24000, threads=0,
        loader=loader, player=lambda audio, sr: played.append((audio, sr)), **kw)


def test_silero_load_and_say(tmp_path):
    played, loaded = [], []
    eng = make_silero(tmp_path, played, loaded)
    eng.load()
    assert [p.name for p, _ in loaded] == ["v5_5_ru.pt", "v3_en.pt"]
    assert loaded[0][1] == "https://models.silero.ai/models/tts/ru/v5_5_ru.pt"
    assert loaded[1][1] == "https://models.silero.ai/models/tts/en/v3_en.pt"
    eng.say("привет")
    eng.say("hello", lang="en")
    assert played == [([0.5, -0.5], 24000), ([0.5, -0.5], 24000)]
    assert eng._models["ru"].calls == [("привет", "aidar", 24000)]
    assert eng._models["en"].calls == [("hello", "en_0", 24000)]
    eng.load()
    assert len(loaded) == 2  # модели не грузятся повторно


def test_silero_volume(tmp_path):
    played = []
    from core.speaker import SileroEngine

    class M:
        def apply_tts(self, text, speaker, sample_rate):
            return FakeAudio([1.0, -1.0])

    eng = SileroEngine(languages={"ru": {"model": "m", "speaker": "aidar"}}, model_dir=tmp_path,
                       threads=0, volume=0.5, loader=lambda p, u: M(),
                       player=lambda a, sr: played.append(a))
    eng.say("x")
    assert played == [[0.5, -0.5]]


def test_silero_unknown_lang_raises(tmp_path):
    eng = make_silero(tmp_path, [], [])
    with pytest.raises(ValueError):
        eng.say("hola", lang="es")


def test_fallback_engine(tmp_path):
    from core.speaker import FallbackEngine

    log = []

    class Broken:
        def supports(self, lang):
            return lang == "ru"

        def say(self, text, lang="ru"):
            raise RuntimeError("нет звука")

    eng = FallbackEngine(Broken(), FakeEngine(log))
    eng.say("привет")
    eng.say("hello", lang="en")
    assert log == [("say", "привет"), ("say", "hello", "en")]


def test_engine_from_config_sapi(monkeypatch):
    from core import speaker

    monkeypatch.setattr(speaker.sys, "platform", "win32")
    eng = speaker.engine_from_config({"engine": "sapi", "voice": "Pavel", "voice_en": "Zira"})
    assert isinstance(eng, speaker.SapiEngine)
    assert eng.wanted == {"ru": "Pavel", "en": "Zira"}


def test_engine_from_config_silero_without_torch_falls_back(monkeypatch, tmp_path):
    import sys

    from core import speaker

    monkeypatch.setattr(speaker.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "torch", None)  # import torch → ImportError
    eng = speaker.engine_from_config({"engine": "silero", "voice": "Pavel"}, root=tmp_path)
    assert isinstance(eng, speaker.SapiEngine)


def test_engine_from_config_silero_ok(monkeypatch, tmp_path):
    from core import speaker

    loaded = []
    monkeypatch.setattr(speaker.sys, "platform", "win32")
    monkeypatch.setattr(speaker, "_silero_load", lambda p, u: loaded.append(p) or FakeSileroModel(p.stem))
    monkeypatch.setattr(speaker, "_sounddevice_play", lambda a, sr: None)
    eng = speaker.engine_from_config(
        {"engine": "silero", "silero": {"threads": 0, "model_dir": "models/silero"}}, root=tmp_path)
    assert isinstance(eng, speaker.FallbackEngine)
    assert isinstance(eng.primary, speaker.SileroEngine)
    assert loaded[0] == tmp_path / "models" / "silero" / "v5_5_ru.pt"


def test_silero_reads_numbers_as_words(tmp_path):
    played, loaded = [], []
    eng = make_silero(tmp_path, played, loaded)
    eng.say("Сейчас 20 часов 13 минут")
    eng.say("It is 3 pm", lang="en")
    assert eng._models["ru"].calls[0][0] == "Сейчас двадцать часов тринадцать минут"
    assert eng._models["en"].calls[0][0] == "It is three pm"


def test_silero_ru_accent_options(tmp_path):
    from core.speaker import RU_OPTIONS

    eng = make_silero(tmp_path, [], [])
    eng.say("замок")
    eng.say("lock", lang="en")
    assert eng._models["ru"].options == RU_OPTIONS
    assert eng._models["en"].options == {}


def test_silero_drops_unsupported_options(tmp_path):
    from core.speaker import SileroEngine

    calls = []

    class Old:
        def apply_tts(self, text, speaker, sample_rate):
            calls.append(text)
            return [0.0]

    eng = SileroEngine(languages={"ru": {"model": "m", "speaker": "aidar"}}, model_dir=tmp_path,
                       threads=0, loader=lambda p, u: Old(), player=lambda a, sr: None)
    eng.say("раз")
    eng.say("два")
    assert calls == ["раз", "два"]
    assert eng._options["ru"] == {}


def test_strip_stress_marks():
    from core.speaker import strip_stress_marks

    assert strip_stress_marks("Открываю з+амок, а не зам+ок") == "Открываю замок, а не замок"
    assert strip_stress_marks("2+2 и C++") == "2+2 и C++"


def test_sapi_strips_stress_marks(monkeypatch):
    from core.speaker import SapiEngine

    FakeSpVoice.instances = []
    _fake_comtypes(monkeypatch)
    SapiEngine().say("зам+ок")
    assert FakeSpVoice.instances[0].spoken == [("замок", 0)]


def test_silero_keeps_stress_marks(tmp_path):
    eng = make_silero(tmp_path, [], [])
    eng.say("зам+ок")
    assert eng._models["ru"].calls[0][0] == "зам+ок"


# --- мужской / женский голос ----------------------------------------------------

def test_apply_gender_female_sets_both_languages():
    from core.speaker import apply_gender

    tts = apply_gender({"engine": "silero", "gender": "female", "voice": "Pavel", "voice_en": "Mark"})
    langs = tts["silero"]["languages"]
    assert langs["ru"] == {"model": "v5_5_ru", "speaker": "kseniya"}
    assert langs["en"] == {"model": "v3_en", "speaker": "en_0"}
    assert (tts["voice"], tts["voice_en"]) == ("Irina", "Zira")


def test_apply_gender_male_and_custom_voices():
    from core.speaker import apply_gender

    src = {"gender": "male", "voices": {"male": {"en": "en_30"}},
           "silero": {"languages": {"ru": {"model": "v5_5_ru", "speaker": "xenia"},
                                    "en": {"model": "v3_en", "speaker": "en_0"}}}}
    tts = apply_gender(src)
    assert tts["silero"]["languages"]["ru"]["speaker"] == "aidar"
    assert tts["silero"]["languages"]["en"]["speaker"] == "en_30"
    assert (tts["voice"], tts["voice_en"]) == ("Pavel", "Zira")
    assert apply_gender({"gender": "male"})["silero"]["languages"]["en"]["speaker"] == "en_0"
    # исходный конфиг не меняется
    assert src["silero"]["languages"]["ru"]["speaker"] == "xenia"


def test_apply_gender_absent_or_unknown_keeps_config():
    from core.speaker import apply_gender

    tts = {"engine": "silero", "voice": "Pavel"}
    assert apply_gender(tts) is tts
    odd = {"gender": "robot", "voice": "Pavel"}
    assert apply_gender(odd) is odd


def test_engine_from_config_uses_gender(monkeypatch, tmp_path):
    from core import speaker

    monkeypatch.setattr(speaker.sys, "platform", "win32")
    monkeypatch.setattr(speaker, "_silero_load", lambda p, u: FakeSileroModel(p.stem))
    monkeypatch.setattr(speaker, "_sounddevice_play", lambda a, sr: None)
    eng = speaker.engine_from_config(
        {"engine": "silero", "gender": "female", "silero": {"threads": 0}}, root=tmp_path)
    assert eng.primary.languages["ru"]["speaker"] == "kseniya"
    assert eng.primary.languages["en"]["speaker"] == "en_0"
    assert eng.fallback.wanted == {"ru": "Irina", "en": "Zira"}
    eng.say("Hello", "en")
    assert eng.primary._models["en"].calls[-1][1] == "en_0"


def test_split_sentences_for_faster_first_sound():
    from core.speaker import split_sentences
    assert split_sentences("Создал презентацию «Новая». Папка: Рабочий стол на диске") == [
        "Создал презентацию «Новая».", "Папка: Рабочий стол на диске"]
    assert split_sentences("Привет! Как дела?") == ["Привет! Как дела?"]
    assert split_sentences("Число 2.5 больше двух") == ["Число 2.5 больше двух"]
