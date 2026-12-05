"""Запуск run_assistant целиком на заглушках: ловит потерянные импорты и
опечатки в main.py после слияний веток (NameError и т. п.)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main  # noqa: E402


class _Listener:
    sample_rate = 16000

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Speaker:
    said = []

    def say(self, text, lang="ru"):
        self.said.append(text)


class _Detector:
    def __init__(self, *a, **k):
        self.words = ["аксель"]
        self.missing = []
        self.verifier = k.get("verifier")


class _Loop:
    instances = []

    def __init__(self, *a, **k):
        self.args, self.kwargs = a, k
        _Loop.instances.append(self)

    def run(self):
        pass

    def toggle_pause(self):
        pass

    def post(self, fn):
        pass


def test_run_assistant_starts(monkeypatch):
    monkeypatch.setattr(main, "load_model", lambda path: object())
    monkeypatch.setattr(main, "Listener", _Listener)
    monkeypatch.setattr(main.Speaker, "from_config", classmethod(lambda cls, *a, **k: _Speaker()))
    monkeypatch.setattr(main, "WakeWordDetector", _Detector)
    monkeypatch.setattr(main, "make_start_verifier", lambda *a, **k: (lambda chunks: True))
    monkeypatch.setattr(main, "Recognizer", lambda *a, **k: object())
    monkeypatch.setattr(main, "make_recognizer", lambda *a, **k: object())
    monkeypatch.setattr(main, "english_names", lambda m: ["steam"])
    monkeypatch.setattr(main, "WakeLoop", _Loop)
    monkeypatch.setattr(main, "start_hotkey", lambda *a, **k: None)
    cfg = main.load_config()
    assert main.run_assistant(cfg) == 0
    loop = _Loop.instances[-1]
    assert set(loop.kwargs["extra_recognizers"]) == {"en", "names"}
    assert _Speaker.said  # приветствие при запуске
