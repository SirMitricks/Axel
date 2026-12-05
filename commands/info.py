"""Информационные команды: время и дата (русский и английский)."""
from __future__ import annotations

import random
from datetime import datetime

from commands import numwords
from commands.phrases import say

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


def time_reply(now: datetime | None = None, lang: str = "ru") -> tuple[str, str]:
    """(текст для экрана с цифрами, текст для речи словами)."""
    now = now or datetime.now()
    h, m = now.hour, now.minute
    if lang == "en":
        prefix = random.choice(TIME_PREFIXES_EN)
        h12 = h % 12 or 12
        text = f"{h12}:{m:02d} {'AM' if h < 12 else 'PM'}"
        return prefix + text, prefix + numwords.en_time(h, m)
    prefix = random.choice(TIME_PREFIXES)
    hours = f"{h} {plural(h, 'час', 'часа', 'часов')}"
    text = f"ровно {hours}" if m == 0 else f"{hours} {m} {plural(m, 'минута', 'минуты', 'минут')}"
    return prefix + text, prefix + numwords.ru_time(h, m)


def date_reply(now: datetime | None = None, lang: str = "ru") -> tuple[str, str]:
    now = now or datetime.now()
    if lang == "en":
        prefix = random.choice(DATE_PREFIXES_EN)
        weekday, month = WEEKDAYS_EN[now.weekday()], MONTHS_EN[now.month - 1]
        text = f"{weekday}, {month} {now.day}, {now.year}"
        speech = f"{weekday}, {month} {numwords.en_ordinal(now.day)}, {numwords.en_year(now.year)}"
        return prefix + text, prefix + speech
    prefix = random.choice(DATE_PREFIXES)
    weekday, month = WEEKDAYS[now.weekday()], MONTHS[now.month - 1]
    text = f"{weekday}, {now.day} {month} {now.year} года"
    speech = f"{weekday}, {numwords.ru_day(now.day)} {month} {numwords.ru_year_genitive(now.year)} года"
    return prefix + text, prefix + speech


def _late(h: int, lang: str) -> str:
    """Комментарий, если на часах глубокая ночь (0–4)."""
    return (". " + say("late_comment", lang)) if 0 <= h <= 4 else ""


def time_reply_live(now: datetime | None = None, lang: str = "ru") -> tuple[str, str]:
    """Время + комментарий ночью («Уже поздно, не забудь поспать»)."""
    now = now or datetime.now()
    text, speech = time_reply(now, lang)
    extra = _late(now.hour, lang)
    return text + extra, speech + extra


def current_time(now: datetime | None = None, lang: str = "ru") -> str:
    return time_reply(now, lang)[0]


def current_date(now: datetime | None = None, lang: str = "ru") -> str:
    return date_reply(now, lang)[0]
