import array
import json
from types import SimpleNamespace

import pytest

from core.recognizer import Recognizer
from core.whisper_stt import (WhisperRecognizer, WhisperTranscriber, is_hallucination,
                              make_recognizer, normalize_whisper_text)


def loud(n=4000):
    return array.array("h", [3000, -3000] * (n // 2)).tobytes()


def quiet(n=4000):
    return bytes(n * 2)


class FakeVosk:
    """Конец фразы после чанка-тишины, если до него была речь."""

    def __init__(self, *_):
        self.heard = False
        self.partial = ""

    def AcceptWaveform(self, data):
        is_loud = any(data)
        if is_loud:
            self.heard = True
            self.partial = "стим"
            return False
        if self.heard:
            self.heard = False
            return True
        return False

    def Result(self):
        p, self.partial = self.partial, ""
        return json.dumps({"text": p})

    def PartialResult(self):
        return json.dumps({"partial": self.partial})

    def FinalResult(self):
        return self.Result()

    def Reset(self):
        self.heard, self.partial = False, ""


class FakeTranscriber:
    def __init__(self, text="Запусти Steam.", fail=False):
        self.text, self.fail, self.calls = text, fail, []

    def transcribe(self, pcm, sample_rate=16000):
        self.calls.append(len(pcm))
        if self.fail:
            raise RuntimeError("boom")
        return self.text


def make(tr):
    return WhisperRecognizer(object(), tr, recognizer_factory=FakeVosk)


def test_normalize():
    assert normalize_whisper_text("Открой README.md.") == "открой readme.md"
    assert normalize_whisper_text("Аксель, запусти «VS Code»!") == "аксель запусти vs code"
    assert normalize_whisper_text("Перенеси папку backend-2 — на флешку…") == "перенеси папку backend-2 на флешку"


def test_hallucination():
    assert is_hallucination("Продолжение следует...")
    assert not is_hallucination("Открой Steam")


def test_whisper_replaces_vosk_text():
    tr = FakeTranscriber()
    r = make(tr)
    assert r.accept(loud()) is None
    assert r.partial() == "стим"  # для WakeLoop частичный текст по-прежнему от Vosk
    assert r.accept(loud()) is None
    assert r.accept(quiet()) == "запусти steam"
    assert tr.calls == [3 * 8000]  # Whisper получил всю фразу


def test_recognize_once_uses_whisper():
    r = make(FakeTranscriber("Открой диск N."))
    assert r.recognize_once([quiet(), loud(), loud(), quiet()]) == "открой диск n"


def test_quiet_audio_skips_whisper():
    tr = FakeTranscriber()
    r = make(tr)
    r.accept(quiet())
    assert r.final() == ""
    assert tr.calls == []


def test_whisper_error_falls_back_to_vosk():
    r = make(FakeTranscriber(fail=True))
    r.accept(loud())
    assert r.accept(quiet()) == "стим"


def test_hallucination_dropped():
    r = make(FakeTranscriber("Субтитры сделал DimaTorzok"))
    r.accept(loud())
    assert r.accept(quiet()) == ""


def test_reset_clears_buffer():
    tr = FakeTranscriber()
    r = make(tr)
    r.accept(loud())
    r.reset()
    r.accept(loud())
    r.accept(quiet())
    assert tr.calls == [2 * 8000]


def test_buffer_capped():
    tr = FakeTranscriber()
    r = WhisperRecognizer(object(), tr, recognizer_factory=FakeVosk, max_seconds=0.5)
    for _ in range(10):
        r.accept(loud())
    r.accept(quiet())
    assert tr.calls == [16000]


def test_transcriber_converts_audio():
    np = pytest.importorskip("numpy")
    seen = {}

    class Model:
        def __init__(self, name, **kw):
            seen["init"] = (name, kw)

        def transcribe(self, audio, **kw):
            seen["audio"], seen["kw"] = audio, kw
            return [SimpleNamespace(text=" Открой ", no_speech_prob=0.1),
                    SimpleNamespace(text="мусор", no_speech_prob=0.9)], None

    t = WhisperTranscriber("small", threads=2, model_factory=Model, download_root="m")
    out = t.transcribe(array.array("h", [16384, -16384]).tobytes())
    assert out == "Открой"
    assert seen["init"] == ("small", dict(device="cpu", compute_type="int8", cpu_threads=2, download_root="m"))
    assert seen["audio"].dtype == np.float32 and seen["audio"][0] == 0.5
    assert seen["kw"]["language"] == "ru" and "Steam" in seen["kw"]["initial_prompt"]


def test_make_recognizer_choice(monkeypatch):
    import core.whisper_stt as w

    def fake_init(self, model, sample_rate=16000, **kw):
        self._rec, self.sample_rate = FakeVosk(), sample_rate

    monkeypatch.setattr(w.Recognizer, "__init__", fake_init)
    cfg = {"audio": {"sample_rate": 16000}}
    assert type(make_recognizer(cfg, object())) is Recognizer

    whisper_cfg = {**cfg, "stt": {"engine": "whisper", "whisper": {"model": "small"}}}
    monkeypatch.setattr(w, "WhisperTranscriber", lambda **kw: FakeTranscriber())
    assert isinstance(make_recognizer(whisper_cfg, object()), WhisperRecognizer)

    def broken(**kw):
        raise ImportError("No module named 'faster_whisper'")

    monkeypatch.setattr(w, "WhisperTranscriber", broken)
    assert type(make_recognizer(whisper_cfg, object())) is Recognizer


# --- Groq ---------------------------------------------------------------------

class FakeResp:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, *responses):
        self.headers, self.calls, self.responses = {}, [], list(responses)

    def post(self, url, data, files, timeout):
        self.calls.append((url, dict(data), files["file"][0], timeout))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_groq_request_and_text():
    from core.whisper_stt import GroqTranscriber

    sess = FakeSession(FakeResp({"language": "russian", "text": "Открой Steam.",
                                 "segments": [{"text": " Открой Steam.", "no_speech_prob": 0.01}]}))
    t = GroqTranscriber("KEY", session=sess)
    assert t.transcribe(loud()) == "Открой Steam."
    assert sess.headers["Authorization"] == "Bearer KEY"
    url, data, fname, timeout = sess.calls[0]
    assert url.endswith("/audio/transcriptions") and fname == "command.wav"
    assert data["model"] == "whisper-large-v3-turbo" and "language" not in data
    assert "Steam" in data["prompt"] and t.last_language == "ru"


def test_groq_english_kept():
    from core.whisper_stt import GroqTranscriber

    sess = FakeSession(FakeResp({"language": "english", "text": "Open Steam."}))
    t = GroqTranscriber("KEY", session=sess)
    assert t.transcribe(loud()) == "Open Steam."
    assert t.last_language == "en" and len(sess.calls) == 1


def test_groq_retries_with_russian_on_other_language():
    from core.whisper_stt import GroqTranscriber

    sess = FakeSession(FakeResp({"language": "ukrainian", "text": "Відкрий"}),
                       FakeResp({"language": "russian", "text": "Открой"}))
    t = GroqTranscriber("KEY", session=sess)
    assert t.transcribe(loud()) == "Открой"
    assert sess.calls[1][1]["language"] == "ru"


def test_groq_network_error_falls_back_to_vosk():
    from core.whisper_stt import GroqTranscriber

    t = GroqTranscriber("KEY", session=FakeSession(ConnectionError("нет сети")))
    r = WhisperRecognizer(object(), t, recognizer_factory=FakeVosk)
    r.accept(loud())
    assert r.accept(quiet()) == "стим"


def test_groq_requires_key():
    from core.whisper_stt import GroqTranscriber

    with pytest.raises(ValueError):
        GroqTranscriber("", session=FakeSession())


def test_make_recognizer_groq(monkeypatch):
    import core.whisper_stt as w

    def fake_init(self, model, sample_rate=16000, **kw):
        self._rec, self.sample_rate = FakeVosk(), sample_rate

    monkeypatch.setattr(w.Recognizer, "__init__", fake_init)
    cfg = {"audio": {"sample_rate": 16000}, "stt": {"engine": "groq"}}
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert type(make_recognizer(cfg, object())) is Recognizer  # нет ключа → Vosk
    monkeypatch.setenv("GROQ_API_KEY", "KEY")
    monkeypatch.setattr(w, "GroqTranscriber", lambda key, **kw: FakeTranscriber())
    assert isinstance(make_recognizer(cfg, object()), WhisperRecognizer)


# --- Yandex SpeechKit ---------------------------------------------------------

class FakeYResp:
    def __init__(self, payload, status=200):
        self.payload, self.status_code, self.text = payload, status, str(payload)

    def json(self):
        return self.payload


class FakeYSession:
    def __init__(self, *responses):
        self.headers, self.calls, self.responses = {}, [], list(responses)

    def post(self, url, params, data, timeout):
        self.calls.append((url, dict(params), len(data), timeout))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_yandex_request():
    from core.whisper_stt import YandexTranscriber

    sess = FakeYSession(FakeYResp({"result": "открой папку загрузки"}))
    t = YandexTranscriber("KEY", session=sess)
    assert t.transcribe(loud()) == "открой папку загрузки"
    assert sess.headers["Authorization"] == "Api-Key KEY"
    url, params, size, _ = sess.calls[0]
    assert url.endswith("/speech/v1/stt:recognize")
    assert params["lang"] == "ru-RU" and params["format"] == "lpcm"
    assert params["sampleRateHertz"] == "16000" and size == 8000


def test_yandex_error_falls_back_to_vosk():
    from core.whisper_stt import YandexTranscriber

    sess = FakeYSession(FakeYResp({"error_code": "UNAUTHORIZED"}, status=401))
    r = WhisperRecognizer(object(), YandexTranscriber("KEY", session=sess), recognizer_factory=FakeVosk)
    r.accept(loud())
    assert r.accept(quiet()) == "стим"


def test_make_recognizer_yandex(monkeypatch):
    import core.whisper_stt as w

    def fake_init(self, model, sample_rate=16000, **kw):
        self._rec, self.sample_rate = FakeVosk(), sample_rate

    monkeypatch.setattr(w.Recognizer, "__init__", fake_init)
    cfg = {"audio": {"sample_rate": 16000}, "stt": {"engine": "yandex"}}
    monkeypatch.delenv("YANDEX_SPEECHKIT_API_KEY", raising=False)
    assert type(make_recognizer(cfg, object())) is Recognizer
    monkeypatch.setenv("YANDEX_SPEECHKIT_API_KEY", "KEY")
    r = make_recognizer(cfg, object())
    assert isinstance(r, WhisperRecognizer) and isinstance(r.transcriber, w.YandexTranscriber)


# --- Google (бесплатный) ------------------------------------------------------

def test_google_free(monkeypatch):
    sr = pytest.importorskip("speech_recognition")
    from core.whisper_stt import GoogleFreeTranscriber

    calls = []

    class FakeSR:
        def __init__(self, result):
            self.result = result

        def recognize_google(self, audio, language):
            calls.append((audio.sample_rate, audio.sample_width, language, len(audio.frame_data)))
            if isinstance(self.result, Exception):
                raise self.result
            return self.result

    t = GoogleFreeTranscriber(recognizer=FakeSR("открой Steam"))
    assert t.transcribe(loud()) == "открой Steam"
    assert calls[0] == (16000, 2, "ru-RU", 8000)

    assert GoogleFreeTranscriber(recognizer=FakeSR(sr.UnknownValueError())).transcribe(loud()) == ""

    t = GoogleFreeTranscriber(recognizer=FakeSR(sr.RequestError("нет сети")))
    r = WhisperRecognizer(object(), t, recognizer_factory=FakeVosk)
    r.accept(loud())
    assert r.accept(quiet()) == "стим"  # ошибка сервиса → текст Vosk
