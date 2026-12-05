import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from main import is_stop_command  # noqa: E402


def test_stop_words():
    for t in ["стоп", "хватит", "выход", "выключись", "аксель стоп", "пока", "до свидания"]:
        assert is_stop_command(t), t


def test_misheard_stop():
    for t in ["столова", "сто", "стол", "стопе"]:
        assert is_stop_command(t), t


def test_not_stop():
    for t in ["который час", "открой стим", "поставь сто процентов громкости", "",
              "подожди пока скачается"]:
        assert not is_stop_command(t), t


def test_english_stop():
    from main import is_stop
    assert is_stop("что-то", {"en": "stop"})
    assert not is_stop("который час", {"en": "what time is it"})


def test_english_bye():
    from main import is_stop
    assert is_stop("бай", {"en": "bye"})
