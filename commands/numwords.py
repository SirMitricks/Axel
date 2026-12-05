"""Числа словами для синтеза речи (Silero не читает цифры).

Русский: количественные с родом, порядковые для даты («пятое»,
«две тысячи двадцать шестого»). Английский: время и дата.
"""
from __future__ import annotations

_UNITS_M = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
_UNITS_F = ["ноль", "одна", "две"] + _UNITS_M[3:]
_TEENS = ["десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
          "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
         "восемьдесят", "девяносто"]
_HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот",
             "восемьсот", "девятьсот"]


def _plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _below_1000(n: int, feminine: bool) -> list[str]:
    units = _UNITS_F if feminine else _UNITS_M
    words = []
    if n >= 100:
        words.append(_HUNDREDS[n // 100])
        n %= 100
    if 10 <= n <= 19:
        words.append(_TEENS[n - 10])
    else:
        if n >= 20:
            words.append(_TENS[n // 10])
            n %= 10
        if n:
            words.append(units[n])
    return words


def ru_cardinal(n: int, feminine: bool = False) -> str:
    """0..999999 словами. feminine — для «одна минута», «две минуты»."""
    if n == 0:
        return "ноль"
    words = []
    thousands, rest = divmod(n, 1000)
    if thousands:
        words += _below_1000(thousands, feminine=True)
        words.append(_plural(thousands, "тысяча", "тысячи", "тысяч"))
    words += _below_1000(rest, feminine)
    return " ".join(words)


# Порядковые: основа + окончание. Для «-ое» (ср. род, им. п.) и «-ого» (род. п.).
_ORD_UNITS = ["", "перв", "втор", "трет", "четвёрт", "пят", "шест", "седьм", "восьм", "девят"]
_ORD_TEENS = ["десят", "одиннадцат", "двенадцат", "тринадцат", "четырнадцат", "пятнадцат",
              "шестнадцат", "семнадцат", "восемнадцат", "девятнадцат"]
_ORD_TENS = ["", "", "двадцат", "тридцат", "сороков", "пятидесят", "шестидесят", "семидесят",
             "восьмидесят", "девяност"]


def _ord_ending(stem: str, case: str) -> str:
    if stem == "трет":  # третье / третьего
        return stem + ("ье" if case == "nom_n" else "ьего")
    return stem + ("ое" if case == "nom_n" else "ого")


def _ru_ordinal_below_100(n: int, case: str) -> str:
    if 10 <= n <= 19:
        return _ord_ending(_ORD_TEENS[n - 10], case)
    tens, units = divmod(n, 10)
    if units == 0:
        return _ord_ending(_ORD_TENS[tens], case)
    prefix = (_TENS[tens] + " ") if tens else ""
    return prefix + _ord_ending(_ORD_UNITS[units], case)


def ru_day(day: int) -> str:
    """5 -> «пятое» (как в «пятое декабря»)."""
    return _ru_ordinal_below_100(day, "nom_n")


def ru_year_genitive(year: int) -> str:
    """2026 -> «две тысячи двадцать шестого» (как в «... года»)."""
    thousands, rest = divmod(year, 1000)
    hundreds, last = divmod(rest, 100)
    if rest == 0:
        stem = {1: "тысячн", 2: "двухтысячн", 3: "трёхтысячн"}.get(thousands)
        if stem:
            return stem + "ого"
    words = []
    if thousands == 1:
        words.append("тысяча")  # «тысяча девятьсот», без «одна»
    elif thousands:
        words += _below_1000(thousands, feminine=True)
        words.append(_plural(thousands, "тысяча", "тысячи", "тысяч"))
    if last == 0:
        hundred_stems = ["", "сот", "двухсот", "трёхсот", "четырёхсот", "пятисот", "шестисот",
                         "семисот", "восьмисот", "девятисот"]
        words.append(hundred_stems[hundreds] + "ого")
    else:
        if hundreds:
            words.append(_HUNDREDS[hundreds])
        words.append(_ru_ordinal_below_100(last, "gen"))
    return " ".join(words)


def ru_time(hour: int, minute: int) -> str:
    """20:13 -> «двадцать часов тринадцать минут»; 3:00 -> «ровно три часа»."""
    hours = f"{ru_cardinal(hour)} {_plural(hour, 'час', 'часа', 'часов')}"
    if minute == 0:
        return f"ровно {hours}"
    minutes = f"{ru_cardinal(minute, feminine=True)} {_plural(minute, 'минута', 'минуты', 'минут')}"
    return f"{hours} {minutes}"


# --- English ---------------------------------------------------------------
_EN_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
             "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
             "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_EN_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
           "nine": "ninth", "twelve": "twelfth"}


def en_cardinal(n: int) -> str:
    """0..9999."""
    if n < 20:
        return _EN_UNITS[n]
    if n < 100:
        tens, units = divmod(n, 10)
        return _EN_TENS[tens] + (f"-{_EN_UNITS[units]}" if units else "")
    if n < 1000:
        h, rest = divmod(n, 100)
        return f"{_EN_UNITS[h]} hundred" + (f" {en_cardinal(rest)}" if rest else "")
    th, rest = divmod(n, 1000)
    return f"{_EN_UNITS[th]} thousand" + (f" {en_cardinal(rest)}" if rest else "")


def en_ordinal(n: int) -> str:
    words = en_cardinal(n)
    head, sep, last = words.rpartition("-")
    if last in _EN_ORD:
        last = _EN_ORD[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return head + sep + last


def en_year(year: int) -> str:
    """2026 -> «twenty twenty-six», 2005 -> «two thousand five»."""
    hi, lo = divmod(year, 100)
    if 2000 <= year <= 2009 or year % 1000 == 0:
        return en_cardinal(year)
    if lo == 0:
        return f"{en_cardinal(hi)} hundred"
    if lo < 10:
        return f"{en_cardinal(hi)} oh {en_cardinal(lo)}"
    return f"{en_cardinal(hi)} {en_cardinal(lo)}"


def en_time(hour: int, minute: int) -> str:
    """20:13 -> «eight thirteen p.m.», 9:05 -> «nine oh five a.m.»."""
    h12 = hour % 12 or 12
    suffix = "a.m." if hour < 12 else "p.m."
    if minute == 0:
        return f"{en_cardinal(h12)} o'clock {suffix}"
    mins = f"oh {en_cardinal(minute)}" if minute < 10 else en_cardinal(minute)
    return f"{en_cardinal(h12)} {mins} {suffix}"
