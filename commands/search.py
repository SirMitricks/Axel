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
_TRIGGERS = ("узнай", "узнать", "загугли", "погугли", "гугли", "найди", "поищи", "ищи", "найти", "поиск", "search", "google",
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


def ask_web(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """Голый вопрос: «почему небо голубое» → поиск в Google всей фразой."""
    query = text.strip(" ?")
    title, url = ENGINES["google"]
    webbrowser.open(url + quote_plus(query), new=2)
    return say("search_done", lang, query=query, engine=title)


# Вопросительные слова для «последнего шанса»: фраза не подошла ни к одной команде.
QUESTION_WORDS = ("почему", "зачем", "как", "где", "когда", "сколько", "кто", "что", "какой", "какая",
                  "какое", "какие", "каков", "откуда", "куда", "чем", "чего", "кого", "чей", "чья")
_ABOUT_ME = ("ты", "тебя", "тебе", "тобой", "твой", "твоя", "твое", "твои", "аксель")


def is_question(text: str) -> bool:
    """Вопрос «к интернету»: начинается с вопросительного слова и в нём ≥2 слов после него.
    «как дела» и вопросы про самого Акселя («как тебя зовут») — не в поиск."""
    words = text.strip(" ?").split()
    return (len(words) >= 3 and words[0] in QUESTION_WORDS
            and not any(w in _ABOUT_ME for w in words))
