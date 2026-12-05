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
    ("5 декабря 2026 года", "пять декабря две тысячи двадцать шесть года"),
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


def test_time_and_date_groups(impl):
    assert numbers_to_words("20:13") == "двадцать тринадцать"
    assert numbers_to_words("05.12.2026") == "пять двенадцать две тысячи двадцать шесть"


def test_decimal(impl):
    out = numbers_to_words("3,5 литра")
    assert out.startswith("три") and "пять" in out and out.endswith("литра")


def test_no_digits_left(impl):
    for text in ["mp3", "v2.1.0", "100%", "x 12345678901234567890"]:
        assert not any(c.isdigit() for c in numbers_to_words(text)), text
