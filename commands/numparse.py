"""Числа из распознанной речи: Vosk пишет их словами («десять», «от одного до ста»)."""
from __future__ import annotations

_RU = {
    "ноль": 0, "нуля": 0,
    "один": 1, "одна": 1, "одну": 1, "одно": 1, "одного": 1, "одной": 1,
    "два": 2, "две": 2, "двух": 2, "три": 3, "трех": 3, "четыре": 4, "четырех": 4,
    "пять": 5, "пяти": 5, "шесть": 6, "шести": 6, "семь": 7, "семи": 7,
    "восемь": 8, "восьми": 8, "девять": 9, "девяти": 9,
    "десять": 10, "десяти": 10, "одиннадцать": 11, "одиннадцати": 11,
    "двенадцать": 12, "двенадцати": 12, "тринадцать": 13, "тринадцати": 13,
    "четырнадцать": 14, "четырнадцати": 14, "пятнадцать": 15, "пятнадцати": 15,
    "шестнадцать": 16, "шестнадцати": 16, "семнадцать": 17, "семнадцати": 17,
    "восемнадцать": 18, "восемнадцати": 18, "девятнадцать": 19, "девятнадцати": 19,
    "двадцать": 20, "двадцати": 20, "тридцать": 30, "тридцати": 30, "сорок": 40, "сорока": 40,
    "пятьдесят": 50, "пятидесяти": 50, "шестьдесят": 60, "шестидесяти": 60,
    "семьдесят": 70, "семидесяти": 70, "восемьдесят": 80, "восьмидесяти": 80,
    "девяносто": 90, "девяноста": 90,
    "сто": 100, "ста": 100, "двести": 200, "двухсот": 200, "триста": 300, "трехсот": 300,
    "четыреста": 400, "четырехсот": 400, "пятьсот": 500, "пятисот": 500,
    "шестьсот": 600, "шестисот": 600, "семьсот": 700, "семисот": 700,
    "восемьсот": 800, "восьмисот": 800, "девятьсот": 900, "девятисот": 900,
}
_RU_THOUSAND = {"тысяча", "тысячи", "тысяч", "тысячу"}
_EN = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
_EN.update({"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
            "eighty": 80, "ninety": 90})


def _value(word: str) -> int | None:
    word = word.replace("ё", "е")
    if word.isdigit():
        return int(word)
    if word in _RU:
        return _RU[word]
    return _EN.get(word)


def numbers(text: str) -> list[tuple[int, int, int]]:
    """Все числа во фразе: [(значение, индекс первого слова, индекс после последнего)].

    «таймер на двадцать пять минут» → [(25, 2, 4)].
    """
    words = text.lower().replace("-", " ").split()
    found, i = [], 0
    while i < len(words):
        if _value(words[i]) is None:
            i += 1
            continue
        start, total, current, last = i, 0, 0, None
        while i < len(words):
            w = words[i]
            v = _value(w)
            if w in _RU_THOUSAND or w == "thousand":
                total += (current or 1) * 1000
                current, last = 0, 1000
            elif w == "hundred" and current:
                current *= 100
                last = 100
            elif v is not None and (last is None or (last >= 100 and v < 100) or
                                    (20 <= last < 100 and last % 10 == 0 and v < 10)):
                current += v
                last = v
            else:
                break
            i += 1
        found.append((total + current, start, i))
    return found
