"""Команды для окна Axel: «покажи окно», «спрячь окно», «открой настройки».

Окно (gui/app.py) регистрирует обработчик через set_handler. Без окна
(консольный режим) «открой настройки» открывает параметры Windows.
"""
from __future__ import annotations

from typing import Callable

from commands.phrases import say

_handler: Callable[[str], None] | None = None


def set_handler(fn: Callable[[str], None] | None) -> None:
    global _handler
    _handler = fn


def _call(action: str) -> bool:
    if _handler is None:
        return False
    _handler(action)
    return True


def show_window(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("ui_show" if _call("show") else "ui_no_window", lang)


def hide_window(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("ui_hide" if _call("hide") else "ui_no_window", lang)


def open_settings(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    words = text.split()
    # «параметры windows», «настройки компьютера» — системные параметры
    system = any(w.startswith(("windows", "виндовс", "компьют", "систем", "пк")) for w in words)
    if not system and _call("settings"):
        return say("ui_settings", lang)
    from commands import apps
    return apps.open_app("параметры windows", lang)
