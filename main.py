"""Axel — точка входа.

Этап 1: проверка связки «микрофон → распознавание → голосовой ответ».
Скажите фразу, Axel покажет текст и повторит его вслух.
Скажите «стоп» или нажмите Ctrl+C, чтобы выйти.

    python main.py               # демо-режим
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
from core.recognizer import ModelNotFoundError, load_model, recognize_wav
from core.speaker import Speaker, default_engine
from core.whisper_stt import make_recognizer

STOP_WORDS = {"стоп", "выход", "хватит"}


def _setup_console() -> None:
    # чтобы русский текст нормально печатался в консоли Windows
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def run_demo(cfg: dict) -> int:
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
            if STOP_WORDS & set(text.split()):
                speaker.say("До свидания")
                return 0
            speaker.say(f"Вы сказали: {text}")


def main(argv: list[str] | None = None) -> int:
    _setup_console()
    parser = argparse.ArgumentParser(description="Axel — голосовой помощник")
    parser.add_argument("--config", help="путь к config.json")
    parser.add_argument("--devices", action="store_true", help="показать микрофоны")
    parser.add_argument("--voices", action="store_true", help="показать голоса")
    parser.add_argument("--say", metavar="ТЕКСТ", help="произнести текст и выйти")
    parser.add_argument("--lang", default="ru", choices=["ru", "en"], help="язык для --say")
    parser.add_argument("--wav", metavar="ФАЙЛ", help="распознать WAV-файл и выйти")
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

    try:
        return run_demo(cfg)
    except KeyboardInterrupt:
        print("\nВыход.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
