"""Занят ли микрофон другой программой (Windows).

Основной способ — звуковая система Windows (WASAPI, через pycaw): у каждого
устройства записи есть список сессий, активная сессия чужого процесса значит,
что кто-то пишет звук прямо сейчас. Это видит и диктовку в Claude.

Запасной способ (если pycaw нет): Windows записывает в реестр, какие программы сейчас пользуются микрофоном:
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


_ACTIVE = 1          # AudioSessionStateActive
_E_CAPTURE = 1       # EDataFlow.eCapture
_DEVICE_ACTIVE = 1   # DEVICE_STATE_ACTIVE


class WasapiCaptureMonitor:
    """Какие процессы сейчас записывают звук с любого микрофона."""

    def __init__(self, refresh_devices: float = 10.0):
        import comtypes  # noqa: F401  (инициализирует COM в этом потоке)
        from pycaw.pycaw import AudioUtilities  # noqa: F401

        self._refresh = refresh_devices
        self._managers: list = []
        self._loaded_at = float("-inf")

    def _load_managers(self) -> None:
        import time

        import comtypes
        from pycaw.pycaw import AudioUtilities, IAudioSessionManager2

        if time.monotonic() - self._loaded_at < self._refresh:
            return
        managers = []
        enum = AudioUtilities.GetDeviceEnumerator()
        coll = enum.EnumAudioEndpoints(_E_CAPTURE, _DEVICE_ACTIVE)
        for i in range(coll.GetCount()):
            dev = coll.Item(i)
            try:
                iface = dev.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
                managers.append(iface.QueryInterface(IAudioSessionManager2))
            except Exception:
                log.debug("не удалось открыть сессии устройства записи", exc_info=True)
        self._managers = managers
        self._loaded_at = time.monotonic()

    def active_pids(self) -> set[int]:
        from pycaw.pycaw import IAudioSessionControl2

        self._load_managers()
        pids: set[int] = set()
        for mgr in self._managers:
            sessions = mgr.GetSessionEnumerator()
            for i in range(sessions.GetCount()):
                ctl = sessions.GetSession(i)
                if ctl is None or ctl.GetState() != _ACTIVE:
                    continue
                pid = ctl.QueryInterface(IAudioSessionControl2).GetProcessId()
                if pid:
                    pids.add(pid)
        return pids

    def others_recording(self) -> set[int]:
        import os

        return self.active_pids() - {os.getpid()}


_monitor: Optional[WasapiCaptureMonitor] = None
_monitor_failed = False


def other_app_uses_mic() -> bool:
    """True, если микрофон пишет другая программа. Сначала WASAPI, потом реестр."""
    global _monitor, _monitor_failed
    if sys.platform != "win32":
        return False
    if not _monitor_failed:
        try:
            if _monitor is None:
                _monitor = WasapiCaptureMonitor()
            pids = _monitor.others_recording()
            if pids:
                log.debug("микрофон пишут процессы: %s", sorted(pids))
            return bool(pids)
        except ImportError:
            log.info("pycaw не установлен — проверяю занятость микрофона по реестру")
            _monitor_failed = True
        except Exception:
            log.warning("WASAPI-проверка микрофона не удалась, перехожу на реестр",
                        exc_info=True)
            _monitor_failed = True
    apps = apps_using_mic()
    if apps:
        log.debug("микрофон занят: %s", apps)
    return bool(apps)
