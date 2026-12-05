"""Варианты ответов на русском и английском, чтобы Axel не повторялся.

Характер: дружелюбный, на «ты», иногда лёгкая шутка. Axel говорит о себе
в мужском роде (решение Nita). У каждого ответа минимум 4 формулировки,
последние две подряд не повторяются.

Ударение для Silero можно ставить «+» перед ударной гласной («зам+ок»):
на экран «+» не попадает, в речь — попадает.
"""
from __future__ import annotations

import random

PHRASES: dict[str, dict[str, list[str]]] = {
    "ru": {
        "unknown": ["Хм, не расслышал. Скажи ещё раз?",
                    "Такого я пока не умею, но звучит интересно",
                    "Прости, не понял. Попробуй сказать иначе",
                    "Эту команду я ещё не выучил",
                    "Что-то не разобрал. Повтори, пожалуйста",
                    "Не понял, что нужно. Давай ещё раз",
                    "Кажется, я тебя не так услышал. Повтори?"],
        "unknown_app": ["Такой программы у меня в списке нет",
                        "С этой программой я не знаком",
                        "Хм, не знаю такую программу",
                        "Не нашёл такую программу в своём списке",
                        "Эту программу я пока не умею запускать",
                        "Такую программу я не знаю. Можно добавить её в настройки"],
        "open_app": ["Запускаю {title}", "Открываю {title}", "Секунду, включаю {title}",
                     "Готово, {title} уже открывается", "{title}? Сейчас будет",
                     "Уже запускаю {title}", "Лови {title}", "Открыл {title}"],
        "app_not_found": ["Не могу найти, где установлен {title}. Укажи путь в настройках",
                          "{title} не нашёл на диске. Пропиши путь в config.json",
                          "Искал {title}, но не нашёл. Добавь путь в настройки",
                          "Похоже, {title} установлен где-то не там, где я ищу. Подскажи путь в настройках"],
        "close_app": ["Закрываю {title}", "Готово, {title} закрыт", "Выключаю {title}",
                      "{title} закрываю, отдыхай", "Хорошо, закрыл {title}",
                      "Попросил {title} закрыться", "Всё, {title} больше не мешает"],
        "not_running": ["{title} и так не запущен", "{title} сейчас не открыт",
                        "Закрывать нечего, {title} не работает",
                        "{title} уже выключен, всё спокойно",
                        "Я проверил: {title} не запущен"],
        "open_browser": ["Открываю браузер", "Запускаю браузер", "Браузер уже открывается",
                         "Сейчас будет браузер", "Готово, открыл браузер",
                         "Браузер на подходе", "Секунду, запускаю браузер"],
        "open_site": ["Открываю {title}", "Захожу на {title}", "Секунду, открываю {title}",
                      "{title} уже открывается", "Готово, {title} на экране",
                      "Перехожу на {title}", "Открыл {title}"],
        "unknown_site": ["Такого сайта нет в моём списке", "Не знаю такой сайт",
                         "С этим сайтом я не знаком", "Этот сайт я пока не умею открывать",
                         "Хм, такого сайта у меня нет"],
        "greeting_morning": ["Доброе утро! Чем помочь?", "Утро доброе! Я на связи",
                             "Привет! Хорошего утра. Что делаем?",
                             "Доброе утро! Готов к работе"],
        "greeting_day": ["Привет! Чем помочь?", "Здравствуй! Слушаю", "Привет, я здесь",
                         "Добрый день! Что нужно?", "Привет! Рад слышать",
                         "О, привет! Что делаем?"],
        "greeting_evening": ["Добрый вечер! Чем помочь?", "Привет! Как прошёл день?",
                             "Вечер добрый! Я на связи", "Привет! Что делаем этим вечером?"],
        "greeting_night": ["Привет! Не спится?", "Доброй ночи! Чем помочь?",
                           "Привет! Ночь, а мы не спим. Что нужно?", "Ночь на дворе, но я на связи"],
        "late_comment": ["Уже поздно, не забудь поспать", "Поздновато, кстати",
                         "Пора бы и отдохнуть", "Ночь на дворе"],
        "error": ["Не получилось: {error}", "Что-то пошло не так: {error}",
                  "Команда не выполнилась: {error}", "Упс, ошибка: {error}",
                  "Не вышло, вот что случилось: {error}"],
        "file_created": ["Создал {what} «{name}». Папка: {where}", "Готово: {what} «{name}», лежит в папке {where}",
                         "{what} «{name}» уже ждёт тебя. Папка: {where}", "Сделал {what} «{name}», папка {where}"],
        "ask_replace": ["Файл {name} уже есть в папке {where}. Заменить его?",
                        "В папке {where} уже лежит {name}. Заменить?",
                        "{name} там уже есть. Заменяю или оставляем старый?",
                        "Такой файл уже есть: {name}. Заменить?"],
        "file_kept": ["Хорошо, оставил {name} как есть", "Ладно, {name} не трогаю",
                      "Понял, старый {name} остаётся", "Окей, ничего не заменял"],
        "folder_opened": ["Открываю {folder}", "Вот {folder}", "Открыл {folder}", "Готово, {folder} на экране"],
        "folder_unknown": ["Какую папку открыть?", "Не понял, какая папка нужна",
                           "Уточни папку: загрузки, документы, рабочий стол или диск",
                           "Такую папку я не знаю"],
        "no_last_file": ["Я ещё ничего не создавал, открывать нечего",
                         "Не помню последнего файла", "Последнего файла нет, сначала создай что-нибудь",
                         "Не знаю, какой файл открыть"],
        "file_opened": ["Открываю {name}", "Вот {name}", "Открыл {name}", "{name} открывается"],
        "unknown_file_type": ["Какой файл создать? Word, Excel, презентацию или текстовый?",
                              "Не понял, какой файл нужен. Скажи, например: создай документ Word",
                              "Такой тип файла я пока не умею создавать",
                              "Уточни тип файла: ворд, эксель, презентация или текст"],
        "folder_not_found": ["Не вижу такого места: {folder}", "Папки {folder} нет",
                             "Не нашёл {folder}. Проверь, что диск подключён",
                             "{folder} недоступен, файл не создал"],
        # Для этапа 2 (core/wakeword.py): переспрос после тишины и приветствие при запуске.
        "wake_followup": ["Что-нибудь нужно?", "Я слушаю", "Тебе что-то нужно?",
                          "Говори, я здесь", "Чем помочь?", "Слушаю тебя", "Да-да?"],
        "startup": ["Аксель на связи", "Я готов, зови", "Привет, я запустился",
                    "Аксель здесь, если что, зови", "Готов к работе"],
    },
    "en": {
        "unknown": ["Hmm, I didn't catch that. Say it again?",
                    "I can't do that yet, but it sounds interesting",
                    "Sorry, I didn't get that. Try another way",
                    "I haven't learned that command yet",
                    "I missed that. Could you repeat it?",
                    "Not sure what you need. One more time?"],
        "unknown_app": ["That app isn't on my list", "I don't know that app",
                        "Hmm, never heard of that app", "I couldn't find that app on my list",
                        "I can't launch that one yet. You can add it in settings"],
        "open_app": ["Opening {title}", "Launching {title}", "Starting {title} now",
                     "{title}? Coming right up", "Here comes {title}", "On it, opening {title}",
                     "Done, {title} is starting"],
        "app_not_found": ["I can't find where {title} is installed. Add the path in settings",
                          "{title} isn't on the disk. Put its path in config.json",
                          "I looked for {title} but couldn't find it. Add its path to settings",
                          "Seems {title} is installed somewhere else. Tell me the path in settings"],
        "close_app": ["Closing {title}", "Done, {title} is closed", "Shutting down {title}",
                      "Okay, closed {title}", "Asked {title} to close",
                      "{title} won't bother you anymore"],
        "not_running": ["{title} isn't running", "{title} is not open right now",
                        "Nothing to close, {title} isn't running",
                        "I checked, {title} is already off"],
        "open_browser": ["Opening the browser", "Launching the browser",
                         "The browser is on its way", "Browser coming right up",
                         "Done, the browser is opening", "One sec, starting the browser"],
        "open_site": ["Opening {title}", "Going to {title}", "One moment, opening {title}",
                      "{title} is on its way", "Here's {title}", "Done, {title} is open"],
        "unknown_site": ["That site isn't on my list", "I don't know that site",
                         "I'm not familiar with that site", "I can't open that site yet"],
        "greeting_morning": ["Good morning! How can I help?", "Morning! I'm here",
                             "Hi! Have a great morning. What's up?", "Good morning! Ready to go"],
        "greeting_day": ["Hi! How can I help?", "Hello! I'm listening", "Hey, I'm here",
                         "Good afternoon! What do you need?", "Hi! Good to hear you"],
        "greeting_evening": ["Good evening! How can I help?", "Hi! How was your day?",
                             "Evening! I'm here", "Hey! What are we doing tonight?"],
        "greeting_night": ["Hi! Can't sleep?", "Hey, night owl! What do you need?",
                           "It's late, but I'm here", "Hi! Burning the midnight oil?"],
        "late_comment": ["It's late, don't forget to sleep", "Getting late, by the way",
                         "Maybe time to rest soon", "It's the middle of the night"],
        "error": ["That didn't work: {error}", "Something went wrong: {error}",
                  "The command failed: {error}", "Oops, an error: {error}"],
        "file_created": ["Created {what} named {name} in {where}", "Done: {what}, {name}, in {where}",
                         "{name} is ready in {where}", "Made {what} called {name} in {where}"],
        "ask_replace": ["{name} already exists in {where}. Replace it?",
                        "There's already {name} in {where}. Replace?",
                        "{name} is already there. Replace it or keep the old one?",
                        "That file already exists: {name}. Replace?"],
        "file_kept": ["Okay, I left {name} as is", "Fine, not touching {name}",
                      "Got it, the old {name} stays", "Okay, nothing replaced"],
        "folder_opened": ["Opening {folder}", "Here's {folder}", "Opened {folder}", "Done, {folder} is open"],
        "folder_unknown": ["Which folder should I open?", "Not sure which folder you mean",
                           "Downloads, documents, desktop or a drive?", "I don't know that folder"],
        "no_last_file": ["I haven't created anything yet", "I don't remember a last file",
                         "No recent file, create something first", "Not sure which file to open"],
        "file_opened": ["Opening {name}", "Here's {name}", "Opened {name}", "{name} is opening"],
        "unknown_file_type": ["What kind of file? Word, Excel, PowerPoint or text?",
                              "Not sure which file you need. Try: create a Word document",
                              "I can't create that file type yet",
                              "Which type: Word, Excel, presentation or text?"],
        "folder_not_found": ["I can't see {folder}", "{folder} doesn't exist",
                             "Couldn't find {folder}. Is the drive connected?",
                             "{folder} isn't available, so no file"],
        "wake_followup": ["Need anything?", "I'm listening", "Did you want something?",
                          "Go ahead, I'm here", "How can I help?"],
        "startup": ["Axel online", "I'm ready, just call me", "Hi, I'm up and running",
                    "Axel here, call me anytime", "Ready to work"],
    },
}


def part_of_day(hour: int) -> str:
    """morning 5–11, day 12–17, evening 18–22, night 23–4."""
    if 5 <= hour <= 11:
        return "morning"
    if 12 <= hour <= 17:
        return "day"
    if 18 <= hour <= 22:
        return "evening"
    return "night"


# Сколько последних вариантов не повторять для каждого ответа.
NO_REPEAT = 2
_recent: dict[tuple[str, str], list[str]] = {}


def pick(lang: str, key: str) -> str:
    """Случайный вариант, не совпадающий с последними NO_REPEAT для этого ответа."""
    options = PHRASES[lang][key]
    recent = _recent.setdefault((lang, key), [])
    fresh = [o for o in options if o not in recent] or options
    choice = random.choice(fresh)
    recent.append(choice)
    keep = min(NO_REPEAT, len(options) - 1)
    del recent[: len(recent) - keep]
    return choice


def say(key: str, lang: str = "ru", **values: str) -> str:
    return pick(lang, key).format(**values)
