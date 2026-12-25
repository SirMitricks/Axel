"""Голосовой ответ (синтез речи).

Движки (все за одним интерфейсом TTSEngine.say(text, lang)):

* SileroEngine — нейросетевой голос Silero (нужен torch, см.
  requirements-silero.txt). Звучит естественнее всего.
* SapiEngine — голоса Windows напрямую через SAPI, включая OneCore
  (например, Microsoft Pavel). Запасной вариант и вариант без torch.
* Pyttsx3Engine — для других систем.

Speaker.from_config(cfg["tts"]) собирает нужный движок по config.json.
Если выбран Silero, но torch не установлен или модель не загрузилась,
Axel пишет предупреждение в лог и говорит через SAPI.

Язык фразы: say(text, lang="ru") или lang="en" для английских ответов.
"""
from __future__ import annotations

import logging
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Optional, Protocol

from core.numbers import numbers_to_words

log = logging.getLogger(__name__)

ONECORE_VOICES = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"

LANG_MARKERS = {
    "ru": ("ru-ru", "russian", "русск", "irina", "pavel"),
    "en": ("en-us", "en-gb", "english", "zira", "david", "mark"),
}
# для обратной совместимости
RUSSIAN_MARKERS = LANG_MARKERS["ru"]

# ручное ударение Silero: «зам+ок» — «+» перед ударной гласной
_STRESS_MARK = re.compile(r"\+(?=[аеёиоуыэюяАЕЁИОУЫЭЮЯaeiouyAEIOUY])")


def strip_stress_marks(text: str) -> str:
    """Убрать ударения «+» для движков, которые их не понимают (SAPI, pyttsx3)."""
    return _STRESS_MARK.sub("", text)


class TTSEngine(Protocol):
    def say(self, text: str, lang: str = "ru") -> None: ...


# --------------------------------------------------------------------------
# Выбор голоса
# --------------------------------------------------------------------------

def _voice_text(voice: Any) -> str:
    langs = getattr(voice, "languages", None) or []
    langs = [l.decode("ascii", "ignore") if isinstance(l, bytes) else str(l) for l in langs]
    return " ".join([str(getattr(voice, "id", "")), str(getattr(voice, "name", ""))] + langs).lower()


def pick_voice(voices: list, wanted: Optional[str] = None, lang: str = "ru") -> Optional[Any]:
    """Выбрать голос: по части названия/id, иначе первый голос нужного
    языка, иначе None."""
    if wanted:
        w = wanted.lower()
        for v in voices:
            if w in _voice_text(v):
                return v
        log.warning("голос %r не найден, ищу голос для языка %s", wanted, lang)
    markers = LANG_MARKERS.get(lang, (lang,))
    for v in voices:
        if any(m in _voice_text(v) for m in markers):
            return v
    return None


# --------------------------------------------------------------------------
# pyttsx3 (не Windows)
# --------------------------------------------------------------------------

class Pyttsx3Engine:
    """Синтез через pyttsx3. Используется не на Windows: там pyttsx3
    после первой фразы может молчать, поэтому на Windows — SapiEngine."""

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
                log.warning("русский голос не найден, говорю голосом по умолчанию")
            engine.setProperty("rate", self.rate)
            engine.setProperty("volume", self.volume)
            self._engine = engine
        return self._engine

    def say(self, text: str, lang: str = "ru") -> None:
        engine = self._get()
        engine.say(strip_stress_marks(text))
        engine.runAndWait()

    def voices(self) -> list[tuple[str, str]]:
        """Список голосов в системе: (название, id)."""
        return [(v.name, v.id) for v in self._get().getProperty("voices")]


# --------------------------------------------------------------------------
# SAPI (Windows)
# --------------------------------------------------------------------------

def wpm_to_sapi_rate(wpm: int) -> int:
    """Скорость в словах в минуту → шкала SAPI от -10 до 10.

    Rate 0 в SAPI — обычная скорость, примерно 180 слов в минуту;
    каждый шаг меняет её примерно на 6 %, поэтому шаг ≈ 15 слов в минуту.
    """
    return max(-10, min(10, round((wpm - 180) / 15)))


