"""Распознавание команд через faster-whisper (русский + английские названия).

Vosk хорошо ловит начало и конец фразы и работает потоково, но знает
только слова из своего словаря: «Steam» или «backend» он превращает в
похожие русские слова. Whisper словаря не имеет и пишет английские
названия латиницей, но работает только по готовому куску аудио.

WhisperRecognizer совмещает оба: Vosk определяет, где фраза началась и
закончилась, а текст фразы распознаёт Whisper по накопленному аудио.
Интерфейс тот же, что у core.recognizer.Recognizer, поэтому WakeLoop и
main.py работают с ним без изменений.

Где работает Whisper:
* GroqTranscriber — в облаке Groq (whisper-large-v3-turbo), ~1 с, нужен ключ
  в переменной окружения GROQ_API_KEY. В интернет уходит только фраза после
  слова активации. Если сети нет или Groq не ответил, берётся текст Vosk.
* GoogleFreeTranscriber — бесплатный Google через SpeechRecognition, без ключа.
* YandexTranscriber — Yandex SpeechKit (ключ в YANDEX_SPEECHKIT_API_KEY).
* WhisperTranscriber — локально через faster-whisper
  (pip install -r requirements-whisper.txt), на слабом процессоре медленно.
"""
from __future__ import annotations

import array
import io
import logging
import os
import re
import time
import wave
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


