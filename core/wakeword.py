"""Этап 2: слово активации «Аксель».

Состоит из двух частей:

* ``WakeWordDetector`` — слушает поток аудио и сообщает, когда прозвучало
  «Аксель» (или похожий вариант). Внутри отдельный KaldiRecognizer Vosk с
  ограниченной грамматикой: модель выбирает только между вариантами слова
  и «[unk]», поэтому это быстро и почти не грузит процессор.
* ``WakeLoop`` — цикл состояний «ожидание → слушаю → выполняю».
  Поддерживает обе манеры речи:
    - «Аксель, открой браузер» одной фразой — команда берётся сразу;
    - сразу после «Аксель» — короткий сигнал, и мы уже слушаем;
    - если 5 секунд тишина — переспрашиваем («Что-нибудь нужно?», «Чем могу
      помочь?»…) и ждём ещё 5 секунд, потом возвращаемся в ожидание.

Микрофон, распознавание команды и голос берутся из этапа 1
(core/listener.py, core/recognizer.py, core/speaker.py) — этот модуль
их не меняет, а только вызывает.
"""
from __future__ import annotations

import array
import itertools
import json
import logging
import queue
import random
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Iterable, Iterator, Optional, Protocol

log = logging.getLogger(__name__)

# Похожие варианты принимаются (так решила Nita). Слова должны быть в словаре
# модели Vosk, иначе грамматика их не услышит. В vosk-model-small-ru-0.22 есть
# «аксель», «акселя», «эксель»; «аксел», «оксель», «аксаль» отсутствуют.
DEFAULT_WAKE_WORDS = ["аксель", "акселя", "эксель"]

# Если после «Аксель» тишина command_timeout секунд — переспрашиваем.
DEFAULT_ASK_REPLIES = [
    "Что-нибудь нужно?",
    "Чем могу помочь?",
    "Я слушаю. Что сделать?",
    "Нужна помощь?",
    "Да? Что сделать?",
]


@dataclass
class WakeConfig:
    words: list[str] = field(default_factory=lambda: list(DEFAULT_WAKE_WORDS))
    ask_replies: list[str] = field(default_factory=lambda: list(DEFAULT_ASK_REPLIES))
    beep: bool = True
    beep_freq: int = 880
    beep_ms: int = 100
    # сколько ждать начала команды после «Аксель», и ещё столько же после переспроса (сек)
    command_timeout: float = 5.0
    # сколько ждать ответа на уточняющий вопрос Акселя («какой тип файла?»)
    answer_timeout: float = 10.0
    # предел длины самой команды после того, как человек начал говорить (сек)
    max_command_seconds: float = 10.0
    # «Аксель» засчитывается, только если фраза с него начинается
    require_start: bool = True
    # конец команды: частичный текст не меняется столько секунд звука.
    # Vosk сам ждёт ~0.75–1 с тишины; 0 — полагаться только на Vosk
    end_silence: float = 0.6
    # тише этого (RMS int16) — тишина для end_silence
    quiet_rms: int = 300
    sample_rate: int = 16000

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> "WakeConfig":
        data = dict(data or {})
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        cfg = cls(**known)
        cfg.words = [normalize(w) for w in cfg.words if normalize(w)]
        if not cfg.words:
            raise ValueError("wakeword.words пуст")
        return cfg


def normalize(text: str) -> str:
    return " ".join(text.lower().replace("ё", "е").split())


def starts_with_wake_word(text: str, words: Iterable[str]) -> bool:
    """Фраза начинается со слова активации. «[unk]» перед ним — это другая
    речь без паузы, например «сделай чтобы аксель…» во время диктовки."""
    tokens = normalize(text).split()
    for w in words:
        wt = normalize(w).split()
        if wt and tokens[: len(wt)] == wt:
            return True
    return False


def contains_wake_word(text: str, words: Iterable[str]) -> bool:
    """Есть ли в тексте одно из слов активации (целым словом)."""
    tokens = normalize(text).split()
    for w in words:
        wt = normalize(w).split()
        n = len(wt)
        if n and any(tokens[i:i + n] == wt for i in range(len(tokens) - n + 1)):
            return True
    return False


