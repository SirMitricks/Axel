"""Управление музыкой, которая уже играет: пауза/играть, следующий, предыдущий трек.

Работает через системные медиаклавиши Windows, поэтому подходит для любого
плеера: Яндекс Музыка, YouTube в браузере, Spotify, AIMP…
"""
from __future__ import annotations

import re
import sys

from commands.numparse import numbers
from commands.phrases import say

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
STEP = 2          # одно нажатие клавиши громкости в Windows = 2 %
DEFAULT_PCT = 10  # «громче» / «тише» без числа
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x1, 0x2


def press(vk: int) -> None:
    """Нажать и отпустить медиаклавишу."""
    if sys.platform != "win32":
        raise OSError("медиаклавиши есть только в Windows")
    import ctypes
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
    user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)


def play_pause(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    press(VK_MEDIA_PLAY_PAUSE)
    words = text.split()
    pausing = any(w.startswith(("пауз", "останов", "постав", "приостан", "выключ", "pause", "stop"))
                  for w in words)
    return say("media_pause" if pausing else "media_play", lang)


def next_track(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    press(VK_MEDIA_NEXT_TRACK)
    return say("media_next", lang)


def prev_track(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    press(VK_MEDIA_PREV_TRACK)
    return say("media_prev", lang)


_LOUDER = ("громч", "погромч", "прибав", "увелич", "louder", "up")
_MUCH = ("намного", "сильно", "гораздо", "очень", "much", "lot")
_MAX = ("максим", "max", "full")


def _percent(text: str) -> int | None:
    """Число из фразы: «громче на двадцать» → 20 (проценты)."""
    found = numbers(text)
    if found:
        return max(0, min(100, found[0][0]))
    digits = re.findall(r"\d+", text)
    return max(0, min(100, int(digits[0]))) if digits else None


def volume(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """«громче», «сделай потише», «громче на двадцать», «громкость на максимум»."""
    words = text.split()
    up = any(w.startswith(_LOUDER) for w in words)
    if any(w.startswith(_MAX) for w in words):
        for _ in range(100 // STEP):
            press(VK_VOLUME_UP)
        return say("volume_max", lang)
    pct = _percent(text)
    if pct is None:
        pct = DEFAULT_PCT * (2 if any(w.startswith(_MUCH) for w in words) else 1)
    for _ in range(max(1, pct // STEP)):
        press(VK_VOLUME_UP if up else VK_VOLUME_DOWN)
    return say("volume_up" if up else "volume_down", lang)


def mute(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """«выключи звук» / «включи звук» — клавиша Mute (переключатель)."""
    press(VK_VOLUME_MUTE)
    words = text.split()
    on = any(w.startswith(("включ", "верни", "unmute")) for w in words) and \
        not any(w.startswith(("выключ", "отключ")) for w in words)
    return say("volume_unmute" if on else "volume_mute", lang)
