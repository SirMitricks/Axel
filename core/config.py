"""Загрузка настроек из config.json.

Отсутствующие ключи берутся из DEFAULTS, поэтому в config.json можно указать
только то, что хочется поменять. Секции других модулей (например
"wakeword") проходят как есть.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from core import paths

PROJECT_ROOT = paths.app_dir()          # программа и модели
DEFAULT_CONFIG_PATH = paths.user_dir() / "config.json"

DEFAULTS: dict[str, Any] = {
    "audio": {
        # None — микрофон по умолчанию в Windows; можно номер или часть названия
        "device": None,
        "sample_rate": 16000,
        # 4000 сэмплов = 0,25 с на чанк
        "blocksize": 4000,
    },
    "vosk": {
        # относительный путь считается от папки проекта
        "model_path": "models/vosk-model-small-ru-0.22",
    },
    "stt": {
        # распознавание текста команды: "vosk", "google" (бесплатно, без ключа),
        # "yandex" или "groq" (облако с ключом),
        # "whisper" (локально);
        # начало и конец фразы в любом случае определяет Vosk
        "engine": "vosk",
        "yandex": {},   # значения по умолчанию в core/whisper_stt.py
        "groq": {},
        "whisper": {},
    },
    "tts": {
        # "silero" — нейросетевой голос (нужен torch), "sapi" — голоса Windows
        "engine": "sapi",
        # "male" или "female": каким голосом говорить и по-русски, и по-английски.
        # Спикеры по умолчанию — core/speaker.py VOICE_PRESETS; свои можно задать в
        # "voices": {"female": {"ru": "baya", "en": "en_0", "windows_ru": "Irina", "windows_en": "Zira"}}
        "gender": "male",
        "voices": {},
        # голоса Windows (основной для "sapi" и запасной для "silero"):
        # часть названия ("Pavel", "Irina"); None — первый голос нужного языка
        "voice": None,
        "voice_en": None,
        "rate": 180,
        "volume": 1.0,
        "silero": {
            "model_dir": "models/silero",
            "sample_rate": 48000,
            "threads": 4,
            "languages": {
                "ru": {"model": "v5_5_ru", "speaker": "aidar"},
                "en": {"model": "v3_en", "speaker": "en_0"},
            },
        },
    },
    # город для «какая погода» без города; None — Axel спросит или возьмёт последний
    "weather": {"city": None},
    "gui": {
        "start_minimized": False,   # сразу в трей
        "speak_typed": True,        # озвучивать ответы на команды, набранные текстом
        "theme": "dark",
    },
}


def _merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Прочитать config.json и дополнить значениями по умолчанию.

    Если файла нет, возвращаются только значения по умолчанию.
    """
    path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    data: dict[str, Any] = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError(f"{path}: ожидался JSON-объект")
    return _merge(DEFAULTS, data)


def resolve_path(value: str | Path, root: Path = PROJECT_ROOT) -> Path:
    """Относительный путь из конфига → абсолютный от папки проекта."""
    p = Path(value)
    return p if p.is_absolute() else root / p


def save_config(updates: dict[str, Any], path: str | Path | None = None) -> None:
    """Записать изменения в config.json, сохранив остальные ключи файла.

    updates сливается с тем, что уже лежит в файле (не с DEFAULTS), поэтому
    в файл попадают только явно заданные настройки.
    """
    import os

    path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    data: dict[str, Any] = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
    data = _merge(data, updates)
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
