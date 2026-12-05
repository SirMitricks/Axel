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


def test_every_reply_has_three_variants_in_both_languages():
    assert PHRASES["ru"].keys() == PHRASES["en"].keys()
    assert all(len(v) >= 3 for lang in PHRASES.values() for v in lang.values())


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


def test_russian_wins_and_answers_in_russian():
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
    assert reply.lang == lang and reply.text in PHRASES[lang]["greeting"]


def test_hi_does_not_match_him():
    found, _ = detect("the push to see him", "en")
    assert found is None


def test_reply_speech_for_time():
    reply = respond("который час")
    assert reply.speech and not any(ch.isdigit() for ch in reply.speech)
    assert reply.to_speak == reply.speech
