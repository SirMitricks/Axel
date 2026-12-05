"""Голосовой ответ (синтез речи).

Сейчас движок — pyttsx3, он говорит голосами Windows (SAPI5). Для русского
нужен установленный русский голос, например «Microsoft Irina Desktop».
Движок спрятан за интерфейсом TTSEngine, поэтому позже можно добавить
другой (например, Silero) без изменений в остальном коде.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Optional, Protocol

log = logging.getLogger(__name__)

RUSSIAN_MARKERS = ("ru-ru", "russian", "русск", "irina", "pavel")


class TTSEngine(Protocol):
    def say(self, text: str) -> None: ...


def _voice_text(voice: Any) -> str:
    langs = getattr(voice, "languages", None) or []
    langs = [l.decode("ascii", "ignore") if isinstance(l, bytes) else str(l) for l in langs]
    return " ".join([str(getattr(voice, "id", "")), str(getattr(voice, "name", ""))] + langs).lower()


def pick_voice(voices: list, wanted: Optional[str] = None) -> Optional[Any]:
    """Выбрать голос: по части названия/id, иначе первый русский, иначе None."""
    if wanted:
        w = wanted.lower()
        for v in voices:
            if w in _voice_text(v):
                return v
        log.warning("голос %r не найден, ищу русский", wanted)
    for v in voices:
        if any(m in _voice_text(v) for m in RUSSIAN_MARKERS):
            return v
    return None


class Pyttsx3Engine:
    """Синтез через pyttsx3. Движок создаётся при первом вызове say(),
    в том потоке, который будет говорить (так требует COM в Windows)."""

    def __init__(self, voice: Optional[str] = None, rate: int = 180, volume: float = 1.0):
        self.voice = voice
        self.rate = rate
        self.volume = volume
        self._engine = None

    def _get(self):
        if self._engine is None:
            import pyttsx3

            engine = pyttsx3.init()
            chosen = pick_voice(list(engine.getProperty("voices")), self.voice)
            if chosen is not None:
                engine.setProperty("voice", chosen.id)
                log.info("голос: %s", chosen.name)
            else:
                log.warning(
                    "русский голос не найден, говорю голосом по умолчанию. "
                    "Установите русский голос: Параметры → Время и язык → Речь."
                )
            engine.setProperty("rate", self.rate)
            engine.setProperty("volume", self.volume)
            self._engine = engine
        return self._engine

    def say(self, text: str) -> None:
        engine = self._get()
        engine.say(text)
        engine.runAndWait()

    def voices(self) -> list[tuple[str, str]]:
        """Список голосов в системе: (название, id)."""
        return [(v.name, v.id) for v in self._get().getProperty("voices")]


class Speaker:
    """Говорит фразы. Если передан listener, на время речи ставит его
    на паузу, чтобы Axel не распознавал собственный голос."""

    def __init__(
        self,
        voice: Optional[str] = None,
        rate: int = 180,
        volume: float = 1.0,
        listener=None,
        engine: Optional[TTSEngine] = None,
        tail_pause: float = 0.2,
    ):
        self.engine = engine or Pyttsx3Engine(voice=voice, rate=rate, volume=volume)
        self.listener = listener
        self.tail_pause = tail_pause

    def say(self, text: str) -> None:
        """Произнести текст. Блокирует, пока фраза не договорена."""
        text = (text or "").strip()
        if not text:
            return
        log.info("Axel: %s", text)
        if self.listener is not None:
            self.listener.pause()
        try:
            self.engine.say(text)
        finally:
            if self.listener is not None:
                # даём эху из динамиков затихнуть, прежде чем снова слушать
                if self.tail_pause:
                    time.sleep(self.tail_pause)
                self.listener.resume()
