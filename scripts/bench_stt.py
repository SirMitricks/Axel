"""Сравнить Vosk и faster-whisper на коротких командах: точность и скорость.

    pip install faster-whisper
    python scripts/bench_stt.py                    # фразы озвучивает голос Windows
    python scripts/bench_stt.py --record 4         # плюс 4 секунды вашей речи с микрофона
    python scripts/bench_stt.py --models base small --threads 4

Первый запуск скачивает модели Whisper (base ~150 МБ, small ~500 МБ).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import load_config, resolve_path  # noqa: E402

PHRASES = [
    "переименуй файл в бэкэнд",
    "открой папку загрузки",
    "создай файл отчёт за декабрь",
    "включи следующий трек",
    "найди рецепт пиццы",
]


def sapi_to_wav(text: str, path: Path, voice_hint: str = "pavel") -> None:
    """Озвучить фразу голосом Windows в WAV 16 кГц моно."""
    import comtypes.client

    sp = comtypes.client.CreateObject("SAPI.SpVoice")
    from core.speaker import SapiEngine

    for t in SapiEngine._tokens(sp):
        if voice_hint in t.GetDescription().lower():
            sp.Voice = t
            break
    fmt = comtypes.client.CreateObject("SAPI.SpAudioFormat")
    fmt.Type = 18  # SAFT16kHz16BitMono
    stream = comtypes.client.CreateObject("SAPI.SpFileStream")
    stream.Format = fmt
    stream.Open(str(path), 3)  # SSFMCreateForWrite
    sp.AudioOutputStream = stream
    sp.Speak(text, 0)
    stream.Close()


def record_wav(seconds: float, path: Path, device=None) -> None:
    import sounddevice as sd

    print(f"Говорите {seconds:g} с …", flush=True)
    data = sd.rec(int(seconds * 16000), samplerate=16000, channels=1, dtype="int16", device=device)
    sd.wait()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(data.tobytes())


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / wf.getframerate()


def rss_mb() -> str:
    try:
        import psutil

        return f"{psutil.Process(os.getpid()).memory_info().rss / 2**20:.0f} МБ"
    except ImportError:
        return "?"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="*", default=["base", "small"])
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--beam", type=int, default=1)
    parser.add_argument("--record", type=float, default=0, help="записать N секунд с микрофона")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="axel_bench_"))
    samples: list[tuple[str, Path]] = []
    for i, text in enumerate(PHRASES):
        path = tmp / f"tts_{i}.wav"
        sapi_to_wav(text, path)
        samples.append((text, path))
    if args.record:
        path = tmp / "mic.wav"
        record_wav(args.record, path, load_config()["audio"]["device"])
        samples.append(("(ваша речь)", path))

    print(f"\n=== Vosk ({load_config()['vosk']['model_path']}) ===")
    from core.recognizer import load_model, recognize_wav

    model = load_model(resolve_path(load_config()["vosk"]["model_path"]))
    for text, path in samples:
        t = time.perf_counter()
        out = recognize_wav(model, path)
        print(f"{time.perf_counter() - t:5.2f} с / {wav_seconds(path):.1f} с аудио | {text!r} → {out!r}")

    from faster_whisper import WhisperModel

    for name in args.models:
        t = time.perf_counter()
        wm = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=args.threads)
        print(f"\n=== faster-whisper {name} int8, {args.threads} потока, beam {args.beam} "
              f"(загрузка {time.perf_counter() - t:.1f} с, память процесса {rss_mb()}) ===")
        for text, path in samples:
            t = time.perf_counter()
            segments, _ = wm.transcribe(str(path), language="ru", beam_size=args.beam,
                                        vad_filter=False, condition_on_previous_text=False)
            out = " ".join(s.text.strip() for s in segments)
            print(f"{time.perf_counter() - t:5.2f} с / {wav_seconds(path):.1f} с аудио | {text!r} → {out!r}")
        print(f"память процесса после распознавания: {rss_mb()}")
        del wm


if __name__ == "__main__":
    main()
