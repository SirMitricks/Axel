"""Axel — точка входа.

Axel ждёт слово «Аксель», затем выполняет команду голосом.
«Аксель, стоп» или Ctrl+C — выход.

    python main.py               # основной режим
    python main.py --gui         # окно и иконка в трее (или Axel.pyw)
    python main.py --echo        # этап 1: повторяет услышанное
    python main.py --devices     # список микрофонов
    python main.py --voices      # список голосов
    python main.py --say "Привет"
    python main.py --say "Hello" --lang en
    python main.py --wav file.wav
"""
from __future__ import annotations

import argparse
import logging
import sys

from core.config import PROJECT_ROOT, load_config, resolve_path
from core.listener import Listener, list_input_devices
from core.recognizer import ModelNotFoundError, Recognizer, load_model, recognize_wav
from core.speaker import Speaker, default_engine
from core.wakeword import check_vocabulary, make_start_verifier, MultiDetector, State, WakeConfig, WakeLoop, WakeWordDetector
from core import dispatcher
from core.hotkey import start_hotkey
from core.micbusy import other_app_uses_mic
from commands import phrases, reminders
from core.whisper_stt import make_recognizer
from core import diaglog

STOP_WORDS = {"стоп", "выход", "хватит", "выключись", "отключись", "отбой"}


def is_stop_command(text: str) -> bool:
    """Команда выхода. Малая модель Vosk иногда слышит «стоп» как «столова»,
    «сто», «стол», поэтому одно слово на «сто…» тоже считаем выходом."""
    words = text.lower().split()
    if STOP_WORDS & set(words):
        return True
    if " ".join(words) in {"пока", "пока пока", "до свидания", "всё пока", "все пока"}:
        return True
    return len(words) == 1 and words[0].startswith("сто")


def _setup_console() -> None:
    # чтобы русский текст нормально печатался в консоли Windows
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def run_echo(cfg: dict) -> int:
    """Режим этапа 1: повторяет услышанное, без слова активации."""
    audio, tts = cfg["audio"], cfg["tts"]
    try:
        model = load_model(resolve_path(cfg["vosk"]["model_path"]))
    except ModelNotFoundError as e:
        print(e, file=sys.stderr)
        return 1

    listener = Listener(
        sample_rate=audio["sample_rate"],
        device=audio["device"],
        blocksize=audio["blocksize"],
    )
    recognizer = make_recognizer(cfg, model, PROJECT_ROOT)
    speaker = Speaker.from_config(tts, listener=listener)

    with listener:
        speaker.say("Аксель на связи. Говорите.")
        print("Слушаю… (скажите «стоп» или нажмите Ctrl+C для выхода)")
        while True:
            text = recognizer.recognize_once(listener.chunks())
            if not text:
                continue
            print(f"Вы: {text}")
            if is_stop_command(text):
                speaker.say("До свидания")
                return 0
            speaker.say(f"Вы сказали: {text}")


EN_STOP_WORDS = {"stop", "exit", "quit", "goodbye", "bye"}
EN_MODEL_DEFAULT = "models/vosk-model-small-en-us-0.15"


def is_stop(text: str, alt: dict) -> bool:
    if is_stop_command(text):
        return True
    en = alt.get("en", "").split()
    return len(en) <= 2 and bool(EN_STOP_WORDS & set(en))


def english_names(en_model) -> list[str]:
    """Английские названия программ и сайтов, которые есть в словаре англ. модели.
    Из них строится грамматика: распознаватель выбирает только из этого списка,
    поэтому «запусти Steam» находит steam даже внутри русской фразы."""
    from commands import apps, web

    raw = [n for a in apps.load_apps().values() for n in a.get("names", [])]
    raw += [n for site in web.SITES.values() for n in site.get("names", [])]
    names = sorted({n.lower() for n in raw if n.isascii() and n.strip()})
    missing = set(check_vocabulary(en_model, names))
    return [n for n in names if n not in missing]


def grammar_recognizer(model, sample_rate: int, phrases: list[str]):
    import json
    from vosk import KaldiRecognizer

    return KaldiRecognizer(model, sample_rate, json.dumps(phrases + ["[unk]"]))


class ConsoleUI:
    """Куда Axel сообщает о событиях. Окно (gui/app.py) подставляет свой класс
    с теми же методами; в консоли всё просто печатается."""

    def on_state(self, state: State) -> None:
        print(f"[{state.value}]")

    def on_heard(self, text: str, alt: dict) -> None:
        print(f"Вы: {text}" + (f"   [en: {alt['en']}]" if alt.get("en") else ""))

    def on_reply(self, reply) -> None:
        print(f"Axel: {reply.text}")

    def on_loop(self, loop, speak) -> None:
        """Цикл готов: окно может ставить паузу, слушать по кнопке, слать текст."""

    def on_stop(self) -> None:
        """Сказали «стоп»: консоль просто выходит, окно закрывается."""

    def on_speaking(self, on: bool) -> None:
        """Axel начал (True) или закончил (False) говорить."""


