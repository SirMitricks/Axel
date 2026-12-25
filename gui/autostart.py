"""Запуск Axel вместе с Windows: запись в HKCU\\...\\Run (права администратора не нужны)."""
from __future__ import annotations

import sys
from pathlib import Path

from core import paths

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Axel"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def launch_command() -> str:
    """Установленный Axel.exe или pythonw.exe (без консоли) + Axel.pyw из папки проекта."""
    if paths.is_installed():
        return f'"{sys.executable}" --minimized'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    runner = pyw if pyw.exists() else exe
    return f'"{runner}" "{PROJECT_ROOT / "Axel.pyw"}" --minimized'


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, NAME)
        return True
    except OSError:
        return False


def set_enabled(on: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, NAME)
            except FileNotFoundError:
                pass
