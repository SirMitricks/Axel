"""Распознавание команд через faster-whisper (русский + английские названия).

Vosk хорошо ловит начало и конец фразы и работает потоково, но знает
только слова из своего словаря: «Steam» или «backend» он превращает в
похожие русские слова. Whisper словаря не имеет и пишет английские
названия латиницей, но работает только по готовому куску аудио.

WhisperRecognizer совмещает оба: Vosk определяет, где фраза началась и
закончилась, а текст фразы распознаёт Whisper по накопленному аудио.
Интерфейс тот же, что у core.recognizer.Recognizer, поэтому WakeLoop и
main.py работают с ним без изменений.

Установка: pip install -r requirements-whisper.txt
"""
from __future__ import annotations

import array
import logging
import re
from pathlib import Path
from typing import Any, Callable, Optional

from core.recognizer import Recognizer, _vosk_recognizer

log = logging.getLogger(__name__)

DEFAULT_PROMPT = (
    "Команды голосовому помощнику. Открой Steam, Discord, Telegram, VS Code, YouTube. "
    "Файл README.md, папка backend, диск N."
)

# Whisper на тишине и шуме иногда «слышит» титры из обучающих видео
HALLUCINATIONS = (
    "продолжение следует", "субтитры", "редактор субтитров", "спасибо за просмотр",
    "подписывайтесь на канал", "thank you for watching", "thanks for watching",
)

WHISPER_DEFAULTS: dict[str, Any] = {
    "model": "small",
    "compute_type": "int8",
    "threads": 4,
    "beam_size": 1,
    "language": "ru",
    "initial_prompt": DEFAULT_PROMPT,
    "download_root": "models/whisper",
    # громкость (0..32767), ниже которой кусок считается тишиной
    "min_peak": 500,
}


def normalize_whisper_text(text: str) -> str:
    """Нижний регистр, без знаков препинания по краям слов, но точка внутри
    имени файла остаётся: «Открой README.md.» → «открой readme.md»."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[«»\"“”„!?,;:…()\[\]]", " ", text)
    text = re.sub(r"(?<!\w)[.\-–—]+|[.\-–—]+(?!\w)", " ", text)
    return " ".join(text.split())


def is_hallucination(text: str) -> bool:
    t = normalize_whisper_text(text)
    return any(h in t for h in HALLUCINATIONS)


def peak(pcm: bytes) -> int:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    return max((abs(x) for x in samples), default=0)


class WhisperTranscriber:
    """Обёртка над faster_whisper.WhisperModel: PCM int16 → текст."""

    def __init__(self, model: str = "small", compute_type: str = "int8", threads: int = 4,
                 beam_size: int = 1, language: Optional[str] = "ru",
                 initial_prompt: Optional[str] = DEFAULT_PROMPT,
                 download_root: Optional[str | Path] = None, model_factory: Optional[Callable] = None):
        self.beam_size = beam_size
        self.language = language or None
        self.initial_prompt = initial_prompt or None
        if model_factory is None:
            from faster_whisper import WhisperModel

            model_factory = WhisperModel
        log.info("загружаю Whisper %s (%s, %d потока)", model, compute_type, threads)
        self._model = model_factory(
            model, device="cpu", compute_type=compute_type, cpu_threads=threads,
            download_root=str(download_root) if download_root else None,
        )

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        import numpy as np

        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if sample_rate != 16000:
            raise ValueError("Whisper ждёт 16 кГц")
        segments, _ = self._model.transcribe(
            audio, language=self.language, beam_size=self.beam_size,
            initial_prompt=self.initial_prompt, condition_on_previous_text=False,
            vad_filter=False, without_timestamps=True,
        )
        return " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.6)


class WhisperRecognizer(Recognizer):
    """Vosk находит границы фразы, Whisper распознаёт её текст."""

    def __init__(self, model, transcriber, sample_rate: int = 16000, min_peak: int = 500,
                 max_seconds: float = 30.0, recognizer_factory=_vosk_recognizer, **kw):
        super().__init__(model, sample_rate, recognizer_factory=recognizer_factory, **kw)
        self.transcriber = transcriber
        self.min_peak = min_peak
        self._max_bytes = int(max_seconds * sample_rate * 2)
        self._buf = bytearray()
        self._loud = False

    def _feed(self, chunk: bytes) -> None:
        self._buf += chunk
        if len(self._buf) > self._max_bytes:
            del self._buf[: len(self._buf) - self._max_bytes]
        if not self._loud and peak(chunk) >= self.min_peak:
            self._loud = True

    def _whisper(self, vosk_text: str) -> str:
        pcm, loud = bytes(self._buf), self._loud
        self._buf.clear()
        self._loud = False
        if not loud:  # тишина или шум — Whisper не зовём
            return ""
        try:
            text = self.transcriber.transcribe(pcm, self.sample_rate)
        except Exception:
            log.exception("Whisper не сработал, беру текст Vosk")
            return vosk_text
        if is_hallucination(text):
            log.debug("Whisper: отброшено %r", text)
            return ""
        result = normalize_whisper_text(text)
        log.debug("Vosk: %r → Whisper: %r", vosk_text, result)
        return result

    def accept(self, chunk: bytes) -> Optional[str]:
        self._feed(chunk)
        vosk_text = super().accept(chunk)
        if vosk_text is None:
            return None
        return self._whisper(vosk_text)

    def final(self) -> str:
        return self._whisper(super().final())

    def reset(self) -> None:
        super().reset()
        self._buf.clear()
        self._loud = False


def make_recognizer(cfg: dict, vosk_model, root: Optional[Path] = None) -> Recognizer:
    """Распознаватель команд по config.json: stt.engine = "whisper" | "vosk".
    Если faster-whisper не установлен или модель не загрузилась — Vosk."""
    sample_rate = cfg["audio"]["sample_rate"]
    stt = cfg.get("stt") or {}
    if str(stt.get("engine", "vosk")).lower() != "whisper":
        return Recognizer(vosk_model, sample_rate)
    w = {**WHISPER_DEFAULTS, **(stt.get("whisper") or {})}
    download_root = Path(w["download_root"])
    if not download_root.is_absolute() and root is not None:
        download_root = root / download_root
    try:
        transcriber = WhisperTranscriber(
            model=w["model"], compute_type=w["compute_type"], threads=w["threads"],
            beam_size=w["beam_size"], language=w["language"], initial_prompt=w["initial_prompt"],
            download_root=download_root,
        )
    except Exception as e:
        log.warning("Whisper недоступен (%s: %s), распознаю через Vosk. "
                    "Установка: pip install -r requirements-whisper.txt", type(e).__name__, e)
        return Recognizer(vosk_model, sample_rate)
    return WhisperRecognizer(vosk_model, transcriber, sample_rate, min_peak=w["min_peak"])