class SapiEngine:
    """Синтез напрямую через Windows SAPI (SAPI.SpVoice через comtypes).

    Speak() вызывается синхронно и блокирует, пока фраза не договорена.
    COM-объект создаётся отдельно для каждого потока, который говорит.
    Голоса ищутся и в обычном списке SAPI, и среди голосов OneCore.
    """

    def __init__(
        self,
        voice: Optional[str] = None,
        rate: int = 180,
        volume: float = 1.0,
        voice_en: Optional[str] = None,
    ):
        self.wanted = {"ru": voice, "en": voice_en}
        self.rate = rate
        self.volume = volume
        self._local = threading.local()

    # для обратной совместимости
    @property
    def voice(self) -> Optional[str]:
        return self.wanted["ru"]

    def _get(self):
        sp = getattr(self._local, "voice", None)
        if sp is None:
            import comtypes
            import comtypes.client

            comtypes.CoInitialize()  # для фоновых потоков; в главном не мешает
            sp = comtypes.client.CreateObject("SAPI.SpVoice")
            sp.Rate = wpm_to_sapi_rate(self.rate)
            sp.Volume = max(0, min(100, round(self.volume * 100)))
            self._local.voice = sp
            self._local.tokens = {}
            self._local.current = None
        return sp

    def _token_for(self, sp, lang: str):
        cache = self._local.tokens
        if lang not in cache:
            infos = [SimpleNamespace(id=t.Id, name=t.GetDescription(), languages=[], token=t)
                     for t in self._tokens(sp)]
            chosen = pick_voice(infos, self.wanted.get(lang), lang)
            if chosen is None:
                log.warning(
                    "голос для языка %s не найден, говорю голосом по умолчанию. "
                    "Голоса добавляются в Параметры → Время и язык → Речь.", lang)
                cache[lang] = None
            else:
                log.info("голос (%s): %s", lang, chosen.name)
                cache[lang] = chosen.token
        return cache[lang]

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

    def say(self, text: str, lang: str = "ru") -> None:
        sp = self._get()
        token = self._token_for(sp, lang)
        if token is not None and self._local.current is not token:
            sp.Voice = token
            self._local.current = token
        sp.Speak(strip_stress_marks(text), 0)  # 0 = SVSFDefault: синхронно

    def voices(self) -> list[tuple[str, str]]:
        return [(t.GetDescription(), t.Id) for t in self._tokens(self._get())]


# --------------------------------------------------------------------------
# Silero
# --------------------------------------------------------------------------

# автоударения и буква «ё», в том числе в омографах (зАмок/замОк, всё/все);
# без них русские слова звучат с неправильными ударениями
RU_OPTIONS = {"put_accent": True, "put_yo": True, "put_stress_homo": True, "put_yo_homo": True}

SILERO_URL = "https://models.silero.ai/models/tts/{lang}/{model}.pt"

SILERO_DEFAULTS: dict[str, Any] = {
    "model_dir": "models/silero",
    "sample_rate": 48000,
    "threads": 4,
    "languages": {
        "ru": {"model": "v5_5_ru", "speaker": "aidar"},
        "en": {"model": "v3_en", "speaker": "en_0"},
    },
}


# Мужской и женский голос (tts.gender). Русский: мужской aidar, женский kseniya
# (выбор Nita на слух). Английский всегда женский en_0: у v3_en (en_0 … en_117)
# пол не подписан, а мужские голоса, отобранные по высоте и чистоте звука,
# на слух дребезжат и звучат неразборчиво (Nita, 2026-12-13).
# Голоса Windows — запасной вариант, если Silero не загрузился.
GENDERS = ("male", "female")
VOICE_PRESETS: dict[str, dict[str, str]] = {
    "male": {"ru": "aidar", "en": "en_0", "windows_ru": "Pavel", "windows_en": "Zira"},
    "female": {"ru": "kseniya", "en": "en_0", "windows_ru": "Irina", "windows_en": "Zira"},
}


def apply_gender(tts: dict) -> dict:
    """Вернуть копию секции "tts", где голоса Silero и Windows выбраны по tts.gender.

    Без tts.gender (старый config.json) секция не меняется. Свои спикеры
    можно задать в tts.voices.male / tts.voices.female — те же ключи,
    что в VOICE_PRESETS.
    """
    gender = str(tts.get("gender") or "").lower()
    if gender not in GENDERS:
        if gender:
            log.warning("tts.gender=%r: ожидается male или female, оставляю голоса как есть", gender)
        return tts
    preset = {**VOICE_PRESETS[gender], **((tts.get("voices") or {}).get(gender) or {})}
    silero = dict(tts.get("silero") or {})
    languages = {code: dict(spec) for code, spec in
                 (silero.get("languages") or SILERO_DEFAULTS["languages"]).items()}
    for code, spec in languages.items():
        if preset.get(code):
            spec["speaker"] = preset[code]
    silero["languages"] = languages
    return {**tts, "silero": silero,
            "voice": preset.get("windows_ru") or tts.get("voice"),
            "voice_en": preset.get("windows_en") or tts.get("voice_en")}


