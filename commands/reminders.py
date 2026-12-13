"""Напоминания: «напомни через двадцать минут выпить воды»,
«напомни в семь вечера позвонить маме», «напомни завтра в 9 утра про встречу».

Хранятся в data/reminders.json и переживают перезапуск: start() при запуске
Axel заново ставит их, а пропущенные (ПК был выключен) озвучивает сразу.
Когда напоминание срабатывает, Axel говорит его через тот же канал, что и
таймер (extras._notify).
"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta
from typing import Callable

from commands import extras, numwords
from commands.numparse import numbers
from commands.phrases import say
from core import storage

FILE = "reminders.json"
_lock = threading.RLock()
_timers: dict[str, threading.Timer] = {}
_listeners: list[Callable[[], None]] = []
_now: Callable[[], datetime] = datetime.now

_LEAD = {"напомни", "напомнить", "напомню", "напоминание", "поставь", "создай", "сделай", "добавь",
         "мне", "пожалуйста", "remind", "me", "set", "a", "reminder", "create"}
_JOIN = {"что", "чтобы", "что-то", "to", "that"}
_UNIT_STEMS = ("секунд", "сек", "минут", "мин", "час", "полчас", "полминут",
               "second", "minute", "hour", "half")
_DAYPART = {"утра": 0, "утром": 0, "дня": 12, "днем": 12, "вечера": 12, "вечером": 12,
            "ночи": 0, "ночью": 0, "am": 0, "pm": 12}


def on_change(fn: Callable[[], None]) -> None:
    """GUI подписывается, чтобы обновить список напоминаний."""
    _listeners.append(fn)


def _changed() -> None:
    for fn in list(_listeners):
        try:
            fn()
        except Exception:
            pass


def load() -> list[dict]:
    items = storage.load_json(FILE, [])
    return items if isinstance(items, list) else []


def _save(items: list[dict]) -> None:
    storage.save_json(FILE, items)
    _changed()


# ---------------------------------------------------------------- разбор

def _parse_in(words: list[str]) -> tuple[int, int, int] | None:
    """«через двадцать минут» → (секунд, начало, конец) в списке слов."""
    for i, w in enumerate(words):
        if w not in ("через", "in"):
            continue
        j = i + 1
        spans = {s: e for _, s, e in numbers(" ".join(words))}
        while j < len(words):
            if j in spans:
                j = spans[j]
            elif words[j].startswith(_UNIT_STEMS) or words[j] in ("и", "and", "an", "a", "одну"):
                j += 1
            else:
                break
        secs = extras.parse_duration(" ".join(words[i:j]))
        if secs:
            return secs, i, j
    return None


def _parse_at(words: list[str], now: datetime) -> tuple[datetime, int, int] | None:
    """«в семь тридцать вечера», «в 19 30», «завтра в 9 утра» → (момент, начало, конец)."""
    nums = numbers(" ".join(words))
    by_start = {s: (v, e) for v, s, e in nums}
    for i, w in enumerate(words):
        if w not in ("в", "во", "at") or i + 1 not in by_start:
            continue
        hour, j = by_start[i + 1]
        minute = 0
        if j < len(words) and words[j].startswith(("час", "hour", "o'clock")):
            j += 1
        if j in by_start and by_start[j][0] < 60:
            minute, j = by_start[j]
            if j < len(words) and words[j].startswith(("минут", "minute")):
                j += 1
        part = None
        if j < len(words) and words[j] in _DAYPART:
            part = words[j]
            j += 1
        if hour > 23 or minute > 59:
            continue
        if part in ("дня", "днем", "вечера", "вечером", "pm") and hour < 12:
            hour += 12
        if part in ("ночи", "ночью") and hour == 12:
            hour = 0
        start = i
        day_shift = 0
        if any(x.startswith(("завтр", "tomorrow")) for x in words):
            day_shift = 1
        if any(x.startswith("послезавтр") for x in words):
            day_shift = 2
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0) + timedelta(days=day_shift)
        if day_shift == 0 and due <= now:
            # «в 7» без «вечера», а 7 утра уже прошло — значит, вечер; иначе завтра
            if part is None and hour < 12 and due + timedelta(hours=12) > now:
                due += timedelta(hours=12)
            else:
                due += timedelta(days=1)
        return due, start, j
    return None


def parse(text: str, now: datetime | None = None) -> tuple[datetime | None, str]:
    """Фраза → (когда, о чём). Когда = None, если время не названо."""
    now = now or _now()
    words = text.split()
    due, cut = None, None
    hit = _parse_in(words)
    if hit:
        secs, s, e = hit
        due, cut = now + timedelta(seconds=secs), (s, e)
    else:
        at = _parse_at(words, now)
        if at:
            due, s, e = at
            cut = (s, e)
    rest = words if cut is None else words[:cut[0]] + words[cut[1]:]
    rest = [w for w in rest if not w.startswith(("завтр", "послезавтр", "tomorrow"))
            and w not in ("сегодня", "today")]
    while rest and (rest[0] in _LEAD or rest[0] in _JOIN):
        rest.pop(0)
    while rest and rest[-1] in _JOIN:
        rest.pop()
    return due, " ".join(rest)


# ---------------------------------------------------------------- расписание

def _when_phrase(due: datetime, lang: str, now: datetime | None = None) -> tuple[str, str]:
    now = now or _now()
    hhmm = f"{due.hour}:{due.minute:02d}"
    if lang == "en":
        day = "tomorrow " if due.date() > now.date() else ""
        return f"{day}at {hhmm}", f"{day}at {numwords.en_time(due.hour, due.minute)}"
    day = "завтра " if due.date() == (now + timedelta(days=1)).date() else (
        "" if due.date() == now.date() else f"{due.day}.{due.month:02d} ")
    return f"{day}в {hhmm}", f"{day}в {numwords.ru_time(due.hour, due.minute)}"


def _fire(rid: str) -> None:
    with _lock:
        items = load()
        item = next((x for x in items if x["id"] == rid), None)
        _timers.pop(rid, None)
        if item is None:
            return
        _save([x for x in items if x["id"] != rid])
    lang = item.get("lang", "ru")
    extras._notify(say("reminder_fire", lang, text=item["text"]), lang)


def _schedule(item: dict) -> None:
    due = datetime.fromisoformat(item["due"])
    delay = max(0.5, (due - _now()).total_seconds())
    t = threading.Timer(delay, _fire, args=(item["id"],))
    t.daemon = True
    _timers[item["id"]] = t
    t.start()


def add(text: str, due: datetime, lang: str = "ru") -> dict:
    item = {"id": uuid.uuid4().hex[:8], "due": due.isoformat(timespec="seconds"), "text": text,
            "lang": lang, "created": _now().isoformat(timespec="seconds")}
    with _lock:
        items = load()
        items.append(item)
        items.sort(key=lambda x: x["due"])
        _save(items)
        _schedule(item)
    return item


def remove(rid: str) -> bool:
    with _lock:
        items = load()
        keep = [x for x in items if x["id"] != rid]
        t = _timers.pop(rid, None)
        if t:
            t.cancel()
        if len(keep) != len(items):
            _save(keep)
            return True
    return False


def start() -> None:
    """При запуске Axel: поставить сохранённые напоминания (пропущенные — сразу)."""
    with _lock:
        for item in load():
            if item["id"] not in _timers:
                _schedule(item)


def stop_all() -> None:
    with _lock:
        for t in _timers.values():
            t.cancel()
        _timers.clear()


# ---------------------------------------------------------------- команды

def set_reminder(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    due, what = parse(text)
    if not what:
        what = "то, о чём ты просил" if lang == "ru" else "something"
    if due is None:
        from core.context import CONTEXT

        def answer(reply: str):
            when, _ = parse(reply)
            if when is None:
                return None
            add(what, when, lang)
            return _set_reply(what, when, lang)
        CONTEXT.ask_free(answer, lang)
        return say("reminder_when", lang)
    add(what, due, lang)
    return _set_reply(what, due, lang)


def _set_reply(what: str, due: datetime, lang: str) -> tuple[str, str]:
    shown, spoken = _when_phrase(due, lang)
    tmpl = say("reminder_set", lang, text=what, when="{w}")
    return tmpl.replace("{w}", shown), tmpl.replace("{w}", spoken)


def list_reminders(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    items = load()
    if not items:
        return say("reminder_none", lang)
    shown, spoken = [], []
    for item in items[:5]:
        s, p = _when_phrase(datetime.fromisoformat(item["due"]), lang)
        shown.append(f"{s} — {item['text']}")
        spoken.append(f"{p}: {item['text']}")
    n = len(items)
    count = (numwords.en_cardinal(n) if lang == "en" else numwords.ru_cardinal(n, feminine=False))
    head = say("reminder_list", lang, n="{n}")
    return (head.replace("{n}", str(n)) + ": " + "; ".join(shown),
            head.replace("{n}", count) + ": " + "; ".join(spoken))


def cancel_reminders(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    items = load()
    if not items:
        return say("reminder_none", lang)
    words = text.split()
    if any(w.startswith(("последн", "last")) for w in words):
        last = max(items, key=lambda x: x.get("created", x["due"]))
        remove(last["id"])
        return say("reminder_cancelled_one", lang, text=last["text"])
    for item in items:
        remove(item["id"])
    return say("reminder_cancelled", lang)
