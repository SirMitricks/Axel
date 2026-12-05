"""Голосовой ответ (синтез речи).

На Windows речь идёт напрямую через SAPI (голоса Windows), на других
системах через pyttsx3. Для русского нужен установленный русский голос,
например «Microsoft Irina Desktop». Движок спрятан за интерфейсом TTSEngine,
поэтому позже можно добавить другой (например, Silero) без изменений
в остальном коде.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any, Optional, Protocol

log = logging.getLogger(__name__)

ONECORE_VOICES = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"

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


def wpm_to_sapi_rate(wpm: int) -> int:
    """Скорость в словах в минуту → шкала SAPI от -10 до 10.

    Rate 0 в SAPI — обычная скорость, примерно 180 слов в минуту;
    каждый шаг меняет её примерно на 6 %, поэтому шаг ≈ 15 слов в минуту.
    """
    return max(-10, min(10, round((wpm - 180) / 15)))


class SapiEngine:
    """Синтез напрямую через Windows SAPI (SAPI.SpVoice через comtypes).

    pyttsx3 на Windows после первого runAndWait() иногда молчит на
    следующих фразах, поэтому на Windows используется этот движок.
    Speak() вызывается синхронно и блокирует, пока фраза не договорена.
    COM-объект создаётся отдельно для каждого потока, который говорит.
    """

    def __init__(self, voice: Optional[str] = None, rate: int = 180, volume: float = 1.0):
        self.voice = voice
        self.rate = rate
        self.volume = volume
        self._local = threading.local()

    def _get(self):
        sp = getattr(self._local, "voice", None)
        if sp is None:
            import comtypes
            import comtypes.client

            comtypes.CoInitialize()  # для фоновых потоков; в главном не мешает
            sp = comtypes.client.CreateObject("SAPI.SpVoice")
            infos = [SimpleNamespace(id=t.Id, name=t.GetDescription(), languages=[], token=t)
                     for t in self._tokens(sp)]
            chosen = pick_voice(infos, self.voice)
            if chosen is not None:
                sp.Voice = chosen.token
                log.info("голос: %s", chosen.name)
            else:
                log.warning(
                    "русский голос не найден, говорю голосом по умолчанию. "
                    "Установите русский голос: Параметры → Время и язык → Речь."
                )
            sp.Rate = wpm_to_sapi_rate(self.rate)
            sp.Volume = max(0, min(100, round(self.volume * 100)))
            self._local.voice = sp
        return sp

    @staticmethod
    def _tokens(sp) -> list:
        """Голоса SAPI плюс голоса OneCore (например, Microsoft Pavel),
        которые SpVoice.GetVoices() сам не показывает."""
        tokens, seen = [], set()

        def add(collection):
            for i in range(collection.Count):
                t = collection.Item(i)
                if t.Id not in seen:
                    seen.add(t.Id)
                    tokens.append(t)

        add(sp.GetVoices())
        try:
            import comtypes.client

            cat = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
            cat.SetId(ONECORE_VOICES, False)
            add(cat.EnumerateTokens())
        except Exception as e:  # нет OneCore-голосов или старая Windows
            log.debug("голоса OneCore недоступны: %s", e)
        return tokens

    def say(self, text: str) -> None:
        self._get().Speak(text, 0)  # 0 = SVSFDefault: синхронно

    def voices(self) -> list[tuple[str, str]]:
        return [(t.GetDescription(), t.Id) for t in self._tokens(self._get())]


def default_engine(voice: Optional[str] = None, rate: int = 180, volume: float = 1.0):
    """SAPI на Windows, pyttsx3 на остальных системах."""
    if sys.platform == "win32":
        return SapiEngine(voice, rate, volume)
    return Pyttsx3Engine(voice, rate, volume)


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
        self.engine = engine or default_engine(voice, rate, volume)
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
