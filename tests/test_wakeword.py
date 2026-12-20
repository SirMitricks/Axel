"""Тесты этапа 2 без микрофона и без модели Vosk: всё подменено заглушками.
Чанк аудио здесь — просто строка-«слово», а распознаватели-заглушки
«слышат» эти слова."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.wakeword import (  # noqa: E402
    State, WakeConfig, WakeLoop, WakeWordDetector, contains_wake_word, strip_wake_word,
)

SILENCE = b""


class FakeGrammarRec:
    """Как KaldiRecognizer с грамматикой: знает только слова активации."""

    def __init__(self, model, sr, words):
        self.words, self.buf = words, []

    def AcceptWaveform(self, data):
        if data == SILENCE:
            return bool(self.buf)
        w = data.decode()
        self.buf.append(w if w in self.words else "[unk]")
        return False

    # как настоящий Vosk с грамматикой: «[unk]» остаётся в тексте
    def Result(self):
        text = " ".join(self.buf)
        self.buf = []
        return json.dumps({"text": text})

    def PartialResult(self):
        return json.dumps({"partial": " ".join(self.buf)})

    def Reset(self):
        self.buf = []


class FakeRecognizer:
    """Как core.recognizer.Recognizer из этапа 1: accept/partial/reset."""

    def __init__(self):
        self.buf = []

    def accept(self, chunk):
        if chunk == SILENCE:
            if self.buf:
                text, self.buf = " ".join(self.buf), []
                return text
            return None
        self.buf.append(chunk.decode())
        return None

    def partial(self):
        return " ".join(self.buf)

    def final(self):
        text, self.buf = " ".join(self.buf), []
        return text

    def reset(self):
        self.buf = []


class FakeListener:
    def __init__(self, stream):
        self.stream = iter(stream)
        self.events = []

    def chunks(self, timeout=None):
        return self.stream

    def pause(self):
        self.events.append("pause")

    def resume(self):
        self.events.append("resume")

    def clear(self):
        self.events.append("clear")


class FakeSpeaker:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)


class TickClock:
    """Каждый вызов — +0.5 с: чанк ≈ полсекунды."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.5
        return self.t


def words(*ws):
    return [SILENCE if w is None else w.encode() for w in ws]


class EnglishFake(FakeRecognizer):
    """«Слышит» то же, но переводит слова по словарю — имитация англ. модели."""

    MAP = {"с": "steam", "тем": "", "запусти": "start", "аксель": "axel"}

    def accept(self, chunk):
        if chunk != SILENCE:
            w = self.MAP.get(chunk.decode(), chunk.decode())
            if w:
                self.buf.append(w)
            return None
        return None  # фразу закрывает только final()


def make_loop(stream, extra=None, **cfg):
    listener = FakeListener(stream)
    detector = WakeWordDetector(None, words=None, recognizer_factory=FakeGrammarRec)
    speaker = FakeSpeaker()
    commands, states, beeps = [], [], []
    loop = WakeLoop(
        listener, detector, FakeRecognizer(), speaker,
        lambda text, alt: commands.append((text, alt) if extra else text),
        config=WakeConfig(**cfg), on_state=states.append, extra_recognizers=extra,
        beep=lambda f, ms: beeps.append((f, ms)), clock=TickClock(),
    )
    return loop, commands, speaker, beeps, states, listener


# -- детектор --------------------------------------------------------------

def test_detector_fires_on_wake_word():
    d = WakeWordDetector(None, recognizer_factory=FakeGrammarRec)
    assert not d.feed("привет".encode())
    d.feed(SILENCE)
    assert d.feed("аксель".encode())


def test_detector_accepts_similar_variants():
    for v in ["акселя", "эксель"]:
        d = WakeWordDetector(None, recognizer_factory=FakeGrammarRec)
        assert d.feed(v.encode()), v


def test_detector_ignores_other_speech():
    d = WakeWordDetector(None, recognizer_factory=FakeGrammarRec)
    assert not any(d.feed(c) for c in words("открой", "браузер", None, "алексей", None))


