"""Разбор распознанной фразы и вызов нужной команды.

Вход: текст от русской модели Vosk ("аксель который час") и, по желанию,
тексты других моделей: alt={"en": "axel what time is it"}.
Выход: фраза для голосового ответа (handle) или фраза + язык (respond).

Порядок выбора:
1. Русская фраза дала намерение — выполняем его и отвечаем по-русски.
   Если это команда про программу или сайт, а названия в русском тексте нет,
   название ищем в английском тексте.
2. Русская фраза ничего не дала, а английская дала — выполняем английскую
   и отвечаем по-английски.
3. Ничего не подошло — «не понял» по-русски.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from commands import apps, info, web
from commands.phrases import say

# Совпадает со списком из core/wakeword.py (этап 2) + английский вариант.
WAKE_WORDS = {
    "ru": ("аксель", "акселя", "аксел", "оксель", "аксаль"),
    "en": ("axel", "axle", "accel", "excel"),
}
FILLER_WORDS = ("пожалуйста", "please")


@dataclass
class Reply:
    text: str
    lang: str  # "ru" или "en" — каким голосом озвучивать


def normalize(text: str, lang: str = "ru") -> str:
    """Строчные буквы, ё→е, без пунктуации, без слова активации и вежливых слов."""
    text = (text or "").lower().replace("ё", "е")
    text = re.sub(r"[^\w\s-]", " ", text)
    skip = set(WAKE_WORDS.get(lang, ())) | set(FILLER_WORDS)
    return " ".join(w for w in text.split() if w not in skip)


# handler(text, lang, alt_text) -> str
Handler = Callable[[str, str, "str | None"], str]


@dataclass
class Intent:
    name: str
    # Каждый элемент — набор слов, которые должны встретиться вместе.
    # Достаточно совпадения любого набора. Слово сравнивается по началу (основе).
    patterns: list[tuple[str, ...]]
    handler: Handler

    def matches(self, words: list[str]) -> bool:
        return any(all(any(w.startswith(stem) for w in words) for stem in pattern)
                   for pattern in self.patterns)


def _time(_text, lang, _alt):
    return info.current_time(lang=lang)


def _date(_text, lang, _alt):
    return info.current_date(lang=lang)


def _browser(_text, lang, _alt):
    return web.open_browser(lang=lang)


# Порядок важен: более конкретные намерения выше.
OPEN_RU = ("откр", "запуст", "включ")
CLOSE_RU = ("закр", "заверш", "выйд")
OPEN_EN = ("open", "launch", "start", "run")
CLOSE_EN = ("close", "quit", "exit", "kill")

INTENTS: dict[str, list[Intent]] = {
    "ru": [
        Intent("close_app", [(v,) for v in CLOSE_RU], apps.close_app),
        Intent("open_site", [("сайт",)], web.open_site),
        Intent("open_browser", [(v, "браузер") for v in OPEN_RU] + [("браузер",)], _browser),
        Intent("time", [("котор", "час"), ("сколько", "врем"), ("врем",)], _time),
        Intent("date", [("како", "числ"), ("како", "сегодня", "ден"), ("дат",), ("числ",)], _date),
        Intent("open_app", [(v,) for v in OPEN_RU], apps.open_app),
    ],
    "en": [
        Intent("close_app", [(v,) for v in CLOSE_EN], apps.close_app),
        Intent("open_site", [("site",), ("website",)], web.open_site),
        Intent("open_browser", [(v, "browser") for v in OPEN_EN] + [("browser",)], _browser),
        Intent("time", [("what", "time"), ("time",)], _time),
        Intent("date", [("what", "day"), ("what", "date"), ("date",), ("today",)], _date),
        Intent("open_app", [(v,) for v in OPEN_EN], apps.open_app),
    ],
}


def register(intent: Intent, lang: str = "ru", first: bool = False) -> None:
    """Добавить намерение (для команд из других модулей)."""
    lst = INTENTS[lang]
    lst.insert(0, intent) if first else lst.append(intent)


def detect(text: str, lang: str = "ru") -> tuple[Intent | None, str]:
    clean = normalize(text, lang)
    words = clean.split()
    for intent in INTENTS.get(lang, []):
        if intent.matches(words):
            return intent, clean
    return None, clean


def _run(intent: Intent, text: str, lang: str, alt_text: str | None) -> Reply:
    try:
        return Reply(intent.handler(text, lang, alt_text), lang)
    except Exception as exc:  # команда не должна ронять помощника
        return Reply(say("error", lang, error=str(exc)), lang)


def respond(text: str, alt: dict[str, str] | None = None) -> Reply:
    alt = alt or {}
    en_text = normalize(alt["en"], "en") if alt.get("en") else None

    intent, clean = detect(text, "ru")
    if intent is not None:
        return _run(intent, clean, "ru", en_text)

    if en_text:
        en_intent, _ = detect(en_text, "en")
        if en_intent is not None:
            return _run(en_intent, en_text, "en", None)

    return Reply(say("unknown", "ru"), "ru")


def handle(text: str, alt: dict[str, str] | None = None) -> str:
    """Только текст ответа (язык смотри в respond)."""
    return respond(text, alt).text
