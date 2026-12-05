import json

import pytest

from core import recognizer as rmod
from core.recognizer import ModelNotFoundError, Recognizer, load_model


def c(s):
    return s.encode()


class FakeKaldi:
    """Скрипт: каждый чанк — b"" (тишина), c("p:<текст>") (частичный)
    или c("f:<текст>") (конец фразы)."""

    def __init__(self, *_):
        self.partial = ""
        self.result = ""
        self.resets = 0

    def AcceptWaveform(self, data):
        kind, _, text = data.decode().partition(":")
        if kind == "f":
            self.result, self.partial = text, ""
            return True
        if kind == "p":
            self.partial = text
        return False

    def Result(self):
        r, self.result = self.result, ""
        return json.dumps({"text": r})

    def PartialResult(self):
        return json.dumps({"partial": self.partial})

    def FinalResult(self):
        r, self.partial = self.partial, ""
        return json.dumps({"text": r})

    def Reset(self):
        self.partial = self.result = ""
        self.resets += 1


class Clock:
    def __init__(self, step=1.0):
        self.t, self.step = 0.0, step

    def __call__(self):
        self.t += self.step
        return self.t


def make(clock=None):
    return Recognizer(object(), 16000, recognizer_factory=FakeKaldi, clock=clock or Clock())


def test_accept_partial_reset():
    r = make()
    assert r.accept(c("p:Привет")) is None
    assert r.partial() == "привет"
    assert r.accept(c("f:Привет Мир")) == "привет мир"
    r.accept(c("p:что-то"))
    r.reset()
    assert r.partial() == ""


def test_recognize_once_returns_phrase():
    r = make()
    assert r.recognize_once([b"", c("p:открой"), c("f:открой браузер")]) == "открой браузер"


def test_recognize_once_skips_empty_results():
    r = make()
    assert r.recognize_once([b"f:", b"", c("f:который час")]) == "который час"


def test_recognize_once_timeout_without_speech():
    r = make(Clock(step=1.0))
    chunks = iter([b""] * 100)
    assert r.recognize_once(chunks, timeout=3) == ""
    assert len(list(chunks)) > 90  # остановился рано, не дочитал поток


def test_recognize_once_no_timeout_once_speaking():
    # речь началась — timeout на начало речи больше не действует
    r = make(Clock(step=1.0))
    chunks = [c("p:раз")] + [c("p:раз два")] * 5 + [c("f:раз два три")]
    assert r.recognize_once(chunks, timeout=2) == "раз два три"


def test_recognize_once_max_seconds_returns_partial():
    r = make(Clock(step=1.0))
    chunks = [c("p:очень длинная")] * 50
    assert r.recognize_once(chunks, max_seconds=5) == "очень длинная"


def test_recognize_once_stream_ends():
    r = make()
    assert r.recognize_once([c("p:недоска")]) == "недоска"
    assert r.recognize_once([]) == ""


def test_load_model_missing(tmp_path):
    with pytest.raises(ModelNotFoundError, match="download_model"):
        load_model(tmp_path / "no-model")


def test_load_model_cached(tmp_path, monkeypatch):
    (tmp_path / "am").mkdir()
    created = []

    class FakeVosk:
        @staticmethod
        def SetLogLevel(_):
            pass

        class Model:
            def __init__(self, path):
                created.append(path)

    monkeypatch.setitem(__import__("sys").modules, "vosk", FakeVosk)
    monkeypatch.setattr(rmod, "_models", {})
    m1 = load_model(tmp_path)
    m2 = load_model(str(tmp_path))
    assert m1 is m2 and len(created) == 1
