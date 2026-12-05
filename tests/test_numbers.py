import pytest

from core import numbers
from core.numbers import numbers_to_words


@pytest.fixture(params=["num2words", "builtin"])
def impl(request, monkeypatch):
    if request.param == "builtin":
        monkeypatch.setattr(numbers, "_num2words", None)
    elif numbers._num2words is None:
        pytest.skip("num2words не установлен")
    return request.param


@pytest.mark.parametrize("text, expected", [
    ("Сейчас 20 часов 13 минут", "Сейчас двадцать часов тринадцать минут"),
    ("21 градус", "двадцать один градус"),
    ("минус -7", "минус минус семь"),
    ("1000000", "один миллион"),
    ("без цифр", "без цифр"),
])
def test_ru(impl, text, expected):
    assert numbers_to_words(text) == expected


def test_ru_thousands_feminine(impl):
    assert numbers_to_words("2002") == "две тысячи два"
    assert numbers_to_words("1001") in ("одна тысяча один", "тысяча один")


def test_en(impl):
    assert numbers_to_words("It is 20 past 3", "en") == "It is twenty past three"
    assert numbers_to_words("21", "en") == "twenty-one"


def test_time(impl):
    assert numbers_to_words("Сейчас 20:13") == "Сейчас двадцать часов тринадцать минут"
    assert numbers_to_words("21:01") == "двадцать один час одна минута"
    assert numbers_to_words("8:00") == "восемь часов ровно"
    assert numbers_to_words("It is 8:05", "en") == "It is eight oh five"
    assert numbers_to_words("9:00", "en") == "nine o'clock"


def test_date_groups_read_by_parts(impl):
    assert numbers_to_words("05.12.2026") == "пять двенадцать две тысячи двадцать шесть"


def test_feminine_nouns(impl):
    assert numbers_to_words("1 минута и 22 секунды") == "одна минута и двадцать две секунды"


@pytest.mark.parametrize("text, expected", [
    ("Сегодня 5 декабря 2026 года", "Сегодня пятое декабря две тысячи двадцать шестого года"),
    ("до 5 декабря", "до пятого декабря"),
    ("к 31 декабря", "к тридцать первому декабря"),
    ("в 2026 году", "в две тысячи двадцать шестом году"),
    ("2026 год", "две тысячи двадцать шестой год"),
])
def test_ru_dates_ordinal(text, expected):
    if numbers._num2words is None:
        pytest.skip("порядковые числительные только с num2words")
    assert numbers_to_words(text) == expected


def test_en_date():
    if numbers._num2words is None:
        pytest.skip("нужен num2words")
    assert numbers_to_words("December 5, 2026", "en") == "December fifth, twenty twenty-six"


def test_dates_without_num2words_still_no_digits(monkeypatch):
    monkeypatch.setattr(numbers, "_num2words", None)
    out = numbers_to_words("Сегодня 5 декабря 2026 года")
    assert not any(c.isdigit() for c in out) and "декабря" in out


def test_decimal(impl):
    out = numbers_to_words("3,5 литра")
    assert out.startswith("три") and "пять" in out and out.endswith("литра")


def test_no_digits_left(impl):
    for text in ["mp3", "v2.1.0", "100%", "x 12345678901234567890"]:
        assert not any(c.isdigit() for c in numbers_to_words(text)), text
