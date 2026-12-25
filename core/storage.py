"""Маленькое хранилище данных Axel: заметки, напоминания, последний город погоды.

Файлы JSON лежат в папке data/ проекта (в git не попадают).
Запись атомарная: сначала во временный файл, потом замена, чтобы при
выключении ПК посреди записи файл не испортился.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from core import paths

DATA_DIR = paths.user_dir() / "data"
_lock = threading.Lock()


def data_path(name: str) -> Path:
    return DATA_DIR / name


def load_json(name: str, default: Any) -> Any:
    path = data_path(name)
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(name: str, data: Any) -> None:
    path = data_path(name)
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
