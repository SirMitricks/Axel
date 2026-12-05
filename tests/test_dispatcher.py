import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands.phrases import PHRASES  # noqa: E402
from core.dispatcher import detect, handle, normalize  # noqa: E402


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
    assert handle("аксель спой песню") in PHRASES["unknown"]


def test_every_reply_has_three_variants():
    assert all(len(v) >= 3 for v in PHRASES.values())
