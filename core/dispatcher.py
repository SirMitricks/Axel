"""Разбор распознанной фразы и вызов нужной команды.

На вход: текст от распознавателя (Vosk), например "аксель который час".
На выход: фраза для голосового ответа.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from commands import apps, info, web
from commands.phrases import say

# Совпадает со списком из core/wakeword.py (этап 2).
WAKE_WORDS = ("аксель", "акселя", "аксел", "оксель", "аксаль")
FILLER_WORDS = ("пожалуйста", "please")


def normalize(text: str) -> str:
    """Строчные буквы, ё→е, без пунктуации, без слова активации и вежливых слов."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^\w\s-]", " ", text)
    words = [w for w in text.split() if w not in WAKE_WORDS and w not in FILLER_WORDS]
    return " ".join(words)


@dataclass
class Intent:
    name: str
    # Каждый элемент — набор слов, которые должны встретиться вместе.
    # Достаточно совпадения любого набора. Слово сравнивается по началу (основе).
    patterns: list[tuple[str, ...]]
    handler: Callable[[str], str]

    def matches(self, words: list[str]) -> bool:
        return any(all(any(w.startswith(stem) for w in words) for stem in pattern)
                   for pattern in self.patterns)


# Порядок важен: более конкретные намерения выше.
OPEN_VERBS = ("откр", "запуст", "включ")
CLOSE_VERBS = ("закр", "заверш", "выйд")

INTENTS: list[Intent] = [
    Intent("close_app", [(v,) for v in CLOSE_VERBS], apps.close_app),
    Intent("open_browser", [(v, "браузер") for v in OPEN_VERBS] + [("браузер",)],
           lambda _: web.open_browser()),
    Intent("time", [("котор", "час"), ("сколько", "врем"), ("врем",)],
           lambda _: info.current_time()),
    Intent("date", [("како", "числ"), ("како", "сегодня", "ден"), ("дат",), ("числ",)],
           lambda _: info.current_date()),
    Intent("open_app", [(v,) for v in OPEN_VERBS], apps.open_app),
]


def register(intent: Intent, first: bool = False) -> None:
    """Добавить намерение (для команд из других модулей)."""
    INTENTS.insert(0, intent) if first else INTENTS.append(intent)


def detect(text: str) -> tuple[Intent | None, str]:
    clean = normalize(text)
    words = clean.split()
    for intent in INTENTS:
        if intent.matches(words):
            return intent, clean
    return None, clean


def handle(text: str) -> str:
    intent, clean = detect(text)
    if intent is None:
        return say("unknown")
    try:
        return intent.handler(clean)
    except Exception as exc:  # команда не должна ронять помощника
        return say("error", error=str(exc))