def _silero_load(path: Path, url: str):
    """Скачать (если нужно) и загрузить модель Silero из файла .pt."""
    import torch

    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        log.info("скачиваю модель Silero: %s", url)
        tmp = path.with_suffix(".part")
        torch.hub.download_url_to_file(url, str(tmp))
        tmp.replace(path)
    # открываем файл сами: torch в Windows не находит путь с кириллицей (C:\Users\Иван\…)
    with path.open("rb") as f:
        model = torch.package.PackageImporter(f).load_pickle("tts_models", "model")
        model.to(torch.device("cpu"))
    return model


def split_sentences(text: str, min_len: int = 25) -> list[str]:
    """«Создал презентацию. Папка: Рабочий стол» → два куска для озвучки по очереди.
    Короткие куски склеиваются с соседними, чтобы не было лишних пауз."""
    pieces = [p.strip() for p in re.split(r"(?<=[.!?;])\s+", text) if p.strip()]
    out: list[str] = []
    for p in pieces:
        if out and (len(out[-1]) < min_len or len(p) < min_len // 2):
            out[-1] = f"{out[-1]} {p}"
        else:
            out.append(p)
    return out or [text]


def _sounddevice_play(audio, sample_rate: int) -> None:
    import sounddevice as sd

    sd.play(audio, sample_rate)
    sd.wait()


class SileroEngine:
    """Нейросетевой синтез Silero на процессоре.

    languages: {"ru": {"model": "v5_5_ru", "speaker": "aidar"}, "en": {...}}.
    Модели лежат в model_dir (по умолчанию models/silero/) и скачиваются
    при первой загрузке. load() стоит вызвать при старте, чтобы первая
    фраза не ждала загрузки.
    """

    def __init__(
        self,
        languages: Optional[dict] = None,
        model_dir: str | Path = SILERO_DEFAULTS["model_dir"],
        sample_rate: int = 48000,
        threads: int = 4,
        volume: float = 1.0,
        loader: Optional[Callable[[Path, str], Any]] = None,
        player: Optional[Callable[[Any, int], None]] = None,
    ):
        self.languages = languages or SILERO_DEFAULTS["languages"]
        self.model_dir = Path(model_dir)
        self.sample_rate = sample_rate
        self.threads = threads
        self.volume = volume
        self._loader = loader or _silero_load
        self._player = player or _sounddevice_play
        self._models: dict[str, Any] = {}
        self._options: dict[str, dict] = {}
        self._lock = threading.Lock()

    def supports(self, lang: str) -> bool:
        return lang in self.languages

    def load(self, lang: Optional[str] = None) -> None:
        """Загрузить модели (все или для одного языка). Бросает исключение,
        если torch не установлен или модель не скачалась."""
        if self.threads:
            try:
                import torch

                torch.set_num_threads(self.threads)
            except ImportError:
                pass
        for code in [lang] if lang else list(self.languages):
            self._model(code)

    def _model(self, lang: str):
        with self._lock:
            if lang not in self._models:
                spec = self.languages[lang]
                model_id = spec["model"]
                url = spec.get("url") or SILERO_URL.format(lang=lang, model=model_id)
                path = self.model_dir / f"{model_id}.pt"
                log.info("загружаю Silero %s (%s)", model_id, lang)
                self._models[lang] = self._loader(path, url)
            return self._models[lang]

    def synthesize(self, text: str, lang: str = "ru"):
        """Текст → аудио (float-тензор/массив от -1 до 1).
        Цифры заменяются словами: Silero их не произносит."""
        text = numbers_to_words(text, lang)
        model = self._model(lang)
        spec = self.languages[lang]
        if lang not in self._options:
            self._options[lang] = {**(RU_OPTIONS if lang == "ru" else {}), **(spec.get("options") or {})}
        options = self._options[lang]
        kwargs = dict(text=text, speaker=spec["speaker"], sample_rate=self.sample_rate)
        try:
            audio = model.apply_tts(**kwargs, **options)
        except TypeError as e:
            if not options:
                raise
            # модель не знает этих параметров — больше их не передаём
            log.warning("Silero %s: параметры %s не поддерживаются (%s)", lang, sorted(options), e)
            self._options[lang] = {}
            audio = model.apply_tts(**kwargs)
        if self.volume != 1.0:
            audio = audio * self.volume
        return audio

    def _audio(self, text: str, lang: str):
        audio = self.synthesize(text, lang)
        return audio.numpy() if hasattr(audio, "numpy") else audio

    def say(self, text: str, lang: str = "ru") -> None:
        if not self.supports(lang):
            raise ValueError(f"Silero: язык {lang!r} не настроен")
        parts = split_sentences(text)
        if len(parts) == 1 or self._player is not _sounddevice_play:
            self._player(self._audio(text, lang), self.sample_rate)
            return
        # Длинный ответ: первое предложение звучит сразу, а следующее
        # синтезируется, пока играет предыдущее — не ждём синтеза всего текста.
        import sounddevice as sd

        audio = self._audio(parts[0], lang)
        for nxt in parts[1:]:
            sd.play(audio, self.sample_rate)
            audio = self._audio(nxt, lang)
            sd.wait()
        sd.play(audio, self.sample_rate)
        sd.wait()


# --------------------------------------------------------------------------
# Связка «основной движок + запасной»
# --------------------------------------------------------------------------

class FallbackEngine:
    """Говорит основным движком, а если он не справился — запасным."""

    def __init__(self, primary: TTSEngine, fallback: TTSEngine):
        self.primary = primary
        self.fallback = fallback

    def say(self, text: str, lang: str = "ru") -> None:
        supports = getattr(self.primary, "supports", None)
        if supports is not None and not supports(lang):
            self.fallback.say(text, lang)
            return
        try:
            self.primary.say(text, lang)
        except Exception:
            log.exception("основной движок речи не сработал, говорю запасным")
            self.fallback.say(text, lang)

    def voices(self) -> list[tuple[str, str]]:
        return self.fallback.voices() if hasattr(self.fallback, "voices") else []


def default_engine(
    voice: Optional[str] = None,
    rate: int = 180,
    volume: float = 1.0,
    voice_en: Optional[str] = None,
):
    """SAPI на Windows, pyttsx3 на остальных системах."""
    if sys.platform == "win32":
        return SapiEngine(voice, rate, volume, voice_en=voice_en)
    return Pyttsx3Engine(voice, rate, volume)


def engine_from_config(tts: dict, root: Optional[Path] = None, preload: bool = True):
    """Собрать движок по секции "tts" из config.json.

    tts.engine = "silero" → Silero, а при ошибке SAPI/pyttsx3;
    tts.engine = "sapi" (или нет ключа) → SAPI/pyttsx3.
    tts.gender = "male" | "female" выбирает голоса обоих языков (см. apply_gender).
    """
    tts = apply_gender(tts)
    system = default_engine(
        tts.get("voice"), tts.get("rate", 180), tts.get("volume", 1.0), tts.get("voice_en")
    )
    if str(tts.get("engine", "sapi")).lower() != "silero":
        return system

    cfg = {**SILERO_DEFAULTS, **(tts.get("silero") or {})}
    model_dir = Path(cfg["model_dir"])
    if not model_dir.is_absolute() and root is not None:
        model_dir = root / model_dir
    silero = SileroEngine(
        languages=cfg["languages"],
        model_dir=model_dir,
        sample_rate=cfg["sample_rate"],
        threads=cfg["threads"],
        volume=tts.get("volume", 1.0),
    )
    if preload:
        try:
            silero.load()
        except Exception as e:
            log.warning(
                "Silero недоступен (%s: %s), говорю голосом Windows. "
                "Установка: pip install -r requirements-silero.txt", type(e).__name__, e)
            return system
    return FallbackEngine(silero, system)


# --------------------------------------------------------------------------
# Speaker
# --------------------------------------------------------------------------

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

    @classmethod
    def from_config(cls, tts: dict, listener=None, root: Optional[Path] = None) -> "Speaker":
        """Speaker по секции "tts" из config.json (с Silero, если он выбран)."""
        if root is None:
            from core.config import PROJECT_ROOT

            root = PROJECT_ROOT
        return cls(listener=listener, engine=engine_from_config(tts, root))

    def say(self, text: str, lang: str = "ru") -> None:
        """Произнести текст. Блокирует, пока фраза не договорена.
        lang: "ru" или "en"."""
        text = (text or "").strip()
        if not text:
            return
        log.info("Axel: %s", text)
        if self.listener is not None:
            self.listener.pause()
        try:
            self.engine.say(text, lang)
        finally:
            if self.listener is not None:
                # даём эху из динамиков затихнуть, прежде чем снова слушать
                if self.tail_pause:
                    time.sleep(self.tail_pause)
                self.listener.resume()
