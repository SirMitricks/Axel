"""Свои команды (макросы) из config.json, раздел "custom_commands".

Пример:
    "custom_commands": [
      {"phrases": ["рабочий режим", "work mode"],
       "actions": [{"app": "telegram"}, {"app": "vscode"},
                   {"url": "https://github.com"}, {"run": "C:\\\\Tools\\\\script.bat"}],
       "reply": "Включаю рабочий режим"}
    ]

Действия: app — программа из списка Axel (ключ: telegram, steam, vscode…),
site — сайт из списка (youtube, github…), url — любая ссылка,
run — файл или программа по пути, folder — папка.
Свои команды проверяются раньше встроенных.
"""
from __future__ import annotations

import os
import webbrowser
from pathlib import Path

from commands.phrases import say


def load_commands(cfg: dict | None = None) -> list[dict]:
    if cfg is None:
        from core.config import load_config
        try:
            cfg = load_config()
        except Exception:
            return []
    items = cfg.get("custom_commands") or []
    return [c for c in items if isinstance(c, dict) and c.get("phrases")]


def _norm(text: str) -> str:
    from core.dispatcher import normalize
    return normalize(text)


def find(text: str, commands: list[dict] | None = None) -> dict | None:
    """Команда, одна из фраз которой целиком входит в сказанное."""
    padded = f" {_norm(text)} "
    best, best_len = None, 0
    for cmd in commands if commands is not None else load_commands():
        for phrase in cmd["phrases"]:
            p = _norm(phrase)
            if p and f" {p} " in padded and len(p) > best_len:
                best, best_len = cmd, len(p)
    return best


def _do(action: dict) -> None:
    from commands import apps, web
    if "app" in action:
        app = apps.load_apps().get(action["app"])
        if app is None or not apps._launch(app):
            raise OSError(f"не удалось запустить {action['app']}")
    elif "site" in action:
        site = web.SITES.get(action["site"])
        if site is None:
            raise OSError(f"нет сайта {action['site']}")
        webbrowser.open(site["url"])
    elif "url" in action:
        webbrowser.open(action["url"])
    elif "run" in action or "folder" in action:
        path = os.path.expandvars(action.get("run") or action["folder"])
        if not Path(path).exists():
            raise OSError(f"нет файла {path}")
        os.startfile(path)  # type: ignore[attr-defined]


def run(cmd: dict, lang: str = "ru") -> str:
    errors = []
    for action in cmd.get("actions", []):
        try:
            _do(action)
        except Exception as exc:
            errors.append(str(exc))
    if errors:
        return say("custom_partial", lang) + " (" + "; ".join(errors) + ")"
    return cmd.get("reply") or say("custom_done", lang)
