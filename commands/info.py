"""Информационные команды: время и дата (русский и английский)."""
from __future__ import annotations

import random
from datetime import datetime

MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
          "августа", "сентября", "октября", "ноября", "декабря")
WEEKDAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")

# Свои списки, а не strftime: на русской Windows %A/%B могут дать русские слова.
MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December")
WEEKDAYS_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

TIME_PREFIXES = ("Сейчас ", "На часах ", "Время: ")
DATE_PREFIXES = ("Сегодня ", "Сегодняшняя дата: ", "Сейчас у нас ")
TIME_PREFIXES_EN = ("It's ", "The time is ", "Right now it's ")
DATE_PREFIXES_EN = ("Today is ", "It's ", "The date is ")


def plural(n: int, one: str, few: str, many: str) -> str:
    """plural(1,'час','часа','часов') -> 'час'."""
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def current_time(now: datetime | None = None, lang: str = "ru") -> str:
    now = now or datetime.now()
    h, m = now.hour, now.minute
    if lang == "en":
        h12 = h % 12 or 12
        value = f"{h12}:{m:02d} {'AM' if h < 12 else 'PM'}"
        return random.choice(TIME_PREFIXES_EN) + value
    hours = f"{h} {plural(h, 'час', 'часа', 'часов')}"
    value = f"ровно {hours}" if m == 0 else f"{hours} {m} {plural(m, 'минута', 'минуты', 'минут')}"
    return random.choice(TIME_PREFIXES) + value


def current_date(now: datetime | None = None, lang: str = "ru") -> str:
    now = now or datetime.now()
    if lang == "en":
        value = f"{WEEKDAYS_EN[now.weekday()]}, {MONTHS_EN[now.month - 1]} {now.day}, {now.year}"
        return random.choice(DATE_PREFIXES_EN) + value
    weekday = WEEKDAYS[now.weekday()]
    value = f"{weekday}, {now.day} {MONTHS[now.month - 1]} {now.year} года"
    return random.choice(DATE_PREFIXES) + value
