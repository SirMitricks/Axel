"""Занят ли микрофон другой программой (Windows).

Windows записывает в реестр, какие программы сейчас пользуются микрофоном:
HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\
ConsentStore\\microphone. У программы, которая пишет микрофон прямо сейчас,
LastUsedTimeStop == 0. Сам Axel (python.exe) из проверки исключается.

Так Axel ставит себя на автопаузу, пока ты диктуешь в Claude, говоришь в
Discord и т. п.
"""
from __future__ import annotations

import logging
import sys
from typing import Iterable, Iterator, Optional

log = logging.getLogger(__name__)

_BASE = (r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager"
         r"\ConsentStore\microphone")


def _norm(path: str) -> str:
    return path.lower().replace("\\", "#").replace("/", "#")


def own_executables() -> set[str]:
    paths = {sys.executable, getattr(sys, "_base_executable", "")}
    return {_norm(p) for p in paths if p}


def _in_use(key) -> bool:
    import winreg

    try:
        stop, _ = winreg.QueryValueEx(key, "LastUsedTimeStop")
        start, _ = winreg.QueryValueEx(key, "LastUsedTimeStart")
    except OSError:
        return False
    return stop == 0 and start > 0


def _subkeys(key) -> Iterator[str]:
    import winreg

    i = 0
    while True:
        try:
            yield winreg.EnumKey(key, i)
        except OSError:
            return
        i += 1


def apps_using_mic(exclude: Optional[Iterable[str]] = None) -> list[str]:
    """Имена программ, которые сейчас пишут микрофон (кроме exclude)."""
    if sys.platform != "win32":
        return []
    import winreg

    skip = {_norm(e) for e in (exclude if exclude is not None else own_executables())}
    found: list[str] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _BASE)
    except OSError:
        return []
    with root:
        for name in _subkeys(root):
            try:
                sub = winreg.OpenKey(root, name)
            except OSError:
                continue
            with sub:
                if name == "NonPackaged":
                    for exe in _subkeys(sub):
                        if exe.lower() in skip:
                            continue
                        try:
                            with winreg.OpenKey(sub, exe) as k:
                                if _in_use(k):
                                    found.append(exe.replace("#", "\\"))
                        except OSError:
                            continue
                elif _in_use(sub):
                    found.append(name)
    return found


def other_app_uses_mic() -> bool:
    apps = apps_using_mic()
    if apps:
        log.debug("микрофон занят: %s", apps)
    return bool(apps)
