"""Калькулятор голосом: «сколько будет двадцать пять умножить на четыре»,
«посчитай 15 процентов от 2000», «корень из 144», «семь в квадрате».

Фраза переводится в выражение из чисел и знаков, которое считается без eval
(свой маленький разборщик), поэтому выполнить чужой код через голос нельзя.
"""
from __future__ import annotations

import math
import re

from commands import numwords
from commands.info import plural
from commands.numparse import numbers
from commands.phrases import say

# слово → знак; «на» после умножить/разделить пропускаем
_OPS = [
    (("плюс", "прибавить", "добавить", "сложить", "plus", "add"), "+"),
    (("минус", "отнять", "вычесть", "minus", "subtract"), "-"),
    (("умножить", "умножь", "умноженное", "помножить", "times", "multiplied", "x", "х", "*"), "*"),
    (("разделить", "раздели", "делить", "поделить", "подели", "деленное", "divided", "/"), "/"),
]
_SKIP = {"на", "by", "сколько", "будет", "посчитай", "подсчитай", "вычисли", "посчитать", "реши",
         "равно", "is", "what", "how", "much", "calculate", "equals", "а", "and", "мне", "ну"}


class CalcError(ValueError):
    pass


def to_expression(text: str) -> str | None:
    """«двадцать пять умножить на четыре» → «25*4». None — не похоже на пример."""
    text = text.replace(",", ".")
    words = text.split()
    spans = {s: (v, e) for v, s, e in numbers(" ".join(words))}
    out: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        if i in spans:
            value, end = spans[i]
            out.append(str(value))
            i = end
            continue
        if re.fullmatch(r"\d+(\.\d+)?", w):
            out.append(w)
        elif w in ("корень", "корня", "sqrt", "root"):
            out.append("sqrt")
        elif w in ("квадрате", "squared"):
            out.append("**2")
        elif w in ("кубе", "cubed"):
            out.append("**3")
        elif w in ("степени", "power"):
            out.append("**")
        elif w.startswith(("процент", "percent")):
            out.append("%")
        else:
            op = next((sign for names, sign in _OPS if w in names), None)
            if op:
                out.append(op)
        i += 1
    expr = " ".join(out)
    if not re.search(r"\d", expr) or not (re.search(r"[-+*/%]|sqrt", expr)):
        return None
    return expr


def evaluate(expr: str) -> float:
    """Разбор с приоритетами: + −, × ÷, степень, «X % от Y», корень."""
    tokens = expr.split()
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def take():
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def atom() -> float:
        t = peek()
        if t is None:
            raise CalcError("нет числа")
        if t == "sqrt":
            take()
            v = power()
            if v < 0:
                raise CalcError("корень из отрицательного")
            return math.sqrt(v)
        if t == "-":
            take()
            return -atom()
        take()
        try:
            v = float(t)
        except ValueError:
            raise CalcError(t) from None
        if peek() == "%":  # «15 процентов от 2000» → 0.15 * 2000 (дальше «*» не нужен)
            take()
            nxt = peek()
            if nxt is not None and nxt not in "+-*/" and nxt != "**":
                return v / 100 * power()
            return v / 100
        return v

    def power() -> float:
        v = atom()
        while peek() and peek().startswith("**"):
            t = take()
            exp = float(t[2:]) if len(t) > 2 else atom()
            if abs(exp) > 100:
                raise CalcError("слишком большая степень")
            v = v ** exp
        return v

    def term() -> float:
        v = power()
        while peek() in ("*", "/"):
            op = take()
            rhs = power()
            if op == "*":
                v *= rhs
            else:
                if rhs == 0:
                    raise ZeroDivisionError
                v /= rhs
        return v

    def expr_() -> float:
        v = term()
        while peek() in ("+", "-"):
            op = take()
            rhs = term()
            v = v + rhs if op == "+" else v - rhs
        return v

    result = expr_()
    if pos != len(tokens):
        raise CalcError("лишнее: " + " ".join(tokens[pos:]))
    return result


def number_text(x: float, lang: str = "ru") -> tuple[str, str]:
    """(для экрана, для речи): 2.5 → «2,5», «две целых пять десятых»."""
    x = round(x, 2)
    sign = "-" if x < 0 else ""
    x = abs(x)
    whole = int(x)
    frac = round((x - whole) * 100)
    if frac == 0:
        shown = f"{sign}{whole}"
        if lang == "en":
            spoken = ("minus " if sign else "") + numwords.en_cardinal(whole) if whole < 10 ** 9 else shown
        else:
            spoken = ("минус " if sign else "") + numwords.ru_cardinal(whole) if whole < 10 ** 9 else shown
        return shown, spoken
    tenths = frac % 10 == 0
    part = frac // 10 if tenths else frac
    if lang == "en":
        digits = f"{x:.2f}".rstrip("0").split(".")[1]
        spoken = ("minus " if sign else "") + numwords.en_cardinal(whole) + " point " + \
            " ".join(numwords.en_cardinal(int(d)) for d in digits)
        return f"{sign}{x:.2f}".rstrip("0"), spoken
    shown = f"{sign}{x:.2f}".rstrip("0").replace(".", ",")
    unit = plural(part, "десятая", "десятых", "десятых") if tenths else plural(part, "сотая", "сотых", "сотых")
    spoken = ("минус " if sign else "") + numwords.ru_cardinal(whole, feminine=True) + " " + \
        plural(whole, "целая", "целых", "целых") + " " + numwords.ru_cardinal(part, feminine=True) + " " + unit
    return shown, spoken


def calculate(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    expr = to_expression(text)
    if expr is None:
        return say("calc_what", lang)
    try:
        value = evaluate(expr)
    except ZeroDivisionError:
        return say("calc_zero", lang)
    except (CalcError, OverflowError, ValueError):
        return say("calc_what", lang)
    if abs(value) >= 1e15:
        return say("calc_big", lang)
    shown, spoken = number_text(value, lang)
    tmpl = say("calc_result", lang, n="{n}")
    return tmpl.replace("{n}", shown), tmpl.replace("{n}", spoken)