def test_helpers():
    assert contains_wake_word("Ну Аксель давай", ["аксель"])
    assert not contains_wake_word("акселератор", ["аксель"])
    assert strip_wake_word("аксель открой браузер", ["аксель"]) == "открой браузер"
    assert strip_wake_word("открой браузер", ["аксель"]) == "открой браузер"


def test_config_from_dict_ignores_unknown_keys():
    cfg = WakeConfig.from_dict({"command_timeout": 3, "lol": 1, "words": ["Аксель"]})
    assert cfg.command_timeout == 3 and cfg.words == ["аксель"]


# -- цикл ------------------------------------------------------------------

def test_one_phrase_command_beeps_without_asking():
    loop, commands, speaker, beeps, states, _ = make_loop(
        words("аксель", "открой", "браузер", None))
    loop.run()
    assert commands == ["открой браузер"]
    assert speaker.said == [] and len(beeps) == 1
    assert states == [State.IDLE, State.LISTENING, State.EXECUTING, State.IDLE]


def test_pause_after_wake_word_then_command_without_asking():
    loop, commands, speaker, beeps, _, listener = make_loop(
        words("аксель", None, None, "который", "час", None))
    loop.run()
    assert commands == ["который час"]
    assert len(beeps) == 1 and speaker.said == []
    assert "pause" not in listener.events  # микрофон не выключаем на сигнал


def test_silence_5s_then_asks_and_waits_again():
    # TickClock: +0.5 с на вызов, 5 с тишины ≈ 10 чанков
    loop, commands, speaker, _, _, _ = make_loop(
        words("аксель", *([None] * 12), "громче", None))
    loop.run()
    assert len(speaker.said) == 1 and speaker.said[0] in loop.cfg.ask_replies
    assert commands == ["громче"]


def test_silence_after_ask_returns_to_idle():
    loop, commands, speaker, _, states, _ = make_loop(
        words("аксель", *([None] * 30)))
    loop.run()
    assert commands == [] and len(speaker.said) == 1
    assert states[-1] == State.IDLE and State.EXECUTING not in states


def test_works_again_after_command():
    loop, commands, *_ = make_loop(
        words("аксель", "время", None, "болтовня", None, "аксель", "дата", None))
    loop.run()
    assert commands == ["время", "дата"]


def test_manual_activation():
    loop, commands, speaker, beeps, *_ = make_loop(words("громче", None))
    assert loop.activate() == "громче"
    assert beeps and speaker.said == []


def test_beep_and_ask_can_be_disabled():
    loop, commands, speaker, beeps, *_ = make_loop(
        words("аксель", *([None] * 30)), beep=False, ask_replies=[])
    loop.run()
    assert commands == [] and beeps == [] and speaker.said == []


def test_broken_command_does_not_kill_loop():
    loop, *_ = make_loop(words("аксель", "раз", None, "аксель", "два", None))
    seen = []

    def boom(t, alt):
        seen.append(t)
        raise RuntimeError("x")

    loop.on_command = boom
    loop.run()
    assert seen == ["раз", "два"]


class FakeModel:
    def __init__(self, vocab):
        self.vocab = vocab

    def find_word(self, w):
        return 1 if w in self.vocab else -1


def test_detector_reports_words_missing_from_vocab():
    d = WakeWordDetector(FakeModel({"аксель"}), words=["аксель", "аксаль"],
                         recognizer_factory=FakeGrammarRec)
    assert d.missing == ["аксаль"]


def test_detector_fails_if_no_word_in_vocab():
    import pytest
    with pytest.raises(ValueError):
        WakeWordDetector(FakeModel(set()), words=["аксель"], recognizer_factory=FakeGrammarRec)


def test_vocabulary_check_supports_vosk_0_3_45_method_name():
    class OldModel:
        def vosk_model_find_word(self, w):
            return 1 if w == "аксель" else -1

    d = WakeWordDetector(OldModel(), words=["аксель", "аксел"], recognizer_factory=FakeGrammarRec)
    assert d.missing == ["аксел"]


