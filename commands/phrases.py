"""Варианты ответов на русском и английском, чтобы Axel не повторялся.

У каждого ответа минимум 3 формулировки. Русские фразы без рода
(«готово», «запускаю»), чтобы не выбирать между «понял» и «поняла».
"""
from __future__ import annotations

import random

PHRASES: dict[str, dict[str, list[str]]] = {
    "ru": {
        "unknown": ["Не разобрал команду, повтори, пожалуйста",
                    "Такой команды я пока не знаю",
                    "Прости, не понятно. Скажи иначе"],
        "unknown_app": ["Такой программы нет в списке",
                        "Не знаю программу с таким названием",
                        "Эта программа мне не знакома"],
        "open_app": ["Запускаю {title}", "Открываю {title}", "Секунду, включаю {title}"],
        "app_not_found": ["Не получается найти, где установлен {title}. Укажи путь в настройках",
                          "{title} не находится на диске. Пропиши путь в config.json",
                          "Где лежит {title}, неизвестно. Добавь путь в настройки"],
        "close_app": ["Закрываю {title}", "Готово, {title} закрывается", "Выключаю {title}"],
        "not_running": ["{title} и так не запущен", "{title} сейчас не открыт",
                        "Закрывать нечего, {title} не работает"],
        "open_browser": ["Открываю браузер", "Запускаю браузер", "Браузер уже открывается"],
        "open_site": ["Открываю {title}", "Захожу на {title}", "Секунду, открываю {title}"],
        "unknown_site": ["Такого сайта нет в списке", "Не знаю такой сайт",
                         "Этот сайт мне не знаком"],
        "greeting": ["Привет! Чем помочь?", "Здравствуй! Слушаю", "Привет, я здесь"],
        "error": ["Не получилось: {error}", "Что-то пошло не так: {error}",
                  "Команда не выполнилась: {error}"],
    },
    "en": {
        "unknown": ["Sorry, I didn't catch that", "I don't know that command yet",
                    "Could you say that another way?"],
        "unknown_app": ["That app isn't on my list", "I don't know an app with that name",
                        "I'm not familiar with that app"],
        "open_app": ["Opening {title}", "Launching {title}", "Starting {title} now"],
        "app_not_found": ["I can't find where {title} is installed. Add the path in settings",
                          "{title} isn't on the disk. Put its path in config.json",
                          "I don't know where {title} lives. Add its path to settings"],
        "close_app": ["Closing {title}", "Done, {title} is closing", "Shutting down {title}"],
        "not_running": ["{title} isn't running", "{title} is not open right now",
                        "Nothing to close, {title} isn't running"],
        "open_browser": ["Opening the browser", "Launching the browser",
                         "The browser is on its way"],
        "open_site": ["Opening {title}", "Going to {title}", "One moment, opening {title}"],
        "unknown_site": ["That site isn't on my list", "I don't know that site",
                         "I'm not familiar with that site"],
        "greeting": ["Hi! How can I help?", "Hello! I'm listening", "Hey, I'm here"],
        "error": ["That didn't work: {error}", "Something went wrong: {error}",
                  "The command failed: {error}"],
    },
}


def say(key: str, lang: str = "ru", **values: str) -> str:
    return random.choice(PHRASES[lang][key]).format(**values)
