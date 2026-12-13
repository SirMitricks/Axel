"""Заметки: «запиши заметку купить хлеб», «прочитай заметки»,
«удали последнюю заметку», «очисти заметки» (с подтверждением).

Хранятся в data/notes.json; окно Axel показывает их на вкладке «Заметки».
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable

from commands import numwords
from commands.phrases import say
from core import storage
from core.context import CONTEXT

FILE = "notes.json"
_listeners: list[Callable[[], None]] = []
_LEAD = {"запиши", "записать", "запишите", "запомни", "запомнить", "добавь", "создай", "сделай",
         "новую", "новая", "заметку", "заметка", "заметки", "заметках", "в", "мне", "что", "чтобы",
         "пожалуйста", "текст", "note", "take", "a", "write", "down", "add", "to", "notes",
         "remember", "that", "make"}


def on_change(fn: Callable[[], None]) -> None:
    _listeners.append(fn)


def load() -> list[dict]:
    items = storage.load_json(FILE, [])
    return items if isinstance(items, list) else []


def save(items: list[dict]) -> None:
    storage.save_json(FILE, items)
    for fn in list(_listeners):
        try:
            fn()
        except Exception:
            pass


def add(text: str) -> None:
    items = load()
    items.append({"time": datetime.now().isoformat(timespec="seconds"), "text": text})
    save(items)


def extract(text: str) -> str:
    words = text.split()
    while words and words[0] in _LEAD:
        words.pop(0)
    return " ".join(words)


def add_note(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    body = extract(text)
    if not body:
        def answer(reply: str) -> str | None:
            body2 = extract(reply)
            if not body2:
                return None
            add(body2)
            return say("note_added", lang)
        CONTEXT.ask_free(answer, lang)
        return say("note_what", lang)
    add(body)
    return say("note_added", lang)


def read_notes(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    items = load()
    if not items:
        return say("notes_empty", lang)
    last = items[-5:]
    n = len(items)
    head = say("notes_read", lang, n="{n}")
    body = "; ".join(x["text"] for x in reversed(last))
    count = numwords.en_cardinal(n) if lang == "en" else numwords.ru_cardinal(n, feminine=True)
    return head.replace("{n}", str(n)) + ": " + body, head.replace("{n}", count) + ": " + body


def delete_notes(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    items = load()
    if not items:
        return say("notes_empty", lang)
    if any(w.startswith(("последн", "last")) for w in text.split()):
        removed = items.pop()
        save(items)
        return say("note_deleted", lang, text=removed["text"])

    def yes() -> str:
        save([])
        return say("notes_cleared", lang)

    CONTEXT.ask(yes, lambda: say("op_cancelled", lang), lang)
    n = len(items)
    tmpl = say("notes_clear_confirm", lang, n="{n}")
    count = numwords.en_cardinal(n) if lang == "en" else numwords.ru_cardinal(n, feminine=True)
    return tmpl.replace("{n}", str(n)), tmpl.replace("{n}", count)
