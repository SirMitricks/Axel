import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import files, folders  # noqa: E402
from core import context  # noqa: E402
from core.dispatcher import detect, respond  # noqa: E402


@pytest.fixture(autouse=True)
def fake_env(tmp_path, monkeypatch):
    """Подменяем рабочий стол, загрузки и память, чтобы не трогать реальную систему."""
    desk, down = tmp_path / "Desktop", tmp_path / "Downloads"
    desk.mkdir(), down.mkdir()
    places = {"desktop": desk, "downloads": down}
    monkeypatch.setattr(folders, "known_folder", lambda key: places.get(key, tmp_path / key))
    ctx = context.Context(log_path=tmp_path / "logs" / "actions.jsonl")
    monkeypatch.setattr(folders, "CONTEXT", ctx)
    monkeypatch.setattr(files, "CONTEXT", ctx)
    opened = []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p))
    return {"desk": desk, "down": down, "ctx": ctx, "opened": opened, "tmp": tmp_path}


@pytest.mark.parametrize("phrase,ext", [
    ("создай документ ворд", ".docx"),
    ("создай документ", ".docx"),
    ("создай таблицу эксель", ".xlsx"),
    ("создай презентацию", ".pptx"),
    ("создай текстовый файл", ".txt"),
    ("create a word document", ".docx"),
    ("create an excel spreadsheet", ".xlsx"),
])
def test_type(phrase, ext):
    assert files.detect_type(phrase).ext == ext


def test_default_on_desktop_with_windows_name(fake_env):
    respond("аксель создай документ ворд")
    respond("создай документ ворд")
    names = sorted(p.name for p in fake_env["desk"].iterdir())
    assert names == ["Новый документ Microsoft Word (2).docx", "Новый документ Microsoft Word.docx"]


def test_templates_are_real_office_files(fake_env):
    import zipfile
    for phrase in ("создай документ ворд", "создай таблицу эксель", "создай презентацию"):
        respond(phrase)
    for p in fake_env["desk"].iterdir():
        assert zipfile.is_zipfile(p), p


def test_name_and_drive():
    text = "создай документ ворд на диске эн с названием курсовая работа"
    assert files.extract_name(text) == "Курсовая работа"
    assert files.extract_drive(text) == Path("N:\\")
    text2 = "создай документ ворд с названием курсовая работа на диске эн"
    assert files.extract_name(text2) == "Курсовая работа"
    assert files.extract_drive(text2) == Path("N:\\")


def test_name_does_not_pick_folder(fake_env):
    respond("создай текстовый файл с названием загрузки")
    assert (fake_env["desk"] / "Загрузки.txt").exists()


def test_open_downloads_then_create_here(fake_env):
    respond("аксель открой загрузки")
    assert fake_env["opened"] == [fake_env["down"]]
    respond("создай в этой папке документ ворд")
    assert (fake_env["down"] / "Новый документ Microsoft Word.docx").exists()
    respond("создай сюда таблицу с названием бюджет")
    assert (fake_env["down"] / "Бюджет.xlsx").exists()


def test_open_it_opens_last_file(fake_env):
    respond("создай презентацию с названием доклад")
    respond("открой её")
    assert fake_env["opened"] == [fake_env["desk"] / "Доклад.pptx"]


def test_without_context_here_means_desktop(fake_env):
    respond("создай в этой папке текстовый файл")
    assert (fake_env["desk"] / "Новый текстовый документ.txt").exists()


def test_log_written_and_restored(fake_env):
    respond("открой загрузки")
    respond("создай документ ворд")
    log = fake_env["ctx"].log_path
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2
    restored = context.Context(log_path=log)
    restored.load()
    assert restored.last_file.name == "Новый документ Microsoft Word.docx"
    assert restored.last_folder == fake_env["desk"]  # без «здесь» файл идёт на рабочий стол


def test_subfolder(fake_env):
    (fake_env["desk"] / "Курсовые").mkdir()
    respond("открой папку курсовые")
    assert fake_env["opened"] == [fake_env["desk"] / "Курсовые"]
    respond("создай в этой папке документ")
    assert (fake_env["desk"] / "Курсовые" / "Новый документ Microsoft Word.docx").exists()


