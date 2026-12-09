"""Прослушать голоса Silero, чтобы выбрать подходящий.

    python scripts/silero_voices.py                       # русские: aidar, eugene
    python scripts/silero_voices.py --lang en --speakers en_0 en_1 en_2 en_3
    python scripts/silero_voices.py --lang en --range 0 20 --save

У английской модели v3_en 118 голосов (en_0 … en_117), пол в документации
не указан, поэтому их удобно прослушать подряд. --save сохраняет WAV в
models/silero/samples/ вместо воспроизведения.
Выбранный голос пишется в config.json: tts.silero.languages.<lang>.speaker.
"""
from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import load_config, resolve_path  # noqa: E402
from core.speaker import SILERO_DEFAULTS, SileroEngine  # noqa: E402

TEXT = {
    "ru": "Привет! Меня зовут Аксель. Сейчас пятнадцать часов двадцать минут.",
    "en": "Hello! My name is Axel. It is twenty past three in the afternoon.",
}


def save_wav(path: Path, audio, sample_rate: int) -> None:
    import numpy as np

    data = (np.clip(np.asarray(audio), -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lang", default="ru", choices=["ru", "en"])
    parser.add_argument("--speakers", nargs="*", help="имена голосов")
    parser.add_argument("--range", nargs=2, type=int, metavar=("ОТ", "ДО"),
                        help="для en: голоса en_ОТ … en_ДО-1")
    parser.add_argument("--text", help="свой текст")
    parser.add_argument("--save", action="store_true", help="сохранить WAV вместо воспроизведения")
    args = parser.parse_args()

    silero_cfg = {**SILERO_DEFAULTS, **(load_config()["tts"].get("silero") or {})}
    spec = dict(silero_cfg["languages"][args.lang])
    if args.speakers:
        speakers = args.speakers
    elif args.range:
        speakers = [f"en_{i}" for i in range(*args.range)]
    else:
        speakers = ["aidar", "eugene"] if args.lang == "ru" else [f"en_{i}" for i in range(10)]

    engine = SileroEngine(
        languages={args.lang: spec},
        model_dir=resolve_path(silero_cfg["model_dir"]),
        sample_rate=silero_cfg["sample_rate"],
        threads=silero_cfg["threads"],
    )
    engine.load()
    out_dir = resolve_path(silero_cfg["model_dir"]) / "samples"
    text = args.text or TEXT[args.lang]
    for name in speakers:
        engine.languages[args.lang]["speaker"] = name
        print(f"Голос: {name}")
        if args.save:
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{args.lang}_{name}.wav"
            save_wav(path, engine.synthesize(text, args.lang), engine.sample_rate)
            print(f"  сохранён: {path}")
        else:
            engine.say(text, args.lang)


if __name__ == "__main__":
    main()