def test_extra_recognizer_gives_alternative_text():
    loop, commands, *_ = make_loop(
        words("аксель", "запусти", "с", "тем", None), extra={"en": EnglishFake()})
    loop.run()
    assert commands == [("запусти с тем", {"en": "start steam"})]


def test_multi_detector_wakes_on_any_language():
    from core.wakeword import MultiDetector
    ru = WakeWordDetector(None, words=["аксель"], recognizer_factory=FakeGrammarRec)
    en = WakeWordDetector(None, words=["axel"], recognizer_factory=FakeGrammarRec)
    d = MultiDetector([ru, en])
    assert d.feed(b"axel")
    assert d.feed("аксель".encode())
    assert not d.feed(b"hello")
    assert set(d.words) == {"аксель", "axel"}


def test_unk_tokens_removed_from_alternatives():
    class NamesFake(FakeRecognizer):
        def accept(self, chunk):
            if chunk != SILENCE:
                self.buf.append("steam" if chunk.decode() == "с" else "[unk]")
            return None

    loop, commands, *_ = make_loop(
        words("аксель", "запусти", "с", "тем", None), extra={"names": NamesFake()})
    loop.run()
    assert commands == [("запусти с тем", {"names": "steam"})]


def test_custom_ask_phrase_source():
    loop, commands, speaker, *_ = make_loop(words("аксель", *([None] * 12), "да", None))
    loop._ask_phrase = lambda: "Чем помочь?"
    loop.run()
    assert speaker.said == ["Чем помочь?"] and commands == ["да"]


def test_question_listens_for_answer_without_wake_word():
    loop, commands, speaker, beeps, *_ = make_loop(
        words("аксель", "создай", "файл", None, "да", None, "болтовня", None))
    asked = []

    def on_command(text, alt):
        asked.append(text)
        return text == "создай файл"

    loop.on_command = on_command
    loop.run()
    assert asked == ["создай файл", "да"]
    assert len(beeps) == 2


def test_question_without_answer_returns_to_idle():
    loop, commands, *rest = make_loop(words("аксель", "создай", None, *([None] * 12)))
    loop.on_command = lambda t, a: True
    loop.run()
    assert rest[-2][-1] == State.IDLE


def test_posted_actions_run_in_loop_while_idle():
    import threading
    loop, commands, speaker, *_ = make_loop(words("тишина", "тишина", "тишина"))
    t = threading.Thread(target=lambda: loop.post(lambda: speaker.say("Таймер!")))
    t.start(); t.join()
    loop.run()
    assert speaker.said == ["Таймер!"]


# -- пауза -------------------------------------------------------------------

def test_voice_pause_then_ignores_commands_until_resume():
    loop, commands, speaker, beeps, states, _ = make_loop(words(
        "аксель", "не", "слушай", None,
        "аксель", "открой", "браузер", None,      # на паузе — игнор
        "аксель", "слушай", None,                 # снова слушаю
        "аксель", "время", None))
    loop.run()
    assert commands == ["время"]
    assert State.PAUSED in states
    # «не слушаю», «я на паузе» (на «открой браузер») и «снова слушаю»
    assert len(speaker.said) == 3
    assert "паузе" in speaker.said[1]


def test_hotkey_toggle_from_other_thread():
    import threading
    loop, commands, *_ = make_loop(words("тихо", "аксель", "время", None))
    threading.Thread(target=loop.toggle_pause).start()
    import time as _t; _t.sleep(0.05)
    loop.run()
    assert loop.paused and commands == []


def test_mic_busy_autopause_skips_wake_word():
    busy = {"v": True}
    loop, commands, _, _, states, _ = make_loop(
        words("аксель", "время", None, "аксель", "дата", None))
    loop._mic_busy = lambda: busy["v"]
    loop._mic_busy_interval = 0
    fed = []
    orig = loop.detector.feed

    def feed(c):
        fed.append(c)
        if c == "дата".encode():
            busy["v"] = False
        return orig(c)

    loop.detector.feed = feed
    loop.run()
    assert commands == [] and fed == []
    assert State.BUSY in states


