"""Проверка на настоящей модели: Windows-голос говорит фразу в WAV,
Vosk её распознаёт. Запускается только на Windows, когда модель скачана
и есть русский голос; иначе тест пропускается."""
import sys

import pytest

from core.config import load_config, resolve_path

MODEL = resolve_path(load_config()["vosk"]["model_path"])

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="нужны голоса Windows"),
    pytest.mark.skipif(not (MODEL / "am").is_dir(), reason="модель Vosk не скачана"),
]


def test_tts_to_vosk_roundtrip(tmp_path):
    pyttsx3 = pytest.importorskip("pyttsx3")
    from core.recognizer import load_model, recognize_wav
    from core.speaker import pick_voice

    engine = pyttsx3.init()
    voice = pick_voice(list(engine.getProperty("voices")))
    if voice is None:
        pytest.skip("нет русского голоса")
    engine.setProperty("voice", voice.id)
    engine.setProperty("rate", 150)
    wav = tmp_path / "phrase.wav"
    engine.save_to_file("открой браузер", str(wav))
    engine.runAndWait()

    text = recognize_wav(load_model(MODEL), wav)
    assert "открой" in text and "браузер" in text
