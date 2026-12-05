"""Мелкие команды: таймер, «что ты умеешь», монетка, кубик, случайное число."""
from __future__ import annotations

import random
import threading
import time
from typing import Callable

from commands import numwords
from commands.numparse import numbers
from commands.phrases import say

# Куда сообщить, когда таймер сработал. main.py ставит сюда функцию,
# которая озвучит фразу: dispatcher.set_notifier(...).
_notify: Callable[..., None] = lambda text, lang, speech=None: print(text)
_timers: list[tuple[threading.Timer, float]] = []

_UNITS = {  # основа слова → секунд
    "секунд": 1, "сек": 1, "second": 1,
    "минут": 60, "мин": 60, "minute": 60,
    "час": 3600, "hour": 3600,
}


def set_notify(fn: Callable[..., None]) -> None:
    global _notify
    _notify = fn


def parse_duration(text: str) -> int | None:
    """«на пять минут тридцать секунд» → 330; «на минуту» → 60; «на полчаса» → 1800."""
    words = text.split()
    if any(w.startswith("полчас") for w in words) or "half an hour" in text:
        return 1800
    if any(w.startswith("полминут") for w in words):
        return 30
    nums = {start: (value, end) for value, start, end in numbers(text)}
    total, i, found = 0, 0, False
    while i < len(words):
        if i in nums:
            value, end = nums[i]
            unit = next((sec for stem, sec in _UNITS.items()
                         if end < len(words) and words[end].startswith(stem)), None)
            if unit:
                total += value * unit
                found = True
                i = end + 1
                continue
        unit = next((sec for stem, sec in _UNITS.items() if words[i].startswith(stem)), None)
        if unit and (i == 0 or words[i - 1] in ("на", "через", "for", "a", "an", "одну")):
            total += unit
            found = True
        i += 1
    return total if found and total > 0 else None


def _human(seconds: int, lang: str, accusative: bool = False) -> tuple[str, str]:
    """(текст, речь): 330 → «5 минут 30 секунд», «пять минут тридцать секунд».

    accusative=True — для «на одну минуту», «на двадцать одну секунду»."""
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    parts_text, parts_speech = [], []
    if lang == "en":
        for value, unit in ((h, "hour"), (m, "minute"), (s, "second")):
            if value:
                word = unit + ("s" if value != 1 else "")
                parts_text.append(f"{value} {word}")
                parts_speech.append(f"{numwords.en_cardinal(value)} {word}")
    else:
        forms = ((h, ("час", "часа", "часов"), False), (m, ("минута", "минуты", "минут"), True),
                 (s, ("секунда", "секунды", "секунд"), True))
        for value, (one, few, many), fem in forms:
            if value:
                noun = numwords._plural(value, one, few, many)
                spoken = numwords.ru_cardinal(value, feminine=fem)
                if accusative and fem and noun == one:  # минута → минуту, одна → одну
                    noun = noun[:-1] + "у"
                    spoken = spoken[: -len("одна")] + "одну" if spoken.endswith("одна") else spoken
                parts_text.append(f"{value} {noun}")
                parts_speech.append(f"{spoken} {noun}")
    return " ".join(parts_text), " ".join(parts_speech)


def set_timer(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    seconds = parse_duration(text)
    if seconds is None:
        return say("timer_what", lang)
    shown, spoken = _human(seconds, lang, accusative=True)

    def ring() -> None:
        _timers[:] = [(t, end) for t, end in _timers if t is not timer]
        template = say("timer_done", lang, duration="{d}")
        # речь словами: Silero не читает цифры
        _notify(template.replace("{d}", shown), lang, template.replace("{d}", spoken))

    timer = threading.Timer(seconds, ring)
    timer.daemon = True
    timer.start()
    _timers.append((timer, time.monotonic() + seconds))
    template = say("timer_set", lang, duration="{d}")
    return template.replace("{d}", shown), template.replace("{d}", spoken)


def cancel_timer(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    if not _timers:
        return say("timer_none", lang)
    for t, _ in _timers:
        t.cancel()
    _timers.clear()
    return say("timer_cancelled", lang)


def timer_left(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    if not _timers:
        return say("timer_none", lang)
    left = max(1, int(min(end for _, end in _timers) - time.monotonic()))
    shown, spoken = _human(left, lang)
    template = say("timer_left", lang, duration="{d}")
    return template.replace("{d}", shown), template.replace("{d}", spoken)


def coin(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    side = random.choice(["heads", "tails"])
    return say("coin_" + side, lang)


def dice(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    n = random.randint(1, 6)
    word = numwords.en_cardinal(n) if lang == "en" else numwords.ru_cardinal(n)
    template = say("dice", lang, n="{n}")
    return template.replace("{n}", str(n)), template.replace("{n}", word)


def random_number(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    found = [v for v, _, _ in numbers(text)]
    low, high = (found[0], found[1]) if len(found) >= 2 else (1, found[0]) if found else (1, 100)
    if low > high:
        low, high = high, low
    n = random.randint(low, high)
    word = numwords.en_cardinal(n) if lang == "en" and n < 10000 else (
        numwords.ru_cardinal(n) if n < 1_000_000 else str(n))
    template = say("random_number", lang, n="{n}")
    return template.replace("{n}", str(n)), template.replace("{n}", word)


def abilities(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    return say("abilities", lang)
