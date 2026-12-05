"""Поиск в интернете: «загугли рецепт пиццы», «найди на ютубе лофи», «найди в яндексе погоду»."""
from __future__ import annotations

import webbrowser
from urllib.parse import quote_plus

from commands.phrases import say

ENGINES = {
    "google": ("Google", "https://www.google.com/search?q="),
    "youtube": ("YouTube", "https://www.youtube.com/results?search_query="),
    "yandex": ("Яндекс", "https://ya.ru/search/?text="),
}
# Слова-команды и названия сервисов, которые не входят в сам запрос.
_TRIGGERS = ("загугли", "погугли", "гугли", "найди", "поищи", "ищи", "найти", "поиск", "search", "google",
             "look", "find")
_PLATFORM = {
    "youtube": ("на ютубе", "в ютубе", "на youtube", "в youtube", "ютуб", "on youtube", "youtube"),
    "yandex": ("в яндексе", "на яндексе", "яндекс", "in yandex", "on yandex", "yandex"),
    "google": ("в гугле", "в google", "в интернете", "в инете", "в сети", "on google", "in google",
               "on the internet", "online", "for", "up"),
}


def parse(text: str) -> tuple[str, str]:
    """→ (движок, запрос). «найди на ютубе лофи хип хоп» → ("youtube", "лофи хип хоп")."""
    padded = f" {text} "
    engine = "google"
    for key in ("youtube", "yandex"):
        if any(f" {p} " in padded for p in _PLATFORM[key]):
            engine = key
            break
    for phrases in _PLATFORM.values():
        for p in sorted(phrases, key=len, reverse=True):
            padded = padded.replace(f" {p} ", " ")
    words = padded.split()
    # всё до слова-команды включительно — не запрос («аксель пожалуйста загугли …»)
    for i, w in enumerate(words):
        if w.startswith(_TRIGGERS):
            words = words[i + 1:]
            break
    return engine, " ".join(words)


def web_search(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    engine, query = parse(text)
    if not query:
        return say("search_what", lang)
    title, url = ENGINES[engine]
    webbrowser.open(url + quote_plus(query), new=2)
    if lang == "en" and engine == "yandex":
        title = "Yandex"
    return say("search_done", lang, query=query, engine=title)