def test_mic_free_works_normally():
    loop, commands, *_ = make_loop(words("аксель", "время", None))
    loop._mic_busy = lambda: False
    loop.run()
    assert commands == ["время"]


def test_pause_resume_phrases():
    from core.wakeword import is_pause_command, is_resume_command
    assert is_pause_command("не слушай") and is_pause_command("stop listening")
    assert not is_resume_command("не слушай")
    assert is_resume_command("слушай") and is_resume_command("wake up")
    assert not is_resume_command("открой браузер")


def test_wake_word_must_start_the_phrase():
    d = WakeWordDetector(None, recognizer_factory=FakeGrammarRec)
    # «сделай чтобы аксель» без паузы — не срабатывает
    assert not any(d.feed(c) for c in words("сделай", "чтобы", "аксель"))
    d.feed(SILENCE)  # пауза закрывает фразу
    assert d.feed("аксель".encode())


def test_wake_word_anywhere_if_allowed():
    d = WakeWordDetector(None, recognizer_factory=FakeGrammarRec, require_start=False)
    assert any(d.feed(c) for c in words("сделай", "чтобы", "аксель"))


class FullFake:
    """Полная модель: «слышит» все слова, фразу закрывает тишина."""

    def __init__(self, m=None, sr=None):
        self.buf = []

    def AcceptWaveform(self, c):
        if c == SILENCE:
            return True
        self.buf.append(c.decode())
        return False

    def Result(self):
        t, self.buf = " ".join(self.buf), []
        return json.dumps({"text": t})

    def FinalResult(self):
        return self.Result()

    def Reset(self):
        self.buf = []


class NoUnkGrammar(FakeGrammarRec):
    """Как настоящий Vosk: посторонние слова просто выбрасываются."""

    def AcceptWaveform(self, data):
        if data == SILENCE:
            return bool(self.buf)
        w = data.decode()
        if w in self.words:
            self.buf.append(w)
        return False


def _verified_detector():
    from core.wakeword import make_start_verifier
    v = make_start_verifier(None, 16000, ["аксель", "акселя"], recognizer_factory=FullFake)
    return WakeWordDetector(None, words=["аксель", "акселя"], recognizer_factory=NoUnkGrammar,
                            verifier=v)


def test_verifier_rejects_wake_word_mid_phrase():
    d = _verified_detector()
    assert not any(d.feed(c) for c in words("сделай", "так", "чтобы", "акселя", "открывал"))


def test_verifier_accepts_after_pause():
    d = _verified_detector()
    assert not any(d.feed(c) for c in words("привет", None))
    assert any(d.feed(c) for c in words("аксель", "открой"))


def test_verifier_accepts_at_start():
    d = _verified_detector()
    assert any(d.feed(c) for c in words("аксель", "который"))


def test_after_rejection_next_phrase_works():
    d = _verified_detector()
    assert not any(d.feed(c) for c in words("скажи", "акселя", "привет", None))
    assert any(d.feed(c) for c in words("аксель"))


def test_resume_variants():
    from core.wakeword import is_resume_command
    for t in ["слушай", "слушаю", "Слушай.", "аксель слушай", "слушать", "продолжай", "listen"]:
        assert is_resume_command(t), t
    for t in ["не слушай", "открой браузер", ""]:
        assert not is_resume_command(t), t


def test_resume_when_recognizer_hears_slushayu():
    loop, commands, speaker, *_ = make_loop(words(
        "аксель", "не", "слушай", None,
        "аксель", "слушаю", None,
        "аксель", "время", None))
    loop.run()
    assert commands == ["время"] and not loop.paused


def test_resume_via_alternative_recognizer():
    class EnListen(FakeRecognizer):
        def accept(self, chunk):
            if chunk != SILENCE:
                self.buf.append("listen" if chunk.decode() == "шум" else "")
            return None

    loop, commands, *_ = make_loop(words(
        "аксель", "не", "слушай", None,
        "аксель", "шум", None,
        "аксель", "время", None), extra={"en": EnListen()})
    loop.run()
    assert [c[0] for c in commands] == ["время"]


