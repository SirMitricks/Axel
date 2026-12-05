import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands.info import DATE_PREFIXES, TIME_PREFIXES, current_date, current_time, plural  # noqa: E402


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
