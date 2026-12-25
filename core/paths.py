"""Где лежат файлы Axel.

Из исходников всё рядом с кодом, как раньше: config.json, data/, logs/, models/.

У установленного Axel (Axel.exe из AxelSetup.exe) папка программы отделена от
данных пользователя, поэтому обновление и удаление не трогают настройки:

* app_dir()  — папка с Axel.exe: программа и models/;
* user_dir() — %LOCALAPPDATA%\\Axel: config.json, data/, logs/.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

_SOURCE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_NAME = "config.default.json"


def is_installed() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    return Path(sys.executable).parent if is_installed() else _SOURCE_ROOT


def user_dir() -> Path:
    if not is_installed():
        return _SOURCE_ROOT
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / "AppData" / "Local") / "Axel"


def prepare_user_dir() -> None:
    """Первый запуск установленного Axel: папка данных и config.json по умолчанию."""
    if not is_installed():
        return
    folder = user_dir()
    folder.mkdir(parents=True, exist_ok=True)
    config, default = folder / "config.json", app_dir() / DEFAULT_CONFIG_NAME
    if not config.exists() and default.exists():
        shutil.copyfile(default, config)


def native_path(path: str | Path) -> str:
    """Путь для библиотек на C++, которые в Windows не понимают кириллицу (Vosk).

    Если в абсолютном пути есть русские буквы (C:\\Users\\Иван\\…), берём путь
    относительно текущей папки: Axel при запуске переходит в app_dir().
    """
    text = str(path)
    if text.isascii():
        return text
    try:
        relative = os.path.relpath(text)
    except ValueError:      # другой диск
        return text
    return relative if relative.isascii() else text
