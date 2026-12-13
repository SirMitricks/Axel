"""Замер: теряется ли начало команды после «Аксель» и сколько ждать ответа.

Без микрофона: фразы озвучивает SAPI (Windows) в WAV, потом звук идёт
чанками через тот же детектор и распознаватель команд, что в main.py.

    python scripts/bench_wake.py                 # как сейчас
    python scripts/bench_wake.py --no-preroll    # как было (для сравнения)
    python scripts/bench_wake.py --blocksize 1600

Печатает для каждой фразы: что распознано, сколько звука прошло от конца
речи до конца фразы (решает Vosk) и сколько думал облачный распознаватель.
"""
from __future__ import annotations

import argparse
import array
import os
import sys
import tempfile
import time
import wave

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.config import load_config, resolve_path  # noqa: E402
from core.recognizer import load_model  # noqa: E402
from core.wakeword import (  # noqa: E402
    WakeConfig, WakeLoop, WakeWordDetector, make_start_verifier,
)
from core.whisper_stt import make_recognizer  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")

# (что произносим, ожидаемое начало команды). "|" — пауза 0.8 с.
PHRASES = [
    ("Аксель, открой браузер", "открой"),
    ("Аксель открой блокнот", "открой"),
    ("Аксель, сколько времени", "сколько"),
    ("Аксель | открой стим", "открой"),
    ("Аксель, включи музыку", "включи"),
]


def sapi_wav(text: str, path: str, sr: int = 16000) -> None:
    import comtypes.client

    voice = comtypes.client.CreateObject("SAPI.SpVoice")
    for tok in voice.GetVoices():
        if "Irina" in tok.GetDescription() or "Russian" in tok.GetDescription():
            voice.Voice = tok
            break
    stream = comtypes.client.CreateObject("SAPI.SpFileStream")
    fmt = comtypes.client.CreateObject("SAPI.SpAudioFormat")
    fmt.Type = 18  # SAFT16kHz16BitMono
    stream.Format = fmt
    stream.Open(path, 3)
    voice.AudioOutputStream = stream
    for i, part in enumerate(text.split("|")):
        if i:
            voice.Speak('<silence msec="800"/>', 8)  # SVSFIsXML
        voice.Speak(part.strip())
    stream.Close()


def read_pcm(path: str) -> bytes:
    with wave.open(path, "rb") as w:
        return w.readframes(w.getnframes())


def peak(chunk: bytes) -> int:
    a = array.array("h", chunk)
    return max((abs(x) for x in a), default=0)


class WavListener:
    def __init__(self, chunks):
        self._chunks = chunks

    def chunks(self, timeout=None):
        return iter(self._chunks)


class Quiet:
    def say(self, *a, **k):
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocksize", type=int, default=None)
    ap.add_argument("--no-preroll", action="store_true")
    ap.add_argument("--end-silence", type=float, default=None,
                    help="0 — ждать конца фразы от Vosk, как раньше")
    args = ap.parse_args()

    cfg = load_config()
    sr = cfg["audio"]["sample_rate"]
    bs = args.blocksize or cfg["audio"]["blocksize"]
    model = load_model(resolve_path(cfg["vosk"]["model_path"]))
    wcfg = WakeConfig.from_dict(cfg.get("wakeword"))
    if args.end_silence is not None:
        wcfg.end_silence = args.end_silence
    rec = make_recognizer(cfg, model, resolve_path("."))
    print(f"распознаватель: {type(rec).__name__}"
          f"{' + ' + type(rec.transcriber).__name__ if hasattr(rec, 'transcriber') else ''},"
          f" чанк {bs * 1000 // sr} мс, preroll {'выкл' if args.no_preroll else 'вкл'},"
          f" конец фразы {'Vosk' if not wcfg.end_silence else f'{wcfg.end_silence} с тишины'}")

    tmp = tempfile.mkdtemp()
    for i, (say, expect) in enumerate(PHRASES):
        path = os.path.join(tmp, f"p{i}.wav")
        sapi_wav(say, path, sr)
        pcm = b"\0" * (sr * 2 // 2) + read_pcm(path) + b"\0" * (sr * 2 * 3)
        step = bs * 2
        chunks = [pcm[j:j + step] for j in range(0, len(pcm), step)]
        speech_end = max(k for k, c in enumerate(chunks) if peak(c) > 500)

        detector = WakeWordDetector(model, sr, wcfg.words, require_start=True,
                                    verifier=make_start_verifier(model, sr, wcfg.words))
        if args.no_preroll:
            orig = detector.feed

            def feed(c, _o=orig, _d=detector):
                hit = _o(c)
                _d.last_phrase = []
                return hit
            detector.feed = feed

        marks = {}
        idx = [-1]
        orig_accept = rec.accept

        def accept(chunk, _o=orig_accept):
            marks["n"] = marks.get("n", 0) + 1
            t = time.perf_counter()
            res = _o(chunk)
            if res is not None and res and "end_chunk" not in marks:
                marks["end_chunk"] = idx[0]
                marks["stt"] = time.perf_counter() - t
            return res
        rec.accept = accept
        orig_final = rec.final

        def final(_o=orig_final):
            t = time.perf_counter()
            res = _o()
            if res and "end_chunk" not in marks:
                marks["end_chunk"] = idx[0]
                marks["stt"] = time.perf_counter() - t
            return res
        rec.final = final

        got = []
        clock_t = [0.0]

        def clock():  # время звука, а не настенное
            return clock_t[0]

        loop = WakeLoop(WavListener(chunks), detector, rec, Quiet(),
                        lambda text, alt: got.append(text), config=wcfg,
                        beep=lambda f, ms: None, clock=clock)
        # время звука двигаем по мере чтения чанков
        src = chunks

        def ticking():
            for c in src:
                idx[0] += 1
                clock_t[0] += len(c) / 2 / sr
                yield c
        loop.listener = WavListener(list(src))
        loop.listener.chunks = lambda timeout=None: ticking()
        loop.run()
        rec.accept = orig_accept
        rec.final = orig_final

        text = got[0] if got else ""
        ok = text.split()[:1] == [expect]
        tail = "?"
        if "end_chunk" in marks:
            tail = f"{(marks['end_chunk'] - speech_end) * bs / sr:.2f} с"
        print(f"{'OK ' if ok else 'ПОТЕРЯ'} «{say}» → «{text}» | конец фразы через {tail}"
              f" после речи | облако {marks.get('stt', 0):.2f} с")
    return 0


if __name__ == "__main__":
    sys.exit(main())
