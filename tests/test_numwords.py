import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import numwords as nw  # noqa: E402


@pytest.mark.parametrize("h,m,expected", [
    (20, 13, "двадцать часов тринадцать минут"),
    (21, 1, "двадцать один час одна минута"),
    (22, 2, "двадцать два часа две минуты"),
    (14, 11, "четырнадцать часов одиннадцать минут"),
    (3, 0, "ровно три часа"),
    (1, 45, "один час сорок пять минут"),
])
def test_ru_time(h, m, expected):
    assert nw.ru_time(h, m) == expected


@pytest.mark.parametrize("day,expected", [
    (1, "первое"), (3, "третье"), (5, "пятое"), (11, "одиннадцатое"),
    (20, "двадцатое"), (23, "двадцать третье"), (31, "тридцать первое"),
])
def test_ru_day(day, expected):
    assert nw.ru_day(day) == expected


@pytest.mark.parametrize("year,expected", [
    (2026, "две тысячи двадцать шестого"),
    (2000, "двухтысячного"),
    (2010, "две тысячи десятого"),
    (2033, "две тысячи тридцать третьего"),
    (1999, "тысяча девятьсот девяносто девятого"),
])
def test_ru_year(year, expected):
    assert nw.ru_year_genitive(year) == expected


def test_en():
    assert nw.en_time(20, 13) == "eight thirteen p.m."
    assert nw.en_time(9, 5) == "nine oh five a.m."
    assert nw.en_time(12, 0) == "twelve o'clock p.m."
    assert nw.en_ordinal(5) == "fifth" and nw.en_ordinal(22) == "twenty-second"
    assert nw.en_ordinal(20) == "twentieth" and nw.en_ordinal(31) == "thirty-first"
    assert nw.en_year(2026) == "twenty twenty-six" and nw.en_year(2005) == "two thousand five"


HOUR_WORDS = {1: "час", 2: "часа", 3: "часа", 4: "часа", 21: "час", 22: "часа", 23: "часа"}
FEM = {1: "одна", 2: "две"}


@pytest.mark.parametrize("h", range(24))
def test_every_hour_form(h):
    words = nw.ru_time(h, 30).split()
    noun = HOUR_WORDS.get(h, "часов")
    assert words[words.index("тридцать") - 1] == noun
    if h % 10 in (1, 2) and h != 11 and h != 12:
        assert "один" in words or "два" in words  # мужской род у часов


@pytest.mark.parametrize("m", range(1, 60))
def test_every_minute_form(m):
    words = nw.ru_time(10, m).split()[2:]  # после «десять часов»
    last = m % 10
    if last == 1 and m != 11:
        assert words[-2:] == ["одна", "минута"]
    elif last == 2 and m != 12:
        assert words[-2:] == ["две", "минуты"]
    elif last in (3, 4) and m not in (13, 14):
        assert words[-1] == "минуты"
    else:
        assert words[-1] == "минут"
    assert "один" not in words and "два" not in words


def test_specific_reported_case():
    assert nw.ru_time(20, 21) == "двадцать часов двадцать одна минута"
    assert nw.ru_time(21, 22) == "двадцать один час двадцать две минуты"


@pytest.mark.parametrize("d", range(1, 32))
def test_every_day_is_ordinal(d):
    word = nw.ru_day(d).split()[-1]
    assert word.endswith(("ое", "ье"))