def test_music_pause_is_not_listening_pause():
    from core.wakeword import is_pause_command
    assert not is_pause_command("пауза")
    assert not is_pause_command("pause")


# -- начало команды не теряется ---------------------------------------------

class LaggyGrammarRec(FakeGrammarRec):
    """Как настоящий Vosk: «аксель» появляется в частичном результате
    с опозданием на чанк, когда начало команды уже прозвучало."""

    def __init__(self, *a):
        super().__init__(*a)
        self.seen = 0

    def AcceptWaveform(self, data):
        if data != SILENCE:
            self.seen += 1
        return super().AcceptWaveform(data)

    def PartialResult(self):
        return json.dumps({"partial": " ".join(self.buf[:max(0, len(self.buf) - 1)])})


def test_command_start_not_lost_when_detector_is_late():
    listener = FakeListener(words("аксель", "открой", "браузер", None))
    detector = WakeWordDetector(None, recognizer_factory=LaggyGrammarRec)
    commands = []
    loop = WakeLoop(listener, detector, FakeRecognizer(), FakeSpeaker(),
                    lambda t, alt: commands.append(t), beep=lambda f, ms: None,
                    clock=TickClock())
    loop.run()
    assert commands == ["открой браузер"]


def test_detector_keeps_phrase_audio_on_hit():
    d = WakeWordDetector(None, recognizer_factory=FakeGrammarRec)
    assert d.feed("аксель".encode())
    assert d.last_phrase == ["аксель".encode()]


def test_strip_wake_word_variants_from_cloud_stt():
    ws = ["аксель", "акселя", "эксель", "axel"]
    assert strip_wake_word("Аксель, открой браузер", ws) == "открой браузер"
    assert strip_wake_word("Axel open steam", ws) == "open steam"
    assert strip_wake_word("Аксель", ws) == ""
    assert strip_wake_word("excel open steam", ws) == "open steam"
    assert strip_wake_word("открой excel", ws) == "открой excel"


def test_cloud_stt_skipped_for_bare_wake_word():
    rec = FakeRecognizer()
    rec.skip_text = None
    WakeLoop(FakeListener([]), WakeWordDetector(None, recognizer_factory=FakeGrammarRec),
             rec, FakeSpeaker(), lambda t, a: None)
    assert rec.skip_text("аксель") is True
    assert rec.skip_text("аксель открой") is False


def test_button_activation_listens_without_wake_word():
    """Кнопка «Слушать» в окне: следующая фраза — команда, без «Аксель»."""
    loop, commands, speaker, beeps, states, _ = make_loop(words("открой", "браузер", None))
    loop.request_activation()
    loop.run()
    assert commands == ["открой браузер"] and len(beeps) == 1
    assert State.LISTENING in states and states[-1] == State.IDLE


def test_button_activation_resumes_from_pause():
    loop, commands, *_ = make_loop(words("громче", None))
    loop.pause()
    loop.request_activation()
    loop.run()
    assert commands == ["громче"] and not loop.paused


class QuietAwareRecognizer(FakeRecognizer):
    """Нули — тишина: текст не меняется, а фразу Vosk сам не закрывает."""

    def accept(self, chunk):
        if set(chunk) <= {0}:
            return None
        return super().accept(chunk)


def test_phrase_ends_after_short_quiet_without_waiting_for_vosk():
    tenth = b"\0" * 3200  # 0.1 с тишины при 16 кГц
    stream = words("аксель", "открой", "телеграм") + [tenth] * 6 + words("лишнее")
    listener = FakeListener(stream)
    commands = []
    loop = WakeLoop(listener, WakeWordDetector(None, recognizer_factory=FakeGrammarRec),
                    QuietAwareRecognizer(), FakeSpeaker(), lambda t, a: commands.append(t),
                    config=WakeConfig(end_silence=0.5), beep=lambda f, ms: None,
                    clock=TickClock())
    loop.run()
    assert commands[0] == "открой телеграм"