# --------------------------------------------------------------------------
# Детектор
# --------------------------------------------------------------------------

class _KaldiLike(Protocol):
    def AcceptWaveform(self, data: bytes) -> bool: ...
    def Result(self) -> str: ...
    def PartialResult(self) -> str: ...
    def Reset(self) -> None: ...


def _vosk_grammar_recognizer(model, sample_rate: int, words: list[str]) -> _KaldiLike:
    from vosk import KaldiRecognizer  # импорт здесь, чтобы тесты шли без vosk

    grammar = json.dumps(list(dict.fromkeys(words)) + ["[unk]"], ensure_ascii=False)
    return KaldiRecognizer(model, sample_rate, grammar)


def check_vocabulary(model, words: Iterable[str]) -> list[str]:
    """Слова (фразы), которых нет в словаре модели. Пусто, если проверить нельзя."""
    # в vosk 0.3.45 метод называется vosk_model_find_word, в других версиях find_word
    find = getattr(model, "find_word", None) or getattr(model, "vosk_model_find_word", None)
    if find is None:
        return []
    return [w for w in words if any(find(t) < 0 for t in w.split())]


class WakeWordDetector:
    """Ловит слово активации в потоке аудио-чанков (16 kHz, mono, int16)."""

    def __init__(
        self,
        model,
        sample_rate: int = 16000,
        words: Optional[list[str]] = None,
        recognizer_factory: Callable[..., _KaldiLike] = _vosk_grammar_recognizer,
        require_start: bool = True,
        verifier: Optional[Callable[[list[bytes]], bool]] = None,
        max_buffer_seconds: float = 6.0,
    ):
        """verifier(chunks) — проверка «Аксель в начале фразы» полной моделью:
        получает звук текущей фразы до срабатывания. Без него правило
        require_start держится только на «[unk]» (настоящий Vosk их не выдаёт)."""
        self.words = [normalize(w) for w in (words or DEFAULT_WAKE_WORDS)]
        self.require_start = require_start
        self.verifier = verifier
        self.missing = check_vocabulary(model, self.words)
        if self.missing:
            log.warning("нет в словаре модели Vosk, не будут распознаваться: %s",
                        ", ".join(self.missing))
            if len(self.missing) == len(self.words):
                raise ValueError("ни одного слова активации нет в словаре модели: "
                                 + ", ".join(self.words))
        self._rec = recognizer_factory(model, sample_rate, self.words)
        self._utt: list[bytes] = []          # звук текущей фразы (с последней паузы)
        self._max_bytes = int(max_buffer_seconds * sample_rate * 2)
        self._utt_bytes = 0
        self._rejected = False                # в этой фразе «Аксель» уже отклонён
        # звук фразы, в которой сработало слово: «Аксель» и всё, что успели
        # сказать после него, пока детектор думал. WakeLoop отдаёт его
        # распознавателю команд первым, чтобы начало команды не терялось.
        self.last_phrase: list[bytes] = []

    def feed(self, chunk: bytes) -> bool:
        """Отдать чанк. True — слово активации услышано (детектор сброшен)."""
        self._utt.append(chunk)
        self._utt_bytes += len(chunk)
        # предел в секундах звука, размер чанка может быть любым
        while len(self._utt) > 1 and self._utt_bytes > self._max_bytes:
            self._utt_bytes -= len(self._utt.pop(0))
        ended = self._rec.AcceptWaveform(chunk)
        if ended:
            text = json.loads(self._rec.Result()).get("text", "")
        else:
            # смотрим и частичный результат: так реакция быстрее,
            # не нужно ждать паузы после слова
            text = json.loads(self._rec.PartialResult()).get("partial", "")
        hit = False
        if text and not self._rejected:
            match = starts_with_wake_word if self.require_start else contains_wake_word
            hit = match(text, self.words)
            if hit and self.require_start and self.verifier is not None:
                try:
                    hit = self.verifier(list(self._utt))
                except Exception:
                    log.exception("проверка начала фразы не удалась")
                if not hit:
                    _timing("«Аксель» не в начале фразы — пропускаю: %r", text)
                    self._rejected = True
        if hit:
            log.debug("wake word: %r", text)
            self.last_phrase = list(self._utt)
            self.reset()
            return True
        if ended:
            self._utt.clear()
            self._utt_bytes = 0
            self._rejected = False
        return False

    def reset(self) -> None:
        self._rec.Reset()
        self._utt.clear()
        self._utt_bytes = 0
        self._rejected = False


