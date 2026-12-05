"""Управление музыкой, которая уже играет: пауза/играть, следующий, предыдущий трек.

Работает через системные медиаклавиши Windows, поэтому подходит для любого
плеера: Яндекс Музыка, YouTube в браузере, Spotify, AIMP…
"""
from __future__ import annotations

import sys

from commands.phrases import say

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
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