class LaggingPartialRecognizer(FakeRecognizer):
    """Громкий чанк — следующее слово из сценария, но в частичном тексте
    оно появляется только через чанк (как у Vosk)."""

    def __init__(self, script):
        super().__init__()
        self.script, self.pending = list(script), []

    def accept(self, chunk):
        if self.pending:
            self.buf.append(self.pending.pop(0))
        if chunk[:2] == b"\x10\x27" and self.script:
            self.pending.append(self.script.pop(0))
        elif not set(chunk) <= {0}:
            return super().accept(chunk)
        return None

    def final(self):
        self.buf += self.pending
        self.pending = []
        return super().final()


def test_quiet_rule_does_not_cut_command_start_when_partial_lags():
    loud = b"\x10\x27" * 1600       # 0.1 с речи
    quiet = b"\0" * 3200            # 0.1 с тишины
    # «Аксель, и… открой браузер»: пауза после «Аксель» и отстающий текст
    stream = (words("аксель") + [loud] + [quiet] * 5 + [loud] * 3
              + [quiet] * 8)
    rec = LaggingPartialRecognizer(["и", "открой", "браузер", "", ""])
    commands = []
    loop = WakeLoop(FakeListener(stream),
                    WakeWordDetector(None, recognizer_factory=FakeGrammarRec),
                    rec, FakeSpeaker(), lambda t, a: commands.append(t),
                    config=WakeConfig(end_silence=0.5), beep=lambda f, ms: None,
                    clock=TickClock())
    loop.run()
    assert commands and commands[0].endswith("открой браузер")


def test_answer_to_question_waits_longer_than_command_timeout():
    # 7 чанков тишины по 0.5 с (3.5 с) больше command_timeout=3, но меньше answer_timeout
    loop, commands, *rest = make_loop(
        words("аксель", "создай", None, *([None] * 3), "презентацию", None),
        command_timeout=3, answer_timeout=10)
    answers = []

    def on_command(t, a):
        answers.append(t)
        return len(answers) == 1
    loop.on_command = on_command
    loop.run()
    assert answers == ["создай", "презентацию"]


def test_pause_button_cancels_listening_started_by_listen_button():
    """«Слушать», потом «Пауза» — фраза без «Аксель» не выполняется."""
    loop, commands, speaker, beeps, states, _ = make_loop(words("тишина"))
    stream = iter(words("открой", "браузер", None, "время", None))

    def chunks_with_pause():
        for i, c in enumerate(stream):
            if i == 1:
                loop.toggle_pause()  # нажали «Пауза» во время прослушивания
            yield c
    loop.listener.stream = chunks_with_pause()
    loop.request_activation()
    loop.run()
    assert commands == []
    assert loop.paused


def test_second_mic_click_cancels_listening():
    """Кнопка микрофона: первый щелчок — слушать, второй — перестать и ждать «Аксель»."""
    box = {}

    def stream():
        yield SILENCE                   # тут нажали кнопку
        box["loop"].toggle_listening()
        yield SILENCE                   # начал слушать
        assert box["loop"].state == State.LISTENING
        box["loop"].toggle_listening()    # второй щелчок
        yield SILENCE
        yield SILENCE
        yield from words("аксель", "время", None)

    loop, commands, speaker, beeps, states, _ = make_loop(stream())
    box["loop"] = loop
    loop.run()
    assert commands == ["время"]          # отмена не выполнила команду, «Аксель» потом работает
    assert speaker.said == []             # и не переспрашивала «Слушаю?»
    assert (loop.cfg.beep_freq // 2, loop.cfg.beep_ms) in beeps
    assert states.count(State.LISTENING) == 2


def test_cancel_when_not_listening_does_nothing():
    loop, commands, *_ = make_loop(words("аксель", "время", None))
    loop.cancel_listening()
    loop.run()
    assert commands == ["время"]
