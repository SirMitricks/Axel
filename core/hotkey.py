"""Глобальная горячая клавиша Windows (RegisterHotKey) в отдельном потоке.

    start_hotkey("ctrl+alt+a", loop.toggle_pause)
"""
from __future__ import annotations

import logging
import sys
import threading
from typing import Callable, Optional

log = logging.getLogger(__name__)

_MODS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}
_MOD_NOREPEAT = 0x4000
_WM_HOTKEY = 0x0312
_NAMED = {f"f{i}": 0x6F + i for i in range(1, 25)}
_NAMED.update({"space": 0x20, "pause": 0x13, "scrolllock": 0x91})


def parse_hotkey(spec: str) -> tuple[int, int]:
    """«ctrl+alt+a» → (модификаторы, код клавиши)."""
    mods, vk = 0, None
    for part in spec.lower().replace(" ", "").split("+"):
        if part in _MODS:
            mods |= _MODS[part]
        elif part in _NAMED:
            vk = _NAMED[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        else:
            raise ValueError(f"не понимаю клавишу {part!r} в {spec!r}")
    if vk is None:
        raise ValueError(f"в {spec!r} нет основной клавиши")
    return mods, vk


def start_hotkey(spec: str, callback: Callable[[], None]) -> Optional[threading.Thread]:
    """Запустить поток с горячей клавишей. None, если не Windows или клавиша занята."""
    if sys.platform != "win32" or not spec:
        return None
    mods, vk = parse_hotkey(spec)
    ready = threading.Event()
    ok = {"v": False}

    def worker() -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, 1, mods | _MOD_NOREPEAT, vk):
            log.warning("горячая клавиша %s занята другой программой", spec)
            ready.set()
            return
        ok["v"] = True
        ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == _WM_HOTKEY:
                try:
                    callback()
                except Exception:
                    log.exception("ошибка в обработчике горячей клавиши")
        user32.UnregisterHotKey(None, 1)

    t = threading.Thread(target=worker, name="axel-hotkey", daemon=True)
    t.start()
    ready.wait(2)
    return t if ok["v"] else None
