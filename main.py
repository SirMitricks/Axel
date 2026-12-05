"""Axel — точка входа.

Axel ждёт слово «Аксель», затем выполняет команду голосом.
«Аксель, стоп» или Ctrl+C — выход.

    python main.py               # основной режим
    python main.py --echo        # этап 1: повторяет услышанное
    python main.py --devices     # список микрофонов
    python main.py --voices      # список голосов
    python main.py --say "Привет"
    python main.py --wav file.wav
"""
from __future__ import annotations

import argparse
import logging
import sys

from core.config import load_config, resolve_path
from core.listener import Listener, list_input_devices
from core.recognizer import ModelNotFoundError, Recognizer, load_model, recognize_wav
from core.speaker import Speaker, default_engine
from core.wakeword import MultiDetector, State, WakeConfig, WakeLoop, WakeWordDetector
from core import dispatcher

STOP_WORDS = {"стоп", "выход", "хватит", "выключись", "отключись", "отбой"}


def is_stop_command(text: str) -> bool:
    """Команда выхода. Малая модель Vosk иногда слышит «стоп» как «столова»,
    «сто», «стол», поэтому одно слово на «сто…» тоже считаем выходом."""
    words = text.lower().split()
    if STOP_WORDS & set(words):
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
    recognizer = Recognizer(model, audio["sample_rate"])
    speaker = Speaker(tts["voice"], tts["rate"], tts["volume"], listener=listener)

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


EN_STOP_WORDS = {"stop", "exit", "quit", "goodbye"}
EN_MODEL_DEFAULT = "models/vosk-model-small-en-us-0.15"


def is_stop(text: str, alt: dict) -> bool:
    if is_stop_command(text):
        return True
    en = alt.get("en", "").split()
    return len(en) <= 2 and bool(EN_STOP_WORDS & set(en))


def run_assistant(cfg: dict) -> int:
    """Основной режим: ждём «Аксель» (или «Axel»), затем выполняем команду.
    Если есть английская модель, каждую команду слушают обе модели сразу."""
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
    sr = audio["sample_rate"]
    listener = Listener(sample_rate=sr, device=audio["device"], blocksize=audio["blocksize"])
    speaker = Speaker(tts["voice"], tts["rate"], tts["volume"], listener=listener)

    try:
        detectors = [WakeWordDetector(model, sr, wcfg.words)]
        if en_model is not None:
            en_words = (cfg.get("wakeword") or {}).get("en_words", ["axel", "axle"])
            detectors.append(WakeWordDetector(en_model, sr, en_words))
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    for d in detectors:
        if d.missing:
            print("Нет в словаре модели (не сработают): " + ", ".join(d.missing))
    detector = detectors[0] if len(detectors) == 1 else MultiDetector(detectors)
    extra = {"en": Recognizer(en_model, sr)} if en_model is not None else {}

    def speak(text: str, lang: str = "ru") -> None:
        try:
            speaker.say(text, lang=lang)
        except TypeError:  # Speaker без поддержки языка
            speaker.say(text)

    def on_command(text: str, alt: dict) -> None:
        print(f"Вы: {text}" + (f"   [en: {alt['en']}]" if alt.get("en") else ""))
        if is_stop(text, alt):
            speak("До свидания")
            loop.stop()
            return
        reply = dispatcher.respond(text, alt)
        print(f"Axel: {reply.text}")
        if reply.text:
            speak(reply.text, reply.lang)

    def on_state(state: State) -> None:
        print(f"[{state.value}]")

    loop = WakeLoop(listener, detector, Recognizer(model, sr), speaker,
                    on_command, config=wcfg, on_state=on_state, extra_recognizers=extra)
    with listener:
        speak("Аксель на связи.")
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
    parser.add_argument("--wav", metavar="ФАЙЛ", help="распознать WAV-файл и выйти")
    parser.add_argument("--echo", action="store_true",
                        help="режим этапа 1: повторять услышанное без «Аксель»")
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
        Speaker(tts["voice"], tts["rate"], tts["volume"]).say(args.say)
        return 0
    if args.wav:
        try:
            model = load_model(resolve_path(cfg["vosk"]["model_path"]))
        except ModelNotFoundError as e:
            print(e, file=sys.stderr)
            return 1
        print(recognize_wav(model, args.wav))
        return 0

    try:
        return run_echo(cfg) if args.echo else run_assistant(cfg)
    except KeyboardInterrupt:
        print("\nВыход.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