def make_start_verifier(model, sample_rate: int, words: Iterable[str],
                        recognizer_factory: Optional[Callable] = None
                        ) -> Callable[[list[bytes]], bool]:
    """Проверка полной моделью: в фразе, где прозвучал «Аксель», он первое слово.
    Пауза перед «Аксель» делит звук на отдельные фразы, поэтому
    «Привет. … Аксель, открой» проходит, а «сделай, чтобы аксель…» — нет."""
    stems = {normalize(w)[:5] for w in words}

    def is_wake(token: str) -> bool:
        return token[:5] in stems

    def factory(m, sr):
        if recognizer_factory is not None:
            return recognizer_factory(m, sr)
        from vosk import KaldiRecognizer
        return KaldiRecognizer(m, sr)

    holder: dict = {}

    def verify(chunks: list[bytes]) -> bool:
        # один распознаватель на всё время: создание KaldiRecognizer дорогое
        rec = holder.get("rec")
        if rec is None:
            rec = holder["rec"] = factory(model, sample_rate)
        else:
            rec.Reset()
        segments = []
        for c in chunks:
            if rec.AcceptWaveform(c):
                segments.append(json.loads(rec.Result()).get("text", ""))
        segments.append(json.loads(rec.FinalResult()).get("text", ""))
        for seg in reversed(segments):
            tokens = normalize(seg).split()
            if any(is_wake(t) for t in tokens):
                return is_wake(tokens[0])
        # полная модель «Аксель» не расслышала — доверяем детектору
        return True

    return verify


class MultiDetector:
    """Несколько детекторов (например, русский «аксель» и английский «axel»)
    за тем же интерфейсом, что и WakeWordDetector."""

    def __init__(self, detectors: list):
        self.detectors = list(detectors)
        self.words = [w for d in self.detectors for w in d.words]
        self.last_phrase: list[bytes] = []

    def feed(self, chunk: bytes) -> bool:
        hit = False
        for d in self.detectors:
            if d.feed(chunk) and not hit:
                hit = True
                self.last_phrase = list(getattr(d, "last_phrase", []))
        if hit:
            self.reset()
        return hit

    def reset(self) -> None:
        for d in self.detectors:
            d.reset()


# --------------------------------------------------------------------------
# Цикл «ожидание → слушаю → выполняю»
# --------------------------------------------------------------------------

class State(str, Enum):
    IDLE = "ожидание"
    LISTENING = "слушаю"
    EXECUTING = "выполняю"
    PAUSED = "пауза"          # «Аксель, не слушай» или горячая клавиша
    BUSY = "микрофон занят"   # другая программа пишет микрофон (автопауза)


# «пауза» здесь нет: это команда музыке («Аксель, пауза»)
PAUSE_PHRASES = ["не слушай", "перестань слушать", "отдохни", "stop listening"]
RESUME_PHRASES = ["слушай", "слушай снова", "продолжай", "проснись", "вернись",
                  "listen", "resume", "wake up"]


def _matches(text: str, phrases: list[str]) -> bool:
    t = " " + " ".join(w.strip(".,!?") for w in normalize(text).split()) + " "
    return any(f" {p} " in t for p in phrases)


def is_pause_command(text: str) -> bool:
    return _matches(text, PAUSE_PHRASES)


RESUME_STEMS = ("слуша", "слышь", "продолж", "просн", "вернис", "верни", "включис",
                "listen", "resume", "wake", "continue")


def is_resume_command(text: str) -> bool:
    """«слушай», «слушаю», «слушать», «продолжай», «проснись», «listen»…
    Распознаватель часто слышит «слушай» как «слушаю», поэтому сравниваем по основам."""
    if is_pause_command(text):
        return False
    if _matches(text, RESUME_PHRASES):
        return True
    tokens = [t.strip(".,!?") for t in normalize(text).split()]
    return any(t.startswith(RESUME_STEMS) for t in tokens if t != "не")


