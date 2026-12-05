import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import media, search  # noqa: E402
from core.dispatcher import detect, respond  # noqa: E402


@pytest.fixture
def keys(monkeypatch):
    pressed = []
    monkeypatch.setattr(media, "press", lambda vk: pressed.append(vk))
    return pressed


@pytest.mark.parametrize("phrase,vk", [
    ("пауза", media.VK_MEDIA_PLAY_PAUSE), ("поставь на паузу", media.VK_MEDIA_PLAY_PAUSE),
    ("останови музыку", media.VK_MEDIA_PLAY_PAUSE), ("продолжи", media.VK_MEDIA_PLAY_PAUSE),
    ("играй", media.VK_MEDIA_PLAY_PAUSE), ("включи музыку", media.VK_MEDIA_PLAY_PAUSE),
    ("следующий трек", media.VK_MEDIA_NEXT_TRACK), ("следующая песня", media.VK_MEDIA_NEXT_TRACK),
    ("переключи трек", media.VK_MEDIA_NEXT_TRACK), ("предыдущий трек", media.VK_MEDIA_PREV_TRACK),
    ("верни прошлый трек", media.VK_MEDIA_PREV_TRACK),
])
def test_media_ru(keys, phrase, vk):
    respond(phrase)
    assert keys == [vk]


def test_media_en(keys):
    respond("нэкст", {"en": "next track"})
    respond("пос", {"en": "pause"})
    assert keys == [media.VK_MEDIA_NEXT_TRACK, media.VK_MEDIA_PLAY_PAUSE]


@pytest.mark.parametrize("phrase,engine,query", [
    ("загугли рецепт пиццы", "google", "рецепт пиццы"),
    ("аксель погугли погоду в калининграде", "google", "погоду в калининграде"),
    ("найди в интернете как сварить борщ", "google", "как сварить борщ"),
    ("аксель узнай почему небо голубое", "google", "почему небо голубое"),
    ("найди на ютубе лофи хип хоп", "youtube", "лофи хип хоп"),
    ("найди лофи на ютубе", "youtube", "лофи"),
    ("поищи в яндексе курс доллара", "yandex", "курс доллара"),
    ("google python tutorial", "google", "python tutorial"),
    ("search youtube for cats", "youtube", "cats"),
])
def test_parse(phrase, engine, query):
    assert search.parse(phrase) == (engine, query)


def test_search_opens_browser(monkeypatch):
    urls = []
    monkeypatch.setattr(search.webbrowser, "open", lambda url, **kw: urls.append(url))
    respond("загугли рецепт пиццы")
    assert urls == ["https://www.google.com/search?q=%D1%80%D0%B5%D1%86%D0%B5%D0%BF%D1%82+%D0%BF%D0%B8%D1%86%D1%86%D1%8B"]


@pytest.mark.parametrize("phrase,intent", [
    ("найди файл отчет", "find_file"), ("найди отчет", "open_file"), ("найди почему небо голубое", "search"),
    ("узнай курс доллара", "search"), ("почему небо голубое", "question"),
    ("что такое квазар", "question"), ("громче", "volume"), ("сделай потише", "volume"),
    ("выключи звук", "mute"), ("включи звук", "mute"), ("выключи музыку", "media_pause"),
    ("какое сегодня число", "date"), ("сколько времени", "time"), ("загугли как поставить на паузу", "search"),
    ("найди на ютубе музыку", "search"), ("открой сайт ютуб", "open_site"),
])
def test_intent_priority(phrase, intent):
    assert detect(phrase)[0].name == intent


def test_open_site_google_en_is_site():
    assert detect("open site google", "en")[0].name == "open_site"


def test_empty_query_asks():
    reply = respond("загугли")
    assert "?" in reply.text or "найти" in reply.text


@pytest.mark.parametrize("phrase,key,count", [
    ("громче", media.VK_VOLUME_UP, 5), ("сделай потише", media.VK_VOLUME_DOWN, 5),
    ("намного громче", media.VK_VOLUME_UP, 10), ("громче на двадцать", media.VK_VOLUME_UP, 10),
    ("тише на 30", media.VK_VOLUME_DOWN, 15), ("громкость на максимум", media.VK_VOLUME_UP, 50),
    ("выключи звук", media.VK_VOLUME_MUTE, 1), ("включи звук", media.VK_VOLUME_MUTE, 1),
])
def test_volume(keys, phrase, key, count):
    respond(phrase)
    assert keys == [key] * count


def test_mute_wording(keys):
    assert respond("включи звук").text in media.say.__globals__["PHRASES"]["ru"]["volume_unmute"]
    assert respond("выключи звук").text in media.say.__globals__["PHRASES"]["ru"]["volume_mute"]


@pytest.fixture
def opened(monkeypatch):
    urls = []
    monkeypatch.setattr(search.webbrowser, "open", lambda url, **kw: urls.append(url))
    return urls


@pytest.mark.parametrize("phrase", [
    "почему небо голубое", "аксель почему небо голубое", "как сварить борщ",
    "сколько лет пушкину", "где находится эверест", "что такое квазар",
])
def test_bare_question_searches(opened, phrase):
    respond(phrase)
    assert len(opened) == 1 and opened[0].startswith("https://www.google.com/search?q=")


@pytest.mark.parametrize("phrase", ["как дела", "как тебя зовут", "кто ты", "абракадабра"])
def test_not_a_web_question(opened, phrase):
    respond(phrase)
    assert opened == []