def run_assistant(cfg: dict, ui=None) -> int:
    """Основной режим: ждём «Аксель» (или «Axel»), затем выполняем команду.
    Если есть английская модель, каждую команду слушают обе модели сразу.
    ui — куда сообщать о событиях (по умолчанию консоль)."""
    ui = ui or ConsoleUI()
    audio, tts = cfg["audio"], cfg["tts"]
    try:
        model = load_model(resolve_path(cfg["vosk"]["model_path"]))
    except ModelNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    en_model = None
    en_path = cfg["vosk"].get("en_model_path", EN_MODEL_DEFAULT)
    if en_path:
        try:
            en_model = load_model(resolve_path(en_path))
        except ModelNotFoundError:
            print(f"Английская модель не найдена ({en_path}), работаю только по-русски.")

    wcfg = WakeConfig.from_dict(cfg.get("wakeword"))
    wopts = cfg.get("wakeword") or {}
    sr = audio["sample_rate"]
    listener = Listener(sample_rate=sr, device=audio["device"], blocksize=audio["blocksize"])
    speaker = Speaker.from_config(tts, listener=listener)

    try:
        detectors = [WakeWordDetector(
            model, sr, wcfg.words, require_start=wcfg.require_start,
            verifier=make_start_verifier(model, sr, wcfg.words) if wcfg.require_start else None)]
        if en_model is not None:
            en_words = (cfg.get("wakeword") or {}).get("en_words", ["axel", "axle"])
            detectors.append(WakeWordDetector(
                en_model, sr, en_words, require_start=wcfg.require_start,
                verifier=make_start_verifier(en_model, sr, en_words) if wcfg.require_start else None))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    for d in detectors:
        if d.verifier is not None:
            d.verifier([b"\0" * 8000])  # прогрев полной модели: первая команда без задержки
        if d.missing:
            print("Нет в словаре модели (не сработают): " + ", ".join(d.missing))
    detector = detectors[0] if len(detectors) == 1 else MultiDetector(detectors)
    extra = {}
    if en_model is not None:
        extra["en"] = Recognizer(en_model, sr)
        names = english_names(en_model)
        if names:
            extra["names"] = Recognizer(
                en_model, sr, recognizer_factory=lambda m, rate: grammar_recognizer(m, rate, names))

    def speak(text: str, lang: str = "ru") -> None:
        on_speaking = getattr(ui, "on_speaking", None)   # мини-окно «оживает», пока Axel говорит
        if on_speaking:
            on_speaking(True)
        try:
            speaker.say(text, lang=lang)
        finally:
            if on_speaking:
                on_speaking(False)

    def on_command(text: str, alt: dict) -> bool:
        ui.on_heard(text, alt)
        if is_stop(text, alt):
            diaglog.event("ВЫХОД по команде %r", text)
            speak("До свидания")
            loop.stop()
            ui.on_stop()
            return False
        reply = dispatcher.respond(text, alt)
        present(reply)
        return bool(getattr(reply, "expects_answer", False))

    def on_state(state: State) -> None:
        if state in (State.PAUSED, State.BUSY):
            diaglog.event("РЕЖИМ %s", state.value)
        ui.on_state(state)

    loop = WakeLoop(listener, detector, make_recognizer(cfg, model, PROJECT_ROOT), speaker,
                    on_command, config=wcfg, on_state=on_state, extra_recognizers=extra,
                    ask_phrase=lambda: phrases.say("wake_followup", "ru"),
                    mic_busy=other_app_uses_mic if wopts.get("auto_pause", True) else None)
    def present(reply) -> None:
        ui.on_reply(reply)
        speech = getattr(reply, "speech", None) or reply.text
        if speech:
            try:
                speak(speech, reply.lang)
            except Exception as exc:  # голос не должен ронять цикл
                diaglog.error("синтез речи", exc)

    if hasattr(dispatcher, "set_notifier"):
        # таймеры и напоминания звучат из своего потока — передаём в цикл
        def on_event(reply) -> None:
            reply.is_event = True  # окно покажет уведомление, если спрятано
            loop.post(lambda: present(reply))
        dispatcher.set_notifier(on_event)

    reminders.start()
    ui.on_loop(loop, speak)

    hotkey = wopts.get("hotkey", "ctrl+alt+a")
    if hotkey and start_hotkey(hotkey, loop.toggle_pause):
        print(f"Пауза: «Аксель, не слушай» или {hotkey}.")

    with listener:
        speak(phrases.say("startup", "ru"))
        print("Скажите «Аксель» и команду. «Аксель, стоп» или Ctrl+C — выход.")
        loop.run()
    return 0


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    parser = argparse.ArgumentParser(description="Axel — голосовой помощник")
    parser.add_argument("--config", help="путь к config.json")
    parser.add_argument("--devices", action="store_true", help="показать микрофоны")
    parser.add_argument("--voices", action="store_true", help="показать голоса")
    parser.add_argument("--say", metavar="ТЕКСТ", help="произнести текст и выйти")
    parser.add_argument("--lang", default="ru", choices=["ru", "en"], help="язык для --say")
    parser.add_argument("--wav", metavar="ФАЙЛ", help="распознать WAV-файл и выйти")
    parser.add_argument("--echo", action="store_true",
                        help="режим этапа 1: повторять услышанное без «Аксель»")
    parser.add_argument("--gui", action="store_true", help="запустить окно с иконкой в трее")
    parser.add_argument("-v", "--verbose", action="store_true", help="подробный лог")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = load_config(args.config)
    tts = cfg["tts"]

    if args.devices:
        for idx, name in list_input_devices():
            print(f"{idx:3}  {name}")
        return 0
    if args.voices:
        for name, vid in default_engine().voices():
            print(f"{name}\n    {vid}")
        return 0
    if args.say:
        Speaker.from_config(tts).say(args.say, lang=args.lang)
        return 0
    if args.wav:
        try:
            model = load_model(resolve_path(cfg["vosk"]["model_path"]))
        except ModelNotFoundError as e:
            print(e, file=sys.stderr)
            return 1
        print(recognize_wav(model, args.wav))
        return 0

    if args.gui:
        from gui.app import run_gui
        return run_gui(cfg, args.config)

    diaglog.setup(cfg, "консоль")
    try:
        return run_echo(cfg) if args.echo else run_assistant(cfg)
    except KeyboardInterrupt:
        print("\nВыход.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
