"""Команды браузера."""
from __future__ import annotations

import webbrowser

from commands.phrases import say

HOME_PAGE = "about:blank"


def open_browser(url: str | None = None) -> str:
    """Открыть браузер по умолчанию (Windows сам выбирает, какой)."""
    webbrowser.open(url or HOME_PAGE, new=2)
    return say("open_browser")
