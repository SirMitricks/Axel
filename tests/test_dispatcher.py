import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands.phrases import PHRASES  # noqa: E402
from core.dispatcher import detect, handle, normalize, respond  # noqa: E402


def test_normalize():
    assert normalize("Аксель, который час? Пожалуйста!") == "который час"


@pytest.mark.parametrize("phrase,intent", [
    ("аксель который час", "time"),
    ("сколько сейчас времени", "time"),
    ("скажи время", "time"),
    ("какое сегодня число", "date"),
    ("какой сегодня день", "date"),
    ("назови дату", "date"),
    ("открой браузер", "open_browser"),
    ("запусти браузер", "open_browser"),
    ("открой телеграм", "open_app"),
    ("запусти стим", "open_app"),
    ("включи дискорд", "open_app"),
    ("закрой телеграм", "close_app"),
    ("заверши стим", "close_app"),
])
def test_detect(phrase, intent):
    found, _ = detect(phrase)
    assert found is not None and found.name == intent


def test_unknown():
    assert handle("аксель спой песню") in PHRASES["ru"]["unknown"]


def test_every_reply_has_four_variants_in_both_languages():
    assert PHRASES["ru"].keys() == PHRASES["en"].keys()
    assert all(len(v) >= 4 for lang in PHRASES.values() for v in lang.values())


def test_part_of_day():
    from commands.phrases import part_of_day
    assert [part_of_day(h) for h in (7, 13, 20, 2)] == ["morning", "day", "evening", "night"]


def test_late_comment_only_at_night():
    from datetime import datetime
    from commands import info
    night, _ = info.time_reply_live(datetime(2026, 12, 5, 2, 10))
    evening, _ = info.time_reply_live(datetime(2026, 12, 5, 20, 10))
    assert any(c in night for c in PHRASES["ru"]["late_comment"])
    assert not any(c in evening for c in PHRASES["ru"]["late_comment"])


def test_stress_mark_goes_to_speech_only(monkeypatch):
    from core import dispatcher
    from core.dispatcher import Intent, _run
    reply = _run(Intent("x", [], lambda *a: "Открыл з+амок"), "", "ru", [])
    assert reply.text == "Открыл замок" and reply.to_speak == "Открыл з+амок"


@pytest.mark.parametrize("phrase,intent", [
    ("axel what time is it", "time"),
    ("what day is it today", "date"),
    ("open browser", "open_browser"),
    ("open steam", "open_app"),
    ("launch discord", "open_app"),
    ("close telegram", "close_app"),
    ("open site youtube", "open_site"),
])
def test_detect_en(phrase, intent):
    found, _ = detect(phrase, "en")
    assert found is not None and found.name == intent


def test_site_ru():
    found, _ = detect("открой сайт ютуб")
    assert found.name == "open_site"


def test_russian_wins_and_answers_in_russian(monkeypatch):
    # фиксируем дневное время: ночью к ответу добавляется «Ночь на дворе…»
    from datetime import datetime
    from commands import info
    real = info.time_reply_live
    monkeypatch.setattr(info, "time_reply_live",
                        lambda now=None, lang="ru": real(datetime(2026, 12, 5, 14, 30), lang))
    reply = respond("который час", {"en": "what time is it"})
    assert reply.lang == "ru" and reply.text.endswith(("минута", "минуты", "минут", "часа", "час", "часов"))


def test_english_used_when_russian_has_no_intent():
    reply = respond("вот тайм из ит", {"en": "axel what time is it"})
    assert reply.lang == "en" and ("AM" in reply.text or "PM" in reply.text)


def test_unknown_when_nothing_matches():
    reply = respond("спой песню", {"en": "sing a song"})
    assert reply.lang == "ru" and reply.text in PHRASES["ru"]["unknown"]


def test_app_name_taken_from_english(monkeypatch):
    from commands import apps
    launched = []
    monkeypatch.setattr(apps, "_launch", lambda app: launched.append(app["process"]) or True)
    reply = respond("запусти ди скоп", {"en": "launch discord"})
    assert launched == ["Discord.exe"] and reply.lang == "ru"


def test_english_command_answers_in_english(monkeypatch):
    from commands import apps
    monkeypatch.setattr(apps, "_launch", lambda app: True)
    reply = respond("опен стиль", {"en": "open steam"})
    assert reply.lang == "en" and "Steam" in reply.text


def test_names_model_used_before_free_english(monkeypatch):
    from commands import apps
    launched = []
    monkeypatch.setattr(apps, "_launch", lambda app: launched.append(app["process"]) or True)
    reply = respond("запусти стенок", {"names": "steam", "en": "the push to see him"})
    assert launched == ["steam.exe"] and reply.lang == "ru"


def test_open_app_falls_back_to_site(monkeypatch):
    from commands import web
    opened = []
    monkeypatch.setattr(web.webbrowser, "open", lambda url, **kw: opened.append(url))
    reply = respond("включи ютуб")
    assert opened == ["https://www.youtube.com"]
    assert reply.text in [p.format(title="YouTube") for p in PHRASES["ru"]["open_site"]]


@pytest.mark.parametrize("ru,en,lang", [
    ("привет", "", "ru"),
    ("здравствуй аксель", "", "ru"),
    ("хеллоу", "hello axel", "en"),
    ("хай", "hi", "en"),
])
def test_greeting(ru, en, lang):
    reply = respond(ru, {"en": en})
    all_greetings = [p for k, v in PHRASES[lang].items() if k.startswith("greeting_") for p in v]
    assert reply.lang == lang and reply.text in all_greetings


def test_hi_does_not_match_him():
    found, _ = detect("the push to see him", "en")
    assert found is None


def test_reply_speech_for_time():
    reply = respond("который час")
    assert reply.speech and not any(ch.isdigit() for ch in reply.speech)
    assert reply.to_speak == reply.speech


def test_no_immediate_repeats():
    from commands.phrases import say
    seq = [say("open_browser") for _ in range(30)]
    assert all(seq[i] not in seq[max(0, i - 2):i] for i in range(1, len(seq)))


def test_program_still_wins_without_word_site(monkeypatch):
    from commands import apps
    launched = []
    monkeypatch.setattr(apps, "_launch", lambda app: launched.append(app["process"]) or True)
    respond("открой стим")
    assert launched == ["steam.exe"]
