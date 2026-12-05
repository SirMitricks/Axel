"""Команды браузера."""
from __future__ import annotations

import shlex
import subprocess
import sys
import webbrowser
from pathlib import Path

from commands.phrases import say

# Запасной вариант, если браузер по умолчанию не удалось найти в реестре.
FALLBACK_URL = "https://ya.ru"

_USER_CHOICE = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"


def exe_from_command(command: str) -> str | None:
    """'"C:\\...\\chrome.exe" --single-argument %1' -> 'C:\\...\\chrome.exe'."""
    command = command.strip()
    if not command:
        return None
    if command.startswith('"'):
        end = command.find('"', 1)
        return command[1:end] if end > 0 else None
    # без кавычек: берём всё до ".exe" включительно (путь может содержать пробелы)
    low = command.lower()
    idx = low.find(".exe")
    if idx >= 0:
        return command[: idx + 4]
    return shlex.split(command, posix=False)[0]


def default_browser_exe() -> str | None:
    """Путь к exe браузера по умолчанию из реестра Windows (или None)."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _USER_CHOICE) as key:
            prog_id, _ = winreg.QueryValueEx(key, "ProgId")
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{prog_id}\shell\open\command") as key:
            command, _ = winreg.QueryValueEx(key, "")
    except OSError:
        return None
    exe = exe_from_command(command)
    return exe if exe and Path(exe).exists() else None


def open_browser(url: str | None = None) -> str:
    """Открыть браузер по умолчанию. Без url — просто запустить браузер."""
    if url:
        webbrowser.open(url, new=2)
        return say("open_browser")
    exe = default_browser_exe()
    if exe:
        subprocess.Popen([exe])
    else:
        webbrowser.open(FALLBACK_URL, new=2)
    return say("open_browser")