def default_beep(freq: int, ms: int) -> None:
    """Сигнал в отдельном потоке: winsound.Beep блокирует, а слушать надо сразу."""
    if sys.platform == "win32":
        import threading
        import winsound

        threading.Thread(target=winsound.Beep, args=(freq, ms), daemon=True).start()


def _rms(chunk: bytes) -> float:
    """Громкость чанка int16. Нечётная длина — не звук (заглушки в тестах): громко."""
    if len(chunk) % 2:
        return float("inf")
    a = array.array("h", chunk)
    if not a:
        return 0.0
    return (sum(x * x for x in a) / len(a)) ** 0.5


def _timing(message: str, *args) -> None:
    """Замеры задержек — в общий лог и в logs/axel-diagnostics.log, если он есть."""
    log.info(message, *args)
    try:
        from core import diaglog
    except Exception:
        return
    try:
        diaglog.event(message, *args)
    except Exception:
        pass


class WakeLoop:
    """Связывает Listener, WakeWordDetector, Recognizer и Speaker из этапа 1.

    ``on_command(text, alt)`` — что делать с распознанной командой (этап 3,
    dispatcher). Если он вернёт True, Axel задал вопрос, и следующая фраза
    слушается сразу, без «Аксель». Подробнее: (этап 3,
    dispatcher). ``text`` — основной (русский) распознаватель, ``alt`` —
    тексты дополнительных распознавателей того же звука, например
    ``{"en": "open steam"}``. ``on_state(state)`` — для GUI (этап 6).
    """

    def __init__(
        self,
        listener,
        detector: WakeWordDetector,
        recognizer,
        speaker,
        on_command: Callable[[str, dict], None],
        config: Optional[WakeConfig] = None,
        extra_recognizers: Optional[dict] = None,
        ask_phrase: Optional[Callable[[], str]] = None,
        mic_busy: Optional[Callable[[], bool]] = None,
        mic_busy_interval: float = 0.5,
        on_state: Optional[Callable[[State], None]] = None,
        beep: Callable[[int, int], None] = default_beep,
        clock: Callable[[], float] = time.monotonic,
        rng: Optional[random.Random] = None,
    ):
        self.listener = listener
        self.detector = detector
        self.recognizer = recognizer
        self.speaker = speaker
        self.on_command = on_command
        self.extra = dict(extra_recognizers or {})
        self._ask_phrase = ask_phrase
        self._mic_busy = mic_busy
        self._mic_busy_interval = mic_busy_interval
        self._busy_checked_at = float("-inf")
        self._busy = False
        self.paused = False
        self._alt_parts: dict[str, list[str]] = {}
        self.cfg = config or WakeConfig()
        self.on_state = on_state
        self._beep = beep
        self._clock = clock
        self._rng = rng or random.Random()
        self._running = False
        self._stopped = False
        self._posted: "queue.Queue[Callable[[], None]]" = queue.Queue()
        self._activate_requested = False
        self._cancel_requested = False   # повторный щелчок по микрофону: перестать слушать
        self._t_text: Optional[float] = None
        # пауза (кнопка, горячая клавиша) прерывает уже начатое прослушивание;
        # выключено только на паузе, когда ждём «Аксель, слушай»
        self._cancel_on_pause = True
        self._t_end: Optional[float] = None
        self.state = State.IDLE
        if hasattr(recognizer, "skip_text"):
            # фраза из одного «Аксель» (после него пауза) — в облако не шлём
            recognizer.skip_text = lambda t: not strip_wake_word(t, self.detector.words)

    # -- публичное -------------------------------------------------------

    def run(self) -> None:
        """Блокирующий цикл. Остановить — stop() из другого потока."""
        self._running = True
        self._stopped = False
        self._set_state(State.IDLE)
        chunks = self.listener.chunks()
        for chunk in chunks:
            if not self._running:
                break
            self._run_posted()
            if self._activate_requested:
                # кнопка «Слушать» в окне: как будто сказали «Аксель»
                self._activate_requested = False
                if self.paused:
                    self.resume()
                self.activate(itertools.chain([chunk], chunks))
                self._set_state(State.PAUSED if self.paused else State.IDLE)
                continue
            if self._check_busy():
                continue  # микрофон пишет другая программа — не слушаем вообще
            if self.detector.feed(chunk):
                # звук с начала фразы: «Аксель» + то, что сказано сразу за ним
                preroll = list(getattr(self.detector, "last_phrase", []) or [])
                live = itertools.chain(preroll, chunks) if preroll else chunks
                if self.paused:
                    self._activate_paused(live)
                else:
                    self.activate(live, by_voice=True)
                self._set_state(State.PAUSED if self.paused else State.IDLE)

    # -- пауза -----------------------------------------------------------

    def pause(self, announce: bool = False) -> None:
        """Перестать реагировать на команды (кроме «Аксель, слушай»)."""
        self.paused = True
        self._set_state(State.PAUSED)
        if announce:
            self.post(lambda: self._beep(self.cfg.beep_freq // 2, self.cfg.beep_ms))

    def resume(self, announce: bool = False) -> None:
        self.paused = False
        self._set_state(State.IDLE)
        if announce:
            self.post(lambda: self._beep(self.cfg.beep_freq, self.cfg.beep_ms))

    def toggle_pause(self) -> None:
        """Для горячей клавиши: можно вызывать из другого потока."""
        if self.paused:
            self.resume(announce=True)
        else:
            self.pause(announce=True)

    def _check_busy(self) -> bool:
        if self._mic_busy is None:
            return False
        now = self._clock()
        if now - self._busy_checked_at >= self._mic_busy_interval:
            self._busy_checked_at = now
            try:
                busy = bool(self._mic_busy())
            except Exception:
                log.exception("проверка занятости микрофона")
                busy = False
            if busy != self._busy:
                self._busy = busy
                self.detector.reset()
                if busy:
                    log.info("микрофон занят другой программой — автопауза")
                    self._set_state(State.BUSY)
                else:
                    log.info("микрофон свободен — снова слушаю")
                    self._set_state(State.PAUSED if self.paused else State.IDLE)
        return self._busy

    def _activate_paused(self, chunks: Iterator[bytes]) -> None:
        """На паузе: «Аксель» услышан — молча слушаем, ждём только «слушай»."""
        self._reset_recognizers()
        self._cancel_on_pause = False
        try:
            text = self._listen_command(chunks)
        finally:
            self._cancel_on_pause = True
        alt = self._collect_alt()
        self.detector.reset()
        log.info("на паузе услышал: %r %s", text, alt or "")
        if (text and is_resume_command(text)) or any(is_resume_command(t) for t in alt.values()):
            self.resume()
            self._beep(self.cfg.beep_freq, self.cfg.beep_ms)
            self.speaker.say(self._rng.choice(["Снова слушаю", "Я тут", "Слушаю"]))
        elif text:
            # раньше молчал, и казалось, что Аксель не слышит
            self.speaker.say(self._rng.choice([
                "Я на паузе. Скажи «Аксель, слушай»",
                "Сейчас я на паузе. Чтобы продолжить, скажи «Аксель, слушай»",
            ]))

    def post(self, fn: Callable[[], None]) -> None:
        """Выполнить fn в потоке цикла, когда Axel в ожидании.
        Можно вызывать из любого потока (например, из таймера)."""
        self._posted.put(fn)

    def _run_posted(self) -> None:
        while True:
            try:
                fn = self._posted.get_nowait()
            except queue.Empty:
                return
            try:
                fn()
            except Exception:
                log.exception("ошибка в отложенном действии")
            self.detector.reset()

    def request_activation(self) -> None:
        """Кнопка «Слушать» в окне: начать слушать команду без слова «Аксель».
        Можно вызывать из любого потока; сработает на следующем куске звука."""
        self._activate_requested = True

    def cancel_listening(self) -> None:
        """Перестать слушать начатую команду и вернуться к ожиданию «Аксель».
        Можно вызывать из любого потока; сработает на следующем куске звука."""
        self._activate_requested = False
        if self.state == State.LISTENING:
            self._cancel_requested = True

    def toggle_listening(self) -> None:
        """Кнопка микрофона в окне: слушает — перестать, иначе начать слушать."""
        if self.state == State.LISTENING or self._activate_requested:
            self.cancel_listening()
        else:
            self.request_activation()

    def _take_cancel(self) -> bool:
        """Отмена по кнопке: сбросить флаг, тихий низкий сигнал, ждём «Аксель»."""
        if not self._cancel_requested:
            return False
        self._cancel_requested = False
        _timing("прослушивание отменено кнопкой")
        if self.cfg.beep:
            self._beep(self.cfg.beep_freq // 2, self.cfg.beep_ms)
        return True

    def stop(self) -> None:
        self._running = False
        self._stopped = True

    def activate(self, chunks: Optional[Iterator[bytes]] = None, by_voice: bool = False) -> Optional[str]:
        """Обработать одну активацию. Вызывается по слову или кнопкой в GUI.

        Сразу короткий сигнал и сразу слушаем (микрофон не выключается, звук
        копится в очереди, поэтому начало фразы не теряется). Если за
        command_timeout ничего не сказали — переспрашиваем голосом и ждём ещё
        столько же. ``by_voice`` оставлен для совместимости, поведение одно.
        """
        if chunks is None:
            chunks = self.listener.chunks()
        self._set_state(State.LISTENING)
        self._reset_recognizers()
        t_wake = time.perf_counter()
        self._t_text = self._t_end = None
        self._cancel_requested = False
        if self.cfg.beep:
            self._beep(self.cfg.beep_freq, self.cfg.beep_ms)

        text = self._listen_command(chunks)
        if self._take_cancel():
            self.detector.reset()
            return None
        phrase = self._next_ask_phrase() if not text and not self.paused else ""
        if phrase:
            # Speaker сам ставит listener на паузу и чистит очередь после речи
            self.speaker.say(phrase)
            self._reset_recognizers()
            text = self._listen_command(chunks)
            if self._take_cancel():
                self.detector.reset()
                return None

        self.detector.reset()
        if self.paused:
            _timing("прослушивание прервано паузой")
            return None
        if not text:
            log.info("команда не услышана")
            return None
        alt = self._collect_alt()
        if alt:
            log.info("альтернативы: %s", alt)
        if is_pause_command(text) or is_pause_command(alt.get("en", "")):
            self.speaker.say(self._rng.choice([
                "Хорошо, не слушаю. Скажи «Аксель, слушай», когда понадоблюсь",
                "Понял, на паузе. Позови «Аксель, слушай»",
            ]))
            self.pause()
            return text
        self._set_state(State.EXECUTING)
        t_cmd = time.perf_counter()
        try:
            wants_answer = self.on_command(text, alt)
        except Exception:  # одна сломанная команда не должна ронять цикл
            log.exception("ошибка при выполнении команды %r", text)
            wants_answer = False
        t_text = self._t_text or t_cmd
        _timing("задержки: «Аксель»→текст %.2f с (распознавание после конца фразы %s),"
                " выполнение и ответ %.2f с",
                t_text - t_wake,
                f"{t_text - self._t_end:.2f} с" if self._t_end else "по паузе Vosk",
                time.perf_counter() - t_cmd)
        if wants_answer and not self._stopped and not self.paused:
            # Axel задал вопрос («Заменить?») — слушаем ответ без «Аксель»
            self._await_answer(chunks)
        return text

    def _await_answer(self, chunks: Iterator[bytes]) -> None:
        self._set_state(State.LISTENING)
        self._reset_recognizers()
        if self.cfg.beep:
            self._beep(self.cfg.beep_freq, self.cfg.beep_ms)
        text = self._listen_command(chunks, self.cfg.answer_timeout)
        self.detector.reset()
        if self._take_cancel() or self.paused:
            return
        if not text:
            _timing("ответ на вопрос Акселя не услышан за %.0f с", self.cfg.answer_timeout)
            return
        alt = self._collect_alt()
        self._set_state(State.EXECUTING)
        try:
            again = self.on_command(text, alt)
        except Exception:
            log.exception("ошибка при выполнении команды %r", text)
            return
        if again and not self.paused:
            self._await_answer(chunks)

    # -- внутреннее ------------------------------------------------------

    def _set_state(self, state: State) -> None:
        self.state = state
        if self.on_state:
            self.on_state(state)

    def _next_ask_phrase(self) -> str:
        if self._ask_phrase is not None:
            return self._ask_phrase()
        return self._rng.choice(self.cfg.ask_replies) if self.cfg.ask_replies else ""

    def _reset_recognizers(self) -> None:
        self.recognizer.reset()
        for rec in self.extra.values():
            rec.reset()
        self._alt_parts = {lang: [] for lang in self.extra}

    def _feed(self, chunk: bytes) -> Optional[str]:
        """Отдать чанк всем распознавателям, вернуть результат основного."""
        for lang, rec in self.extra.items():
            part = rec.accept(chunk)
            if part:
                self._alt_parts[lang].append(part)
        return self.recognizer.accept(chunk)

    def _collect_alt(self) -> dict:
        alt = {}
        for lang, rec in self.extra.items():
            parts = self._alt_parts.get(lang, []) + [rec.final()]
            joined = " ".join(p for p in parts if p).replace("[unk]", " ")
            text = strip_wake_word(joined, self.detector.words)
            if text:
                alt[lang] = text
        return alt

    def _listen_command(self, chunks: Iterator[bytes], timeout: Optional[float] = None) -> str:
        start_deadline = self._clock() + (self.cfg.command_timeout if timeout is None else timeout)
        for chunk in chunks:
            if (self._cancel_on_pause and self.paused) or self._cancel_requested:
                return ""
            final = self._feed(chunk)
            if final and strip_wake_word(final, self.detector.words):
                return self._done(strip_wake_word(final, self.detector.words))
            if strip_wake_word(self.recognizer.partial(), self.detector.words):
                return self._finish_phrase(chunks)
            if self._clock() >= start_deadline:
                return ""
        return ""

    def _finish_phrase(self, chunks: Iterator[bytes]) -> str:
        deadline = self._clock() + self.cfg.max_command_seconds
        last_partial, still, spoke = self.recognizer.partial(), 0.0, False
        bytes_per_sec = self.cfg.sample_rate * 2
        for chunk in chunks:
            if (self._cancel_on_pause and self.paused) or self._cancel_requested:
                return ""
            final = self._feed(chunk)
            if final is not None:
                return self._done(strip_wake_word(final, self.detector.words))
            partial = self.recognizer.partial()
            loud = _rms(chunk) >= self.cfg.quiet_rms
            if partial != last_partial or loud:
                # частичный текст Vosk отстаёт от звука, поэтому тишину
                # считаем по громкости: пока говорят — фраза не кончилась
                last_partial, still = partial, 0.0
                spoke = spoke or loud
            else:
                still += len(chunk) / bytes_per_sec
            if self.cfg.end_silence and spoke and still >= self.cfg.end_silence:
                # после команды тихо и слова не прибавляются — не ждём Vosk
                self._t_end = time.perf_counter()
                return self._done(strip_wake_word(self.recognizer.final(), self.detector.words))
            if self._clock() >= deadline:
                break
        return self._done(strip_wake_word(self.recognizer.final(), self.detector.words))

    def _done(self, text: str) -> str:
        """Запомнить, когда команда распознана (для замера задержек)."""
        self._t_text = time.perf_counter()
        return text


# Как облачный распознаватель или английская модель может записать «Аксель»
# в начале фразы (команда теперь распознаётся вместе со словом активации).
WAKE_STEMS = ("аксел", "эксел", "акцел", "axel", "axle", "aksel", "excel", "accel", "axil")


def _bare(token: str) -> str:
    return token.strip(".,!?;:«»\"'()-—–…")


def strip_wake_word(text: str, words: Iterable[str]) -> str:
    """Убрать слово активации в начале фразы: «аксель открой браузер» → «открой браузер».
    Понимает и «Аксель, открой…», «Axel open…» (запятые и регистр не важны)."""
    tokens = [t for t in (_bare(t) for t in normalize(text).split()) if t]
    for w in sorted((normalize(x).split() for x in words), key=len, reverse=True):
        if w and tokens[: len(w)] == w:
            return " ".join(tokens[len(w):])
    if tokens and tokens[0].startswith(WAKE_STEMS):
        tokens = tokens[1:]
    return " ".join(tokens)
