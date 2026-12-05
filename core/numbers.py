"""Числа → слова для синтеза речи.

Silero не читает цифры («20 часов» превращается в «часов»), поэтому перед
синтезом цифры заменяются словами: «20 часов» → «двадцать часов».
Падежи и порядковые числительные («пятого декабря») здесь не угадываются:
фразы с ними лучше сразу писать словами, а этот модуль — запасной вариант
для всех остальных цифр.

Основной способ — пакет num2words. Если его нет, работает встроенный
перевод целых чисел (русский и английский, до триллионов).
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger(__name__)

# 1234, 3.5, 3,5, -7; не трогаем цифры внутри слов вроде «mp3»
_NUMBER = re.compile(r"(?<![\w.,:/-])(-?)(\d+)(?:[.,](\d+))?(?![\w.,:/]\d)(?!\w)")
# время, даты, версии: 20:13, 05.12.2026, 1/2 — каждое число отдельно
_GROUP = re.compile(r"(?<!\w)\d+(?:[:/]\d+)+(?!\w)|(?<!\w)\d+(?:\.\d+){2,}(?!\w)")
_DIGITS = re.compile(r"\d+")

try:
    from num2words import num2words as _num2words
except ImportError:  # pragma: no cover - зависит от окружения
    _num2words = None


# --------------------------------------------------------------------------
# Встроенный запасной перевод целых чисел
# --------------------------------------------------------------------------

_RU_UNITS = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
_RU_UNITS_F = ["ноль", "одна", "две"] + _RU_UNITS[3:]
_RU_TEENS = ["десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
             "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_RU_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
            "восемьдесят", "девяносто"]
_RU_HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот",
                "восемьсот", "девятьсот"]
# (одна, две-четыре, пять+), женский род?
_RU_SCALES = [
    (("", "", ""), False),
    (("тысяча", "тысячи", "тысяч"), True),
    (("миллион", "миллиона", "миллионов"), False),
    (("миллиард", "миллиарда", "миллиардов"), False),
    (("триллион", "триллиона", "триллионов"), False),
]


def _ru_plural(n: int, forms: tuple[str, str, str]) -> str:
    if 11 <= n % 100 <= 14:
        return forms[2]
    if n % 10 == 1:
        return forms[0]
    if 2 <= n % 10 <= 4:
        return forms[1]
    return forms[2]


def _ru_triple(n: int, feminine: bool) -> list[str]:
    words = []
    if n >= 100:
        words.append(_RU_HUNDREDS[n // 100])
    rest = n % 100
    if 10 <= rest <= 19:
        words.append(_RU_TEENS[rest - 10])
    else:
        if rest >= 20:
            words.append(_RU_TENS[rest // 10])
        if rest % 10:
            words.append((_RU_UNITS_F if feminine else _RU_UNITS)[rest % 10])
    return words


def _ru_int(n: int) -> str:
    if n == 0:
        return "ноль"
    words: list[str] = []
    for i in range(len(_RU_SCALES) - 1, -1, -1):
        triple = (n // 1000 ** i) % 1000
        if not triple:
            continue
        forms, feminine = _RU_SCALES[i]
        words += _ru_triple(triple, feminine)
        if i:
            words.append(_ru_plural(triple, forms))
    return " ".join(words)


_EN_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
             "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
             "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_EN_SCALES = ["", "thousand", "million", "billion", "trillion"]


def _en_triple(n: int) -> list[str]:
    words = []
    if n >= 100:
        words += [_EN_UNITS[n // 100], "hundred"]
    rest = n % 100
    if rest:
        if rest < 20:
            words.append(_EN_UNITS[rest])
        else:
            words.append(_EN_TENS[rest // 10] + (f"-{_EN_UNITS[rest % 10]}" if rest % 10 else ""))
    return words


def _en_int(n: int) -> str:
    if n == 0:
        return "zero"
    words: list[str] = []
    for i in range(len(_EN_SCALES) - 1, -1, -1):
        triple = (n // 1000 ** i) % 1000
        if triple:
            words += _en_triple(triple)
            if i:
                words.append(_EN_SCALES[i])
    return " ".join(words)


def _builtin(sign: str, whole: str, frac: str | None, lang: str) -> str:
    to_words = _en_int if lang == "en" else _ru_int
    n = int(whole)
    if n >= 1000 ** len(_RU_SCALES):
        return " ".join(to_words(int(d)) for d in whole)  # слишком длинное — по цифрам
    text = to_words(n)
    if frac:
        sep = "point" if lang == "en" else "запятая"
        text += f" {sep} " + " ".join(to_words(int(d)) for d in frac)
    if sign:
        text = ("minus " if lang == "en" else "минус ") + text
    return text


# --------------------------------------------------------------------------
# Публичное
# --------------------------------------------------------------------------

def number_to_words(sign: str, whole: str, frac: str | None, lang: str = "ru") -> str:
    if _num2words is not None:
        try:
            value = float(f"{sign}{whole}.{frac}") if frac else int(f"{sign}{whole}")
            return _num2words(value, lang="en" if lang == "en" else "ru")
        except Exception as e:  # num2words не справился — встроенный вариант
            log.debug("num2words: %s", e)
    return _builtin(sign, whole, frac, lang)


def numbers_to_words(text: str, lang: str = "ru") -> str:
    """Заменить все числа в тексте словами (количественные числительные)."""
    text = _GROUP.sub(
        lambda m: " ".join(number_to_words("", d, None, lang) for d in _DIGITS.findall(m.group(0))),
        text)
    text = _NUMBER.sub(lambda m: number_to_words(m.group(1), m.group(2), m.group(3), lang), text)
    # всё, что осталось (например, «mp3»), — по одному числу
    return _DIGITS.sub(lambda m: number_to_words("", m.group(0), None, lang), text)
