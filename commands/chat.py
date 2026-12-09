"""Разговор: «как дела», «спасибо», «расскажи шутку», «кто ты», «молодец»."""
from __future__ import annotations

from commands.phrases import say


def how_are_you(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("chat_how", lang)


def thanks(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("chat_thanks", lang)


def joke(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("chat_joke", lang)


def who(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("chat_who", lang)


def praise(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("chat_praise", lang)
