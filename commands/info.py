"""Информационные команды: время и дата."""
from __future__ import annotations

import random
from datetime import datetime

MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря")
WEEKDAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")

TIME_PREFIXES = ("Сейчас ", "На часах ", "Время: ")
DATE_PREFIXES = ("Сегодня ", "Сегодняшняя дата: ", "Сейчас у нас ")


def plural(n: int, one: str, few: str, many: str) -> str:
    """plural(1,'час','часа','часов') -> 'час'."""
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def current_time(now: datetime | None = None) -> str:
    now = now or datetime.now()
    h, m = now.hour, now.minute
    hours = f"{h} {plural(h, 'час', 'часа', 'часов')}"
    value = f"ровно {hours}" if m == 0 else f"{hours} {m} {plural(m, 'минута', 'минуты', 'минут')}"
    return random.choice(TIME_PREFIXES) + value


def current_date(now: datetime | None = None) -> str:
    now = now or datetime.now()
    weekday = WEEKDAYS[now.weekday()]
    value = f"{weekday}, {now.day} {MONTHS[now.month - 1]} {now.year} года"
    return random.choice(DATE_PREFIXES) + value
