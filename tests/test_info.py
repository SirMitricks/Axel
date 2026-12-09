import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands.info import (  # noqa: E402
    DATE_PREFIXES, DATE_PREFIXES_EN, TIME_PREFIXES, TIME_PREFIXES_EN,
    current_date, current_time, date_reply, plural, time_reply,
)


def test_plural():
    assert [plural(n, "час", "часа", "часов") for n in (0, 1, 2, 5, 11, 12, 21, 22)] == \
        ["часов", "час", "часа", "часов", "часов", "часов", "час", "часа"]


def strip(text, prefixes):
    for p in prefixes:
        if text.startswith(p):
            return text[len(p):]
    raise AssertionError(text)


def test_time():
    assert strip(current_time(datetime(2026, 12, 5, 16, 53)), TIME_PREFIXES) == "16 часов 53 минуты"
    assert strip(current_time(datetime(2026, 12, 5, 21, 1)), TIME_PREFIXES) == "21 час 1 минута"
    assert strip(current_time(datetime(2026, 12, 5, 3, 0)), TIME_PREFIXES) == "ровно 3 часа"


def test_date():
    assert strip(current_date(datetime(2026, 12, 5)), DATE_PREFIXES) == "суббота, 5 декабря 2026 года"


def test_time_en():
    t = current_time(datetime(2026, 12, 5, 16, 53), lang="en")
    assert t.endswith("4:53 PM")
    assert current_time(datetime(2026, 12, 5, 0, 5), lang="en").endswith("12:05 AM")


def test_date_en():
    assert current_date(datetime(2026, 12, 5), lang="en").endswith("Saturday, December 5, 2026")


def test_speech_has_words_not_digits():
    text, speech = time_reply(datetime(2026, 12, 5, 20, 13))
    assert strip(text, TIME_PREFIXES) == "20 часов 13 минут"
    assert strip(speech, TIME_PREFIXES) == "двадцать часов тринадцать минут"
    text, speech = date_reply(datetime(2026, 12, 5))
    assert strip(speech, DATE_PREFIXES) == "суббота, пятое декабря две тысячи двадцать шестого года"
    _, speech = time_reply(datetime(2026, 12, 5, 20, 13), "en")
    assert strip(speech, TIME_PREFIXES_EN) == "eight thirteen p.m."
    _, speech = date_reply(datetime(2026, 12, 5), "en")
    assert strip(speech, DATE_PREFIXES_EN) == "Saturday, December fifth, twenty twenty-six"
    assert not any(ch.isdigit() for ch in speech)