@pytest.mark.parametrize("phrase,intent", [
    ("открой загрузки", "open_folder"),
    ("открой рабочий стол", "open_folder"),
    ("открой диск эн", "open_drive"),
    ("включи дискорд", "open_app"),
    ("создай документ ворд", "create_file"),
    ("open downloads", "open_folder"),
])
def test_intents(phrase, intent):
    lang = "en" if phrase.isascii() else "ru"
    assert detect(phrase, lang)[0].name == intent


def test_yandex_music_is_site_not_folder(fake_env, monkeypatch):
    from commands import web
    opened = []
    monkeypatch.setattr(web.webbrowser, "open", lambda url, **kw: opened.append(url))
    respond("открой яндекс музыку")
    assert opened == ["https://music.yandex.ru"] and fake_env["opened"] == []


def test_named_file_exists_asks_and_replaces(fake_env, monkeypatch):
    from core import dispatcher
    monkeypatch.setattr(dispatcher, "CONTEXT", fake_env["ctx"])
    target = fake_env["desk"] / "Бюджет.txt"
    target.write_text("старое", encoding="utf-8")
    reply = respond("создай текстовый файл с названием бюджет")
    assert reply.expects_answer and "Бюджет.txt" in reply.text
    reply = respond("да")
    assert not reply.expects_answer
    assert target.read_text(encoding="utf-8") == ""
    assert not (fake_env["desk"] / "Бюджет (2).txt").exists()


def test_named_file_exists_asks_and_keeps(fake_env, monkeypatch):
    from core import dispatcher
    monkeypatch.setattr(dispatcher, "CONTEXT", fake_env["ctx"])
    target = fake_env["desk"] / "Бюджет.txt"
    target.write_text("старое", encoding="utf-8")
    respond("создай текстовый файл с названием бюджет")
    respond("нет, оставь")
    assert target.read_text(encoding="utf-8") == "старое"


def test_other_command_cancels_question(fake_env, monkeypatch):
    from core import dispatcher
    monkeypatch.setattr(dispatcher, "CONTEXT", fake_env["ctx"])
    (fake_env["desk"] / "Бюджет.txt").write_text("старое", encoding="utf-8")
    respond("создай текстовый файл с названием бюджет")
    reply = respond("который час")
    assert fake_env["ctx"].pending is None and not reply.expects_answer
    assert (fake_env["desk"] / "Бюджет.txt").read_text(encoding="utf-8") == "старое"


def test_english_yes(fake_env, monkeypatch):
    from core import dispatcher
    monkeypatch.setattr(dispatcher, "CONTEXT", fake_env["ctx"])
    target = fake_env["desk"] / "Plan.txt"
    target.write_text("old", encoding="utf-8")
    respond("создай текстовый файл с названием plan")
    respond("ес", {"en": "yes"})
    assert target.read_text(encoding="utf-8") == ""


@pytest.mark.parametrize("phrase,letter", [
    ("открой диск эн", "N"), ("открой диск н", "N"), ("открой диск це", "C"), ("открой диск цэ", "C"),
    ("открой диск си", "C"), ("открыть диска эн", "N"), ("покажи диск эн", "N"),
])
def test_open_drive_letters(fake_env, monkeypatch, phrase, letter):
    monkeypatch.setattr(Path, "exists", lambda self: True)
    reply = respond(phrase)
    assert fake_env["opened"] == [Path(f"{letter}:\\")], reply.text


def test_open_drive_without_letter_asks(fake_env, monkeypatch):
    from commands import drives
    from core import dispatcher
    monkeypatch.setattr(dispatcher, "CONTEXT", fake_env["ctx"])
    monkeypatch.setattr(drives, "list_drives", lambda: [drives.Drive("C", "", False), drives.Drive("N", "Data", False)])
    reply = respond("открой диск")
    assert reply.expects_answer and "C" in reply.text and "N" in reply.text
    respond("эн")
    assert fake_env["opened"] == [Path("N:\\")]


def test_discord_is_not_a_drive():
    assert detect("открой дискорд")[0].name == "open_app"
