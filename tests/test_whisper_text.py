"""Whisper отдаёт нормальный текст: заглавные, пунктуацию, латиницу и цифры.
Проверяем, что команды понимают такой текст без подгонки под ошибки Vosk."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import apps, drives, extras, files, fileops, folders, web  # noqa: E402
from core import context, dispatcher  # noqa: E402
from core.dispatcher import detect, normalize, respond  # noqa: E402


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    desk, down, flash = tmp_path / "Desktop", tmp_path / "Downloads", tmp_path / "E"
    for d in (desk, down, flash):
        d.mkdir()
    places = {"desktop": desk, "downloads": down}
    monkeypatch.setattr(folders, "known_folder", lambda key: places.get(key, tmp_path / key))
    ctx = context.Context(log_path=tmp_path / "log.jsonl")
    for mod in (folders, files, fileops, dispatcher):
        monkeypatch.setattr(mod, "CONTEXT", ctx)
    monkeypatch.setattr(drives, "removable_drives", lambda: [drives.Drive("E", "", True)])
    monkeypatch.setattr(drives.Drive, "path", property(lambda d: tmp_path / d.letter))
    opened, launched, urls = [], [], []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p))
    monkeypatch.setattr(apps, "_launch", lambda app: launched.append(app["process"]) or True)
    monkeypatch.setattr(web.webbrowser, "open", lambda url, **kw: urls.append(url))
    return {"desk": desk, "flash": flash, "opened": opened, "launched": launched, "urls": urls}


def test_normalize_keeps_file_extension():
    assert normalize("Аксель, открой файл README.md!") == "открой файл readme.md"


@pytest.mark.parametrize("phrase,process", [
    ("Аксель, открой Steam.", "steam.exe"), ("Запусти VS Code", "Code.exe"),
    ("Открой Discord", "Discord.exe"), ("Запусти Telegram, пожалуйста", "Telegram.exe"),
    ("Открой Claude Code", "claude.exe"), ("Запусти VPNUS", "vpnus.exe"),
])
def test_latin_app_names(env, phrase, process):
    respond(phrase)
    assert env["launched"] == [process]


def test_drive_n(env, monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda self: True)
    respond("Открой диск N.")
    assert env["opened"] == [Path("N:\\")] and env["launched"] == []


def test_site_github(env):
    respond("Открой сайт GitHub")
    assert env["urls"] == ["https://github.com"]


def test_readme(env):
    (env["desk"] / "README.md").write_text("x")
    respond("Открой файл readme.md")
    assert [p.name for p in env["opened"]] == ["README.md"]


def test_move_backend_to_flash(env):
    (env["desk"] / "backend").mkdir()
    reply = respond("Перенеси папку backend с рабочего стола на флешку.")
    assert reply.expects_answer
    respond("Да.")
    assert (env["flash"] / "backend").is_dir()


def test_create_word_with_quoted_name(env):
    respond("Создай документ Word на рабочем столе с названием «Курсовая работа».")
    assert (env["desk"] / "Курсовая работа.docx").exists()


def test_digits(monkeypatch):
    class T:
        def __init__(self, s, fn):
            T.seconds, self.daemon = s, False

        def start(self):
            pass

        def cancel(self):
            pass
    monkeypatch.setattr(extras.threading, "Timer", T)
    respond("Поставь таймер на 10 минут.")
    assert T.seconds == 600
    respond("Отмени таймер")
    for _ in range(10):
        n = int("".join(c for c in respond("Случайное число от 1 до 5").text if c.isdigit()))
        assert 1 <= n <= 5


def test_time_question():
    assert detect("Который час?")[0].name == "time"


@pytest.mark.parametrize("wake", ["Аксель", "Axel", "Аксел", "Акcель", "аксель,", "AXEL"])
def test_wake_word_spellings_are_stripped(wake):
    assert normalize(f"{wake} открой steam") == "открой steam"


# ---- Yandex SpeechKit пишет всё кириллицей ----

@pytest.mark.parametrize("phrase,process", [
    ("запусти стим", "steam.exe"), ("открой дискорда", "Discord.exe"),
    ("запусти вижуал студио код", "Code.exe"), ("открой клауд", "claude.exe"),
    ("запусти телеграм", "Telegram.exe"),
])
def test_cyrillic_app_names(env, phrase, process):
    respond(phrase)
    assert env["launched"] == [process]


def test_cyrillic_site(env):
    respond("открой сайт джитхаб")
    assert env["urls"] == ["https://github.com"]


def test_cyrillic_file_and_folder(env):
    (env["desk"] / "README.md").write_text("x")
    (env["desk"] / "backend").mkdir()
    respond("открой ридми точка эмди")
    reply = respond("перенеси папку бэкенд на флешку")
    assert reply.expects_answer and "backend" in reply.text
    assert [p.name for p in env["opened"]] == ["README.md"]


def test_unknown_cyrillic_app_stays_unknown(env):
    respond("запусти фотошоп")
    assert env["launched"] == []
