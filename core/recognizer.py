"""Офлайн распознавание русской речи через Vosk.

Вход: аудио-чанки 16 кГц, моно, int16 (их отдаёт core.listener.Listener).
Выход: распознанная фраза строкой в нижнем регистре.

Модель загружается один раз через load_model() и переиспользуется всеми
распознавателями (команды, слово активации и т.д.).
"""
from __future__ import annotations

import json
import logging
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Protocol

from core import paths

log = logging.getLogger(__name__)

MODELS_URL = "https://alphacephei.com/vosk/models"


class ModelNotFoundError(FileNotFoundError):
    """Папка с моделью Vosk не найдена или неполная."""


class _KaldiLike(Protocol):
    def AcceptWaveform(self, data: bytes) -> bool: ...
    def Result(self) -> str: ...
    def PartialResult(self) -> str: ...
    def FinalResult(self) -> str: ...
    def Reset(self) -> None: ...


_models: dict[Path, Any] = {}
_models_lock = threading.Lock()


def load_model(path: str | Path):
    """Загрузить модель Vosk (один раз на путь) и вернуть vosk.Model."""
    path = Path(path).resolve()
    with _models_lock:
        if path in _models:
            return _models[path]
        if not path.is_dir() or not (path / "am").is_dir():
            raise ModelNotFoundError(
                f"Модель Vosk не найдена в {path}.\n"
                f"Скачайте её командой: python scripts/download_model.py\n"
                f"или вручную с {MODELS_URL} (vosk-model-small-ru-0.22) "
                f"и распакуйте в папку models/."
            )
        import vosk

        vosk.SetLogLevel(-1)  # без служебного вывода Kaldi в консоль
        log.info("загружаю модель Vosk: %s", path)
        model = vosk.Model(paths.native_path(path))
        _models[path] = model
        return model


def _vosk_recognizer(model, sample_rate: int) -> _KaldiLike:
    from vosk import KaldiRecognizer

    return KaldiRecognizer(model, sample_rate)


def _text(result_json: str, key: str = "text") -> str:
    return json.loads(result_json).get(key, "").strip().lower()


class Recognizer:
    """Распознаёт фразы из потока аудио-чанков."""

    def __init__(
        self,
        model,
        sample_rate: int = 16000,
        recognizer_factory: Callable[[Any, int], _KaldiLike] = _vosk_recognizer,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.sample_rate = sample_rate
        self._rec = recognizer_factory(model, sample_rate)
        self._clock = clock

    # -- потоковый режим --------------------------------------------------

    def accept(self, chunk: bytes) -> Optional[str]:
        """Отдать чанк. Вернёт фразу, когда Vosk решит, что она закончилась
        (по паузе в речи), иначе None. Фраза может быть пустой строкой, если
        в отрезке была только тишина или шум."""
        if self._rec.AcceptWaveform(chunk):
            return _text(self._rec.Result())
        return None

    def partial(self) -> str:
        """Текущий частичный результат (то, что сказано с начала фразы)."""
        return _text(self._rec.PartialResult(), "partial")

    def final(self) -> str:
        """Закончить фразу принудительно и вернуть её текст."""
        return _text(self._rec.FinalResult())

    def reset(self) -> None:
        """Начать распознавание с чистого листа."""
        self._rec.Reset()

    # -- одна фраза -------------------------------------------------------

    def recognize_once(
        self,
        chunks: Iterable[bytes],
        timeout: Optional[float] = None,
        max_seconds: float = 15.0,
    ) -> str:
        """Распознать одну фразу из потока.

        timeout — сколько секунд ждать начала речи (None — без ограничения).
        max_seconds — предел длины фразы после начала речи.
        Возвращает "" если за timeout ничего не сказали.
        """
        self.reset()
        start_deadline = self._clock() + timeout if timeout is not None else None
        phrase_deadline: Optional[float] = None
        for chunk in chunks:
            text = self.accept(chunk)
            if text:
                return text
            now = self._clock()
            if phrase_deadline is None:
                if self.partial():
                    phrase_deadline = now + max_seconds
                elif start_deadline is not None and now >= start_deadline:
                    return ""
            elif now >= phrase_deadline:
                break
        return self.final()


def recognize_wav(model, path: str | Path, chunk_frames: int = 4000) -> str:
    """Распознать WAV-файл целиком (моно, 16 бит). Для тестов и отладки."""
    with wave.open(str(path), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            raise ValueError("нужен WAV: моно, 16 бит PCM")
        rec = Recognizer(model, wf.getframerate())
        parts = []
        while data := wf.readframes(chunk_frames):
            text = rec.accept(data)
            if text:
                parts.append(text)
        tail = rec.final()
        if tail:
            parts.append(tail)
    return " ".join(parts)
