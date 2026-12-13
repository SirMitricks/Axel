"""Разбор распознанной фразы и вызов нужной команды.

Вход: текст от русской модели Vosk ("аксель который час") и, по желанию,
тексты других моделей: alt={"names": "steam", "en": "axel what time is it"}.
  names — английская модель с грамматикой только из названий программ и сайтов;
  en    — свободная английская модель.
Выход: фраза для голосового ответа (handle) или Reply (respond):
  text — для экрана (числа цифрами), speech — для синтеза (числа словами),
  lang — каким голосом озвучивать.

Порядок выбора:
1. Русская фраза дала намерение — выполняем его и отвечаем по-русски.
   Если это команда про программу или сайт, а названия в русском тексте нет,
   название ищем в alt["names"], потом в alt["en"]. Если программы нет,
   а сайт с таким названием есть, открываем сайт.
2. Русская фраза ничего не дала, а английская дала — выполняем английскую
   и отвечаем по-английски.
3. Ничего не подошло — «не понял» по-русски.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from commands import (apps, calc, chat, custom, extras, fileops, files, folders, howto, info, media,
                      notes, reminders, search, system, ui, weather, web)
from core import diaglog
from commands.phrases import say
from core.context import CONTEXT

# Совпадает со списком из core/wakeword.py (этап 2) + английский вариант.
WAKE_WORDS = {
    "ru": ("аксель", "акселя", "аксел", "оксель", "аксаль"),
    # «excel» сюда не входит: «создай файл excel» — это Excel, а не «Аксель»
    "en": ("axel", "axle", "accel"),
}
FILLER_WORDS = ("пожалуйста", "please")


@dataclass
class Reply:
    text: str
    lang: str  # "ru" или "en" — каким голосом озвучивать
    speech: str | None = None  # что произнести; None — произнести text
    # True — Axel задал вопрос и ждёт ответа («Заменить?»): этап 2 может
    # сразу слушать ответ без слова «Аксель».
    expects_answer: bool = False

    @property
    def to_speak(self) -> str:
        return self.speech or self.text


def normalize(text: str, lang: str = "ru") -> str:
    """Строчные буквы, ё→е, без пунктуации, без слова активации и вежливых слов."""
    text = _math_signs((text or "").lower().replace("ё", "е"), lang)
    # точку внутри слова оставляем: «readme.md», «v1.2»
    text = re.sub(r"(?<=\w)\.(?=\w)", "\u0000", text)
    text = re.sub(r"[^\w\s\u0000-]", " ", text).replace("\u0000", ".")
    # Слово активации срезаем в начале фразы в любом написании и на любом языке:
    # Whisper пишет «Аксель», «Axel», «Аксел» или «Акcель» с латинской «c».
    skip = {w for words in WAKE_WORDS.values() for w in words}
    words = text.split()
    while words and _fold(words[0]) in skip:
        words = words[1:]
    return " ".join(w for w in words if w not in FILLER_WORDS)


# Знаки, которые распознавание Google пишет цифрами: «15% от 2.000», «7 × 8», «2+2», «2,5».
# Ниже пунктуация вырезается, поэтому знаки заранее превращаем в слова калькулятора.
_SIGN_WORDS = {
    "ru": {"%": "процентов", "*": "умножить", "/": "разделить", "+": "плюс", "-": "минус"},
    "en": {"%": "percent", "*": "times", "/": "divided", "+": "plus", "-": "minus"},
}


def _math_signs(text: str, lang: str) -> str:
    words = _SIGN_WORDS.get(lang, _SIGN_WORDS["ru"])
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)  # «2,5» → «2.5»
    text = re.sub(r"(?<=\d)\s*%", f" {words['%']} ", text)
    text = re.sub(r"\s*[×✕✖⋅·*]\s*", f" {words['*']} ", text)
    text = re.sub(r"\s*÷\s*", f" {words['/']} ", text)
    # «+», «/», «-» — только между числами: «C++», «2024-отчёт» и пути не трогаем
    text = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", f" {words['+']} ", text)
    text = re.sub(r"(?<=\d)\s*/\s*(?=\d)", f" {words['/']} ", text)
    text = re.sub(r"(?<=\d)\s*[-−–]\s*(?=\d)", f" {words['-']} ", text)
    return text


# латинские буквы, похожие на русские (смешанное написание у Whisper)
_HOMOGLYPHS = str.maketrans("aceopxyk", "асеорхук")


def _fold(word: str) -> str:
    """«акcель» с латинской c → «аксель»; чисто латинские слова не трогаем."""
    if word.isascii():
        return word
    return word.translate(_HOMOGLYPHS)


# handler(text, lang, alt_texts) -> str или (текст для экрана, текст для речи)
Handler = Callable[[str, str, "list[str] | None"], "str | tuple[str, str]"]


@dataclass
class Intent:
    name: str
    # Каждый элемент — набор слов, которые должны встретиться вместе.
    # Достаточно совпадения любого набора. Слово сравнивается по началу (основе).
    patterns: list[tuple[str, ...]]
    handler: Handler
    # exact=True — слово должно совпасть целиком (чтобы «hi» не ловило «him»).
    exact: bool = False
    # Дополнительная проверка по словам: например, «10 х 100» без слов «сколько будет».
    check: "Callable[[list[str]], bool] | None" = None

    def _has(self, words: list[str], stem: str) -> bool:
        # «=слово» — только целое слово, даже если намерение сравнивает по основе
        if stem.startswith("="):
            return stem[1:] in words
        return stem in words if self.exact else any(w.startswith(stem) for w in words)

    def matches(self, words: list[str]) -> bool:
        if self.check is not None and self.check(words):
            return True
        return any(all(self._has(words, stem) for stem in pattern) for pattern in self.patterns)


def _time(_text, lang, _alt):
    return info.time_reply_live(lang=lang)


def _date(_text, lang, _alt):
    return info.date_reply(lang=lang)


def _browser(_text, lang, _alt):
    return web.open_browser(lang=lang)


def _greeting(_text, lang, _alt):
    from datetime import datetime
    from commands.phrases import part_of_day
    return say("greeting_" + part_of_day(datetime.now().hour), lang)


# Порядок важен: более конкретные намерения выше.
OPEN_RU = ("откр", "запуст", "включ")
CLOSE_RU = ("закр", "заверш", "выйд")
OPEN_EN = ("open", "launch", "start", "run")
CLOSE_EN = ("close", "quit", "exit", "kill")

# Новые команды (этап 5). Стоят первыми: их слова конкретнее старых
# («удали заметки» — не файл, «создай напоминание» — не документ).
EXTRA_RU = [
    Intent("ui_hide", [("спрячь",), ("скрой", "окн"), ("сверн", "себя"), ("сверн", "окно", "акс")],
           ui.hide_window),
    Intent("ui_show", [("покажи", "окно"), ("покажи", "себя"), ("откр", "окно"), ("покажись",)],
           ui.show_window),
    Intent("ui_settings", [("откр", "настройк"), ("покаж", "настройк"), ("откр", "параметр")],
           ui.open_settings),
    Intent("reminder_cancel", [("отмен", "напомин"), ("удал", "напомин"), ("очист", "напомин"),
                               ("убер", "напомин")], reminders.cancel_reminders),
    Intent("reminder_list", [("какие", "напомин"), ("список", "напомин"), ("мои", "напомин"),
                             ("покажи", "напомин"), ("прочит", "напомин"), ("есть", "напомин")],
           reminders.list_reminders),
    Intent("reminder_set", [("напомн",), ("напомин",)], reminders.set_reminder),
    Intent("notes_delete", [("удал", "заметк"), ("очист", "заметк"), ("стер", "заметк"), ("сотри", "заметк")],
           notes.delete_notes),
    Intent("notes_read", [("прочит", "заметк"), ("что", "заметк"), ("покажи", "заметк"), ("мои", "заметк"),
                          ("какие", "заметк"), ("откр", "заметк"), ("зачитай", "заметк")], notes.read_notes),
    Intent("notes_add", [("запиш",), ("запомн",), ("заметк",)], notes.add_note),
    Intent("weather", [("погод",), ("зонт",), ("дожд", "будет"), ("градус", "улиц"), ("температур", "улиц"),
                       ("осадк",)], weather.weather),
    Intent("power_cancel", [("отмен", "выключ"), ("отмен", "перезагр"), ("не", "выключай")],
           system.cancel_power),
    Intent("power", [("выключ", "=компьютер"), ("выключ", "=комп"), ("выключ", "=пк"), ("перезагру",),
                     ("перезапусти", "компьютер"), ("заверш", "работ")], system.power),
    Intent("sleep", [("спящ",), ("усыпи",), ("=засыпай",)], system.sleep),
    Intent("lock", [("заблок",), ("блокир",)], system.lock),
    Intent("minimize_all", [("сверн",), ("покажи", "рабочий", "стол")], system.minimize_all),
    Intent("screenshot", [("скриншот",), ("скрин",), ("снимок", "экран"), ("сфоткай", "экран")],
           system.screenshot),
    Intent("bin_empty", [("очист", "корзин"), ("опустош", "корзин"), ("удал", "корзин"), ("вычист", "корзин")],
           system.empty_bin),
    Intent("bin_open", [("корзин",)], system.open_bin),
    Intent("sys_status", [("загрузк", "процесс"), ("загрузк", "памят"), ("загруж", "компьют"),
                          ("нагрузк",), ("оперативк",), ("сколько", "памят"), ("загрузк", "компьют")],
           system.status),
    Intent("calc", [("сколько", "будет"), ("посчита",), ("подсчита",), ("вычисл",), ("умнож",),
                    ("корень", "=из"), ("процент", "=от"), ("=плюс",), ("раздели", "=на"),
                    ("подели", "=на"), ("квадрат",)], calc.calculate, check=calc.is_example),
    Intent("chat_how", [("как", "дела"), ("как", "=ты"), ("как", "поживаешь"), ("как", "жизнь")], chat.how_are_you),
    Intent("chat_thanks", [("спасиб",), ("благодар",)], chat.thanks),
    Intent("chat_joke", [("шутк",), ("анекдот",), ("пошути",), ("рассмеши",)], chat.joke),
    Intent("chat_who", [("=кто", "=ты"), ("как", "тебя", "зовут"), ("твое", "имя")], chat.who),
    Intent("chat_praise", [("молодец",), ("умниц",), ("красав",), ("=круто",)], chat.praise),
]
EXTRA_EN = [
    Intent("ui_hide", [("hide",)], ui.hide_window, exact=True),
    Intent("ui_show", [("show", "window"), ("show", "yourself")], ui.show_window, exact=True),
    Intent("ui_settings", [("settings",)], ui.open_settings, exact=True),
    Intent("reminder_cancel", [("cancel", "reminders"), ("delete", "reminders"), ("cancel", "reminder"),
                               ("clear", "reminders")], reminders.cancel_reminders, exact=True),
    Intent("reminder_list", [("my", "reminders"), ("what", "reminders"), ("list", "reminders"),
                             ("show", "reminders")], reminders.list_reminders, exact=True),
    Intent("reminder_set", [("remind",), ("reminder",)], reminders.set_reminder, exact=True),
    Intent("notes_delete", [("delete", "notes"), ("clear", "notes"), ("delete", "note")], notes.delete_notes,
           exact=True),
    Intent("notes_read", [("read", "notes"), ("my", "notes"), ("show", "notes"), ("read", "my", "notes")],
           notes.read_notes, exact=True),
    Intent("notes_add", [("note",), ("write", "down"), ("remember",)], notes.add_note, exact=True),
    Intent("weather", [("weather",), ("umbrella",), ("rain",), ("temperature",)], weather.weather, exact=True),
    Intent("power_cancel", [("cancel", "shutdown"), ("cancel", "restart")], system.cancel_power, exact=True),
    Intent("power", [("shut", "down"), ("shutdown",), ("restart",), ("reboot",)], system.power, exact=True),
    Intent("sleep", [("sleep",)], system.sleep, exact=True),
    Intent("lock", [("lock",)], system.lock, exact=True),
    Intent("minimize_all", [("minimize",), ("show", "desktop")], system.minimize_all, exact=True),
    Intent("screenshot", [("screenshot",), ("screen", "shot")], system.screenshot, exact=True),
    Intent("bin_empty", [("empty", "bin"), ("empty", "recycle"), ("empty", "trash")], system.empty_bin,
           exact=True),
    Intent("sys_status", [("cpu",), ("memory",), ("ram",), ("system", "load")], system.status, exact=True),
    Intent("calc", [("plus",), ("times",), ("multiplied",), ("divided",), ("calculate",), ("square", "root"),
                    ("percent", "of")], calc.calculate, exact=True, check=calc.is_example),
    Intent("chat_how", [("how", "are", "you")], chat.how_are_you, exact=True),
    Intent("chat_thanks", [("thanks",), ("thank",)], chat.thanks, exact=True),
    Intent("chat_joke", [("joke",), ("funny",)], chat.joke, exact=True),
    Intent("chat_who", [("who", "are", "you"), ("your", "name")], chat.who, exact=True),
    Intent("chat_praise", [("good", "job"), ("well", "done"), ("awesome",)], chat.praise, exact=True),
]

INTENTS: dict[str, list[Intent]] = {
    "ru": [
        # «как открыть файл», «как сохранить файл на флешку» — подсказка команды,
        # а не поиск файла «как» (раньше так и было)
        Intent("how_to", [], howto.how_to, check=howto.check),
    ] + EXTRA_RU + [
        Intent("file_op", [("перенес",), ("перемест",), ("перетащ",), ("скопир",), ("копир",),
                           ("переимен",), ("перемен",), ("удал",), ("=вдали",)], fileops.file_op),
        Intent("create_file", [("созда",), ("сдела", "файл"), ("нов", "файл")], files.create_file),
        Intent("find_file", [("найди", "файл"), ("найди", "папк")], fileops.open_file),
        # Поиск в интернете: «узнай …», «загугли …», «найди на ютубе …».
        # Просто «найди …» без площадки — это поиск файла (решение Nita: для интернета — «узнай»).
        Intent("search", [("узнай",), ("загугл",), ("погугл",), ("=гугли",)]
               + [(v, w) for v in ("найди", "поищи", "=ищи")
                  for w in ("ютуб", "youtube", "яндекс", "гугл", "google", "интернет", "инет", "сети",
                            "=почему", "=зачем", "=как", "=что", "=кто", "=сколько", "=где", "=когда")],
               search.web_search),
        # «почему небо голубое», «что такое квазар» — вопрос сразу в поиск
        Intent("question", [("=почему",), ("=зачем",), ("=что", "=такое"), ("=кто", "=такой"),
                            ("=кто", "=такая"), ("=кто", "=такие"), ("=что", "=значит")], search.ask_web),
        # Музыка, которая уже играет (медиаклавиши)
        Intent("media_next", [("следующ",), ("переключ", "трек"), ("=дальше",), ("пропуст",)],
               media.next_track),
        Intent("media_prev", [("предыдущ",), ("прошл", "трек"), ("назад", "трек"), ("верни", "трек")],
               media.prev_track),
        Intent("media_pause", [("пауз",), ("останов", "музык"), ("останов", "трек"), ("выключ", "музык"),
                               ("продолж", "музык"), ("продолж", "играть"), ("включ", "музык"),
                               ("=играй",), ("сними", "пауз"), ("=продолжи",)], media.play_pause),
        # Громкость (клавиши громкости Windows)
        Intent("mute", [(v, "звук") for v in ("выключ", "отключ", "=включи", "верни")]
               + [("=без", "звука",), ("=заглуши",)], media.mute),
        Intent("volume", [("громч",), ("погромч",), ("тише",), ("потише",), ("=громкость",),
                          ("прибав", "звук"), ("убав", "звук"), ("прибав", "громк"), ("убав", "громк")],
               media.volume),
        Intent("timer_cancel", [("отмен", "таймер"), ("выключ", "таймер"), ("останов", "таймер")],
               extras.cancel_timer),
        Intent("timer_left", [("сколько", "остал"), ("скольк", "таймер")], extras.timer_left),
        Intent("timer", [("таймер",), ("засек",)], extras.set_timer),
        Intent("coin", [("монет",), ("орел", "решк")], extras.coin),
        Intent("dice", [("кубик",), ("кост",)], extras.dice),
        Intent("random", [("случайн",), ("рандом",)], extras.random_number),
        Intent("abilities", [("что", "умеешь"), ("что", "можешь"), ("помощ",), ("команд",)],
               extras.abilities),
        Intent("close_app", [(v,) for v in CLOSE_RU], apps.close_app),
        Intent("open_site", [("сайт",)], web.open_site),
        Intent("open_file", [("откр", "файл"), ("откр", "=документ"), ("найди", "файл"),
                             ("покажи", "файл"), ("откр", "точка"),
                             ("=найди",), ("=поищи",)], fileops.open_file),
        Intent("open_last_file", [(v, w) for v in OPEN_RU for w in ("его", "ее", "её", "этот", "последн")],
               folders.open_last_file),
        # Папки — только с «открой»: «включи музыку» оставляем будущему плееру.
        Intent("open_folder", [("откр", w) for w in
                               ("загрузк", "документы", "рабоч", "папк", "изображени",
                                "картинк", "музык", "видео")], folders.open_folder),
        # «диск» целым словом, чтобы «открой дискорд» не стал диском
        Intent("open_drive", [(v, f"={d}") for v in ("откр", "покаж", "зайди", "перейди")
                              for d in ("диск", "диска", "диски", "диске", "дисков")],
               folders.open_drive),
        Intent("open_browser", [(v, "браузер") for v in OPEN_RU] + [("браузер",)], _browser),
        Intent("time", [("котор", "час"), ("сколько", "врем"), ("врем",)], _time),
        Intent("date", [("како", "числ"), ("како", "сегодня", "ден"), ("дат",), ("числ",)], _date),
        Intent("open_app", [(v,) for v in OPEN_RU], apps.open_app),
        Intent("greeting", [("привет",), ("здравств",), ("добрый",), ("доброе",)], _greeting),
    ],
    "en": EXTRA_EN + [
        Intent("file_op", [("move",), ("copy",), ("rename",), ("delete",), ("remove",), ("trash",)],
               fileops.file_op, exact=True),
        Intent("create_file", [("create",), ("make", "file"), ("new", "file")], files.create_file,
               exact=True),
        Intent("media_next", [("next", "track"), ("next", "song"), ("skip",)], media.next_track, exact=True),
        Intent("mute", [("mute",), ("unmute",)], media.mute, exact=True),
        Intent("volume", [("louder",), ("quieter",), ("volume",)], media.volume, exact=True),
        Intent("media_prev", [("previous",), ("last", "track"), ("last", "song")], media.prev_track, exact=True),
        Intent("media_pause", [("pause",), ("resume",), ("play", "music"), ("stop", "music"), ("unpause",)],
               media.play_pause, exact=True),
        Intent("timer_cancel", [("cancel", "timer"), ("stop", "timer")], extras.cancel_timer, exact=True),
        Intent("timer_left", [("how", "much", "left"), ("how", "long", "left"), ("time", "left")],
               extras.timer_left, exact=True),
        Intent("timer", [("timer",)], extras.set_timer, exact=True),
        Intent("coin", [("coin",), ("heads", "tails")], extras.coin, exact=True),
        Intent("dice", [("dice",), ("die",)], extras.dice, exact=True),
        Intent("random", [("random",)], extras.random_number, exact=True),
        Intent("abilities", [("what", "can", "you", "do"), ("help",)], extras.abilities, exact=True),
        Intent("close_app", [(v,) for v in CLOSE_EN], apps.close_app, exact=True),
        Intent("open_site", [("site",), ("website",)], web.open_site, exact=True),
        Intent("search", [("google",), ("search",), ("look", "up")], search.web_search, exact=True),
        Intent("open_last_file", [(v, w) for v in OPEN_EN for w in ("it", "last")],
               folders.open_last_file, exact=True),
        Intent("open_file", [("open", "file"), ("open", "dot"), ("find", "file")], fileops.open_file,
               exact=True),
        Intent("open_folder", [(v, w) for v in OPEN_EN for w in
                               ("downloads", "documents", "desktop", "drive", "folder",
                                "pictures", "music", "videos")], folders.open_folder, exact=True),
        Intent("open_browser", [(v, "browser") for v in OPEN_EN] + [("browser",)], _browser, exact=True),
        Intent("time", [("what", "time"), ("time",)], _time, exact=True),
        Intent("date", [("what", "day"), ("what", "date"), ("date",), ("today",)], _date, exact=True),
        Intent("open_app", [(v,) for v in OPEN_EN], apps.open_app, exact=True),
        Intent("greeting", [("hello",), ("hi",), ("hey",), ("good", "morning"),
                            ("good", "evening"), ("good", "afternoon")], _greeting,
               exact=True),
    ],
}


def register(intent: Intent, lang: str = "ru", first: bool = False) -> None:
    """Добавить намерение (для команд из других модулей)."""
    lst = INTENTS[lang]
    lst.insert(0, intent) if first else lst.append(intent)


def detect(text: str, lang: str = "ru") -> tuple[Intent | None, str]:
    clean = normalize(text, lang)
    words = clean.split()
    for intent in INTENTS.get(lang, []):
        if intent.matches(words):
            return intent, clean
    return None, clean


def _run(intent: Intent, text: str, lang: str, alt_texts: list[str]) -> Reply:
    _trace["intent"] = intent.name
    try:
        result = intent.handler(text, lang, alt_texts)
        text_out, speech = result if isinstance(result, tuple) else (result, None)
        # «+» — метка ударения для Silero: в речь идёт, на экран нет.
        if speech is None and "+" in text_out:
            speech = text_out
        return Reply(text_out.replace("+", ""), lang, speech)
    except Exception as exc:  # команда не должна ронять помощника
        return _error_reply(exc, lang)


# Что выбрал разбор для последней команды — для диагностического лога.
_trace: dict[str, str] = {}


def respond(text: str, alt: dict[str, str] | None = None, source: str = "голос") -> Reply:
    import time
    _trace.clear()
    _trace["intent"] = "?"
    start = time.perf_counter()
    reply = _finish(_respond(text, alt))
    diaglog.command(text, alt, _trace.get("intent", "?"), reply.lang, reply.text,
                    time.perf_counter() - start, source)
    return reply


def _respond(text: str, alt: dict[str, str] | None = None) -> Reply:
    alt = alt or {}
    pending = CONTEXT.pending
    if pending is not None:
        CONTEXT.pending = None
        if pending.free is not None:
            try:
                answer = pending.free(normalize(text, "ru"))
            except Exception as exc:
                return _error_reply(exc, pending.lang)
            if answer is not None:
                _trace["intent"] = "ответ на вопрос"
                shown, speech = answer if isinstance(answer, tuple) else (answer, None)
                return Reply(shown, pending.lang, speech)
        for raw, lang in ((text, "ru"), (alt.get("en", ""), "en")):
            choice = pending.match(normalize(raw, lang)) if raw else None
            if choice is not None:
                _trace["intent"] = "ответ на вопрос"
                try:
                    result = choice.handler()
                    if not result and pending.free is not None:
                        result = say("op_cancelled", pending.lang)
                    return Reply(result, pending.lang)
                except Exception as exc:
                    return _error_reply(exc, pending.lang)
        # не ответ на вопрос — считаем новой командой
    # свои команды из config.json важнее встроенных
    own = custom.find(text) or (custom.find(alt["en"]) if alt.get("en") else None)
    if own is not None:
        _trace["intent"] = "своя команда: " + own["phrases"][0]
        return Reply(custom.run(own, "ru"), "ru")

    names = normalize(alt["names"], "en") if alt.get("names") else ""
    en_text = normalize(alt["en"], "en") if alt.get("en") else ""

    intent, clean = detect(text, "ru")
    if intent is not None:
        return _run(intent, clean, "ru", [t for t in (names, en_text) if t])

    if en_text:
        en_intent, _ = detect(en_text, "en")
        if en_intent is not None:
            return _run(en_intent, en_text, "en", [names] if names else [])

    # Последний шанс: «как сварить борщ», «сколько лет пушкину» — ищем в интернете.
    clean = normalize(text, "ru")
    if search.is_question(clean):
        return _run(Intent("question", [], search.ask_web), clean, "ru", [])

    _trace["intent"] = "не понял"
    return Reply(say("unknown", "ru"), "ru")


def _error_reply(exc: Exception, lang: str) -> Reply:
    """Ошибка: подробности — в логе и на экране, голосом — коротко, без текста исключения."""
    import logging
    logging.getLogger(__name__).exception("команда упала")
    diaglog.error(f"команда {_trace.get('intent', '?')} упала: {exc!r}", exc)
    spoken = say("error_short", lang)
    return Reply(f"{spoken} ({exc})", lang, spoken)


def _finish(reply: Reply) -> Reply:
    reply.expects_answer = CONTEXT.pending is not None
    return reply


def set_notifier(fn: Callable[[Reply], None]) -> None:
    """main.py: как сообщить о событии без команды (таймер сработал).

    fn получает Reply и должна его показать и озвучить.
    """
    def notify(text: str, lang: str, speech: str | None = None) -> None:
        fn(Reply(text.replace("+", ""), lang, speech or (text if "+" in text else None)))
    extras.set_notify(notify)


def handle(text: str, alt: dict[str, str] | None = None) -> str:
    """Только текст ответа (язык смотри в respond)."""
    return respond(text, alt).text
