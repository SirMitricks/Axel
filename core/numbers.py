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

def number_to_words(sign: str, whole: str, frac: str | None, lang: str = "ru",
                    gender: str = "m") -> str:
    """Количественное числительное. gender: "m", "f" или "n" (только ru)."""
    if _num2words is not None:
        try:
            value = float(f"{sign}{whole}.{frac}") if frac else int(f"{sign}{whole}")
            if lang == "en":
                return _num2words(value, lang="en")
            return _num2words(value, lang="ru", gender=gender)
        except Exception as e:  # num2words не справился — встроенный вариант
            log.debug("num2words: %s", e)
    text = _builtin(sign, whole, frac, lang)
    if lang != "en" and gender == "f" and not frac:
        # встроенный вариант: «один/два» в конце → «одна/две»
        text = re.sub(r"\bодин$", "одна", re.sub(r"\bдва$", "две", text))
    return text


def ordinal(n: int, lang: str = "ru", case: str = "nominative", gender: str = "m") -> str:
    """Порядковое числительное: ordinal(5, case="genitive") → «пятого».
    Без num2words возвращает количественное."""
    if _num2words is not None:
        try:
            if lang == "en":
                return _num2words(n, lang="en", to="ordinal")
            return _num2words(n, lang="ru", to="ordinal", case=case, gender=gender)
        except Exception as e:
            log.debug("num2words ordinal: %s", e)
    return _builtin("", str(n), None, lang)


def _year_en(n: int) -> str:
    if _num2words is not None:
        try:
            return _num2words(n, lang="en", to="year")
        except Exception as e:
            log.debug("num2words year: %s", e)
    return _en_int(n)


def plural_ru(n: int, one: str, few: str, many: str) -> str:
    return _ru_plural(abs(n), (one, few, many))


RU_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
             "августа", "сентября", "октября", "ноября", "декабря")
EN_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December")

# после этих предлогов дата в родительном падеже: «до пятого декабря»
_RU_GENITIVE_PREPS = {"до", "с", "со", "от", "после", "около", "для", "из", "без", "у"}
_RU_DATIVE_PREPS = {"к", "ко"}

_RU_DATE = re.compile(
    r"(?:(?P<prep>\b\w+)\s+)?(?<!\w)(?P<day>\d{1,2})\s+(?P<month>" + "|".join(RU_MONTHS) + r")\b"
    r"(?:\s+(?P<year>\d{3,4})(?:\s*(?:года|г\.)))?",
    re.IGNORECASE)
_RU_YEAR = re.compile(r"(?<!\w)(?P<year>\d{3,4})\s+(?P<word>год|года|году|годом)\b", re.IGNORECASE)
_TIME = re.compile(r"(?<![\w:])(?P<h>\d{1,2}):(?P<m>\d{2})(?![\w:])")
# числа перед словами женского рода: «1 минута», «2 секунды»
_RU_FEMININE = re.compile(
    r"(?<![\w.,])(\d+)(?=\s+(?:минут|секунд|недел|тысяч|вкладк|песн|папк|программ|строк)\w*)",
    re.IGNORECASE)
_EN_DATE = re.compile(
    r"\b(?P<month>" + "|".join(EN_MONTHS) + r")\s+(?P<day>\d{1,2})\b(?:,?\s+(?P<year>\d{4})\b)?")

_YEAR_CASE = {"год": "nominative", "года": "genitive", "году": "prepositional", "годом": "instrumental"}


def _ru_date(m: re.Match) -> str:
    prep = m.group("prep")
    p = (prep or "").lower()
    case = "genitive" if p in _RU_GENITIVE_PREPS else "dative" if p in _RU_DATIVE_PREPS else "nominative"
    out = f"{ordinal(int(m.group('day')), 'ru', case, 'n')} {m.group('month')}"
    if m.group("year"):
        out += f" {ordinal(int(m.group('year')), 'ru', 'genitive')} года"
    return f"{prep} {out}" if prep else out


def _ru_year(m: re.Match) -> str:
    word = m.group("word")
    return f"{ordinal(int(m.group('year')), 'ru', _YEAR_CASE[word.lower()])} {word}"


def _time(m: re.Match, lang: str) -> str:
    h, mm = int(m.group("h")), int(m.group("m"))
    if h > 23 or mm > 59:
        return m.group(0)
    if lang == "en":
        hours = number_to_words("", str(h), None, "en")
        if mm == 0:
            return f"{hours} o'clock"
        minutes = number_to_words("", str(mm), None, "en")
        return f"{hours} {'oh ' if mm < 10 else ''}{minutes}"
    out = f"{number_to_words('', str(h), None)} {plural_ru(h, 'час', 'часа', 'часов')}"
    if mm == 0:
        return out + " ровно"
    return out + f" {number_to_words('', str(mm), None, gender='f')} {plural_ru(mm, 'минута', 'минуты', 'минут')}"


def _en_date(m: re.Match) -> str:
    out = f"{m.group('month')} {ordinal(int(m.group('day')), 'en')}"
    if m.group("year"):
        out += f", {_year_en(int(m.group('year')))}"
    return out


def numbers_to_words(text: str, lang: str = "ru") -> str:
    """Заменить все числа в тексте словами.

    Сначала распознаются шаблоны с правильной формой: время «20:13»,
    даты «5 декабря 2026 года» / «December 5, 2026», годы «в 2026 году»,
    числа перед словами женского рода («1 минута»). Остальные числа
    становятся количественными числительными.
    """
    text = _TIME.sub(lambda m: _time(m, lang), text)
    if lang == "en":
        text = _EN_DATE.sub(_en_date, text)
    else:
        text = _RU_DATE.sub(_ru_date, text)
        text = _RU_YEAR.sub(_ru_year, text)
        text = _RU_FEMININE.sub(lambda m: number_to_words("", m.group(1), None, gender="f"), text)
    text = _GROUP.sub(
        lambda m: " ".join(number_to_words("", d, None, lang) for d in _DIGITS.findall(m.group(0))),
        text)
    text = _NUMBER.sub(lambda m: number_to_words(m.group(1), m.group(2), m.group(3), lang), text)
    # всё, что осталось (например, «mp3»), — по одному числу
    return _DIGITS.sub(lambda m: number_to_words("", m.group(0), None, lang), text)