def pcm_to_wav(pcm: bytes, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_DEFAULTS: dict[str, Any] = {
    "model": "whisper-large-v3-turbo",
    "api_key_env": "GROQ_API_KEY",
    # None — язык определяется сам (русский или английский), иначе "ru"/"en"
    "language": None,
    "initial_prompt": DEFAULT_PROMPT,
    "timeout": 6.0,
    "min_peak": 500,
}
_LANG_CODES = {"russian": "ru", "english": "en", "ru": "ru", "en": "en"}


class GroqTranscriber:
    """Распознавание в облаке Groq (OpenAI-совместимый API).

    Язык определяется автоматически; если Whisper решил, что фраза не на
    русском и не на английском (короткие фразы иногда принимает за
    украинский), запрос повторяется с language="ru".
    """

    def __init__(self, api_key: str, model: str = GROQ_DEFAULTS["model"],
                 language: Optional[str] = None, initial_prompt: Optional[str] = DEFAULT_PROMPT,
                 timeout: float = 6.0, session=None):
        if not api_key:
            raise ValueError("нет ключа Groq")
        self.model = model
        self.language = language or None
        self.initial_prompt = initial_prompt or None
        self.timeout = timeout
        if session is None:
            import requests

            session = requests.Session()
        self._session = session
        self._session.headers["Authorization"] = f"Bearer {api_key}"
        self.last_language: Optional[str] = None

    def _request(self, wav: bytes, language: Optional[str]) -> dict:
        data = {"model": self.model, "response_format": "verbose_json", "temperature": "0"}
        if language:
            data["language"] = language
        if self.initial_prompt:
            data["prompt"] = self.initial_prompt
        t = time.perf_counter()
        resp = self._session.post(
            GROQ_URL, data=data, files={"file": ("command.wav", wav, "audio/wav")},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        log.debug("Groq: %.2f с", time.perf_counter() - t)
        return resp.json()

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        wav = pcm_to_wav(pcm, sample_rate)
        result = self._request(wav, self.language)
        lang = _LANG_CODES.get(str(result.get("language", "")).lower())
        if self.language is None and lang is None:
            log.debug("Groq определил язык %r, повторяю с ru", result.get("language"))
            result = self._request(wav, "ru")
            lang = "ru"
        self.last_language = lang or self.language
        segments = result.get("segments")
        if segments:
            return " ".join(s.get("text", "").strip() for s in segments
                            if s.get("no_speech_prob", 0) < 0.6)
        return str(result.get("text", "")).strip()


YANDEX_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"
YANDEX_DEFAULTS: dict[str, Any] = {
    "api_key_env": "YANDEX_SPEECHKIT_API_KEY",
    "lang": "ru-RU",
    "topic": "general",
    "timeout": 6.0,
    "min_peak": 500,
}


class YandexTranscriber:
    """Синхронное распознавание Yandex SpeechKit (API v1, фраза до 30 с).

    Авторизация API-ключом сервисного аккаунта (роль ai.speechkit-stt.user,
    область действия ключа yc.ai.speechkitStt.execute). API v1 знает один
    язык на запрос, поэтому английские названия внутри русской фразы он,
    скорее всего, запишет кириллицей («запусти стим»).
    """

    def __init__(self, api_key: str, lang: str = "ru-RU", topic: str = "general",
                 timeout: float = 6.0, session=None):
        if not api_key:
            raise ValueError("нет ключа SpeechKit")
        self.lang = lang
        self.topic = topic
        self.timeout = timeout
        if session is None:
            import requests

            session = requests.Session()
        self._session = session
        self._session.headers["Authorization"] = f"Api-Key {api_key}"
        self.last_language: Optional[str] = lang.split("-")[0]

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        params = {"lang": self.lang, "topic": self.topic, "format": "lpcm",
                  "sampleRateHertz": str(sample_rate), "profanityFilter": "false"}
        t = time.perf_counter()
        resp = self._session.post(YANDEX_URL, params=params, data=pcm, timeout=self.timeout)
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            raise RuntimeError(f"SpeechKit HTTP {resp.status_code}: {detail}")
        log.debug("SpeechKit: %.2f с", time.perf_counter() - t)
        return str(resp.json().get("result", "")).strip()


class GoogleFreeTranscriber:
    """Бесплатное распознавание Google через библиотеку SpeechRecognition
    (recognize_google). Ключ не нужен, но это неофициальный сервис:
    гарантий и постоянных лимитов нет, и он может перестать работать."""

    def __init__(self, language: str = "ru-RU", recognizer=None):
        import speech_recognition as sr

        self._sr = sr
        self.language = language
        self._rec = recognizer or sr.Recognizer()
        self.last_language: Optional[str] = language.split("-")[0]

    def transcribe(self, pcm: bytes, sample_rate: int = 16000) -> str:
        audio = self._sr.AudioData(pcm, sample_rate, 2)
        t = time.perf_counter()
        try:
            text = self._rec.recognize_google(audio, language=self.language)
        except self._sr.UnknownValueError:  # речь не разобрана
            return ""
        finally:
            log.debug("Google: %.2f с", time.perf_counter() - t)
        return str(text).strip()  # RequestError уходит наверх → берётся текст Vosk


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
        # skip_text(vosk_text) → True: облачный распознаватель не зовём.
        # WakeLoop ставит сюда «фраза — одно слово «Аксель»», чтобы не тратить
        # секунду на Google, когда после «Аксель» была пауза.
        self.skip_text: Optional[Callable[[str], bool]] = None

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
        if vosk_text and self.skip_text is not None and self.skip_text(vosk_text):
            return vosk_text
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
    """Распознаватель команд по config.json.

    stt.engine: "vosk" — только Vosk; "google" — бесплатный Google (без ключа);
    "yandex" — текст фразы через SpeechKit;
    "groq" — через Groq;
    "whisper" — локальный faster-whisper. Если выбранный вариант недоступен
    (нет ключа, пакета, модели), используется Vosk.
    """
    sample_rate = cfg["audio"]["sample_rate"]
    stt = cfg.get("stt") or {}
    engine = str(stt.get("engine", "vosk")).lower()
    if engine == "google":
        g = stt.get("google") or {}
        try:
            transcriber = GoogleFreeTranscriber(language=g.get("language", "ru-RU"))
        except Exception as e:
            log.warning("Google недоступен (%s: %s), распознаю через Vosk. "
                        "Установка: pip install SpeechRecognition", type(e).__name__, e)
            return Recognizer(vosk_model, sample_rate)
        return WhisperRecognizer(vosk_model, transcriber, sample_rate, min_peak=g.get("min_peak", 500))
    if engine == "yandex":
        y = {**YANDEX_DEFAULTS, **(stt.get("yandex") or {})}
        key = os.environ.get(y["api_key_env"], "").strip()
        if not key:
            log.warning("нет ключа SpeechKit в переменной %s, распознаю через Vosk", y["api_key_env"])
            return Recognizer(vosk_model, sample_rate)
        transcriber = YandexTranscriber(key, lang=y["lang"], topic=y["topic"], timeout=y["timeout"])
        return WhisperRecognizer(vosk_model, transcriber, sample_rate, min_peak=y["min_peak"])
    if engine == "groq":
        g = {**GROQ_DEFAULTS, **(stt.get("groq") or {})}
        key = os.environ.get(g["api_key_env"], "").strip()
        if not key:
            log.warning("нет ключа Groq в переменной %s, распознаю через Vosk", g["api_key_env"])
            return Recognizer(vosk_model, sample_rate)
        try:
            transcriber = GroqTranscriber(key, model=g["model"], language=g["language"],
                                          initial_prompt=g["initial_prompt"], timeout=g["timeout"])
        except Exception as e:
            log.warning("Groq недоступен (%s: %s), распознаю через Vosk", type(e).__name__, e)
            return Recognizer(vosk_model, sample_rate)
        return WhisperRecognizer(vosk_model, transcriber, sample_rate, min_peak=g["min_peak"])
    if engine != "whisper":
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
