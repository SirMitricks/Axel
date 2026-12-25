"""Проверка собранного Axel без микрофона и окна: Axel.exe --selftest отчёт.json.

Говорит фразу голосом Silero (в память, без звука), распознаёт её через Vosk и
проверяет, что в сборку попали все нужные библиотеки. Нужна после сборки
установщика: в окне такие ошибки незаметны, Axel молча берёт запасной вариант.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any, Callable

PHRASE = "открой браузер"


def _models() -> str:
    from core.config import load_config, resolve_path
    from core.recognizer import load_model
    from main import EN_MODEL_DEFAULT
    cfg = load_config()["vosk"]
    load_model(resolve_path(cfg["model_path"]))
    load_model(resolve_path(cfg.get("en_model_path", EN_MODEL_DEFAULT)))
    return "ru, en"


def _speech(lang: str, text: str):
    from core.config import PROJECT_ROOT, load_config
    from core.speaker import FallbackEngine, engine_from_config
    engine = engine_from_config(load_config()["tts"], PROJECT_ROOT)
    if not isinstance(engine, FallbackEngine):
        raise RuntimeError("Silero не загрузился, Axel взял голос Windows")
    audio = engine.primary.synthesize(text, lang)
    if len(audio) == 0:
        raise RuntimeError("пустой звук")
    return audio, engine.primary.sample_rate


def _roundtrip() -> str:
    import numpy as np
    from vosk import KaldiRecognizer

    from core.config import load_config, resolve_path
    from core.recognizer import load_model
    audio, rate = _speech("ru", PHRASE)
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    rec = KaldiRecognizer(load_model(resolve_path(load_config()["vosk"]["model_path"])), rate)
    rec.AcceptWaveform(pcm)
    text = json.loads(rec.FinalResult())["text"]
    if text != PHRASE:
        raise RuntimeError(f"сказал «{PHRASE}», распознал «{text}»")
    return text


def _english() -> str:
    audio, rate = _speech("en", "Hello, I am Axel")
    return f"{len(audio) / rate:.1f} с"


def _windows_voices() -> str:
    from core.speaker import default_engine
    return ", ".join(name for name, _ in default_engine().voices())


def _libraries() -> str:
    import comtypes  # noqa: F401
    import psutil  # noqa: F401
    import sounddevice
    import speech_recognition  # noqa: F401
    from pycaw.pycaw import AudioUtilities  # noqa: F401
    return f"звуковых устройств: {len(sounddevice.query_devices())}"


def _resources() -> str:
    from commands.files import TEMPLATES
    from gui import theme
    need = [TEMPLATES / "empty.docx", theme.APP_SVG, *(theme.FONTS / f"{n}.ttf" for n in
            ("Unbounded-Medium", "GolosText-Regular"))]
    missing = [str(p) for p in need if not Path(p).is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return "шаблоны, значки, шрифты"


CHECKS: list[tuple[str, Callable[[], str]]] = [
    ("модели Vosk", _models), ("Silero → Vosk", _roundtrip), ("Silero по-английски", _english),
    ("голоса Windows", _windows_voices), ("библиотеки", _libraries), ("файлы окна", _resources),
]


def run(report: str | Path) -> int:
    from core import paths
    from core.version import VERSION
    results: dict[str, Any] = {}
    ok = True
    for name, check in CHECKS:
        try:
            results[name] = {"ok": True, "info": check()}
        except Exception:
            ok = False
            results[name] = {"ok": False, "info": traceback.format_exc()}
    data = {"ok": ok, "version": VERSION, "installed": paths.is_installed(), "python": sys.version.split()[0],
            "app_dir": str(paths.app_dir()), "user_dir": str(paths.user_dir()), "checks": results}
    Path(report).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if ok else 1
