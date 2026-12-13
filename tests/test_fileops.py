import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import drives, fileops, files, folders  # noqa: E402
from core import context, dispatcher  # noqa: E402
from core.dispatcher import respond  # noqa: E402


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    desk, down, flash, flash2 = (tmp_path / n for n in ("Desktop", "Downloads", "E", "F"))
    for d in (desk, down, flash, flash2):
        d.mkdir()
    places = {"desktop": desk, "downloads": down}
    monkeypatch.setattr(folders, "known_folder", lambda key: places.get(key, tmp_path / key))
    ctx = context.Context(log_path=tmp_path / "log.jsonl")
    for mod in (folders, files, fileops, dispatcher):
        monkeypatch.setattr(mod, "CONTEXT", ctx)
    # одна флешка E по умолчанию
    flashes = [drives.Drive("E", "KINGSTON", True)]
    monkeypatch.setattr(drives, "removable_drives", lambda: flashes)
    monkeypatch.setattr(drives.Drive, "path", property(lambda d: tmp_path / d.letter))
    recycled = []

    def fake_recycle(p):
        recycled.append(p.name)
        import shutil
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    monkeypatch.setattr(fileops, "_recycle", fake_recycle)
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: None)
    return {"desk": desk, "down": down, "flash": flash, "flash2": flash2, "ctx": ctx,
            "flashes": flashes, "recycled": recycled}


def test_move_folder_to_flash_with_confirmation(env):
    (env["desk"] / "Курсовая работа").mkdir()
    (env["desk"] / "Курсовая работа" / "глава1.docx").write_text("x")
    reply = respond("аксель перенеси папку курсовая с рабочего стола на флешку")
    assert reply.expects_answer
    assert "Курсовая работа" in reply.text and "флешк" in reply.text
    assert (env["desk"] / "Курсовая работа").exists()  # пока не подтвердили — ничего не трогаем
    reply = respond("да")
    assert (env["flash"] / "Курсовая работа" / "глава1.docx").exists()
    assert not (env["desk"] / "Курсовая работа").exists()


def test_cancel_move(env):
    (env["desk"] / "Отчет.txt").write_text("x")
    respond("перенеси файл отчет на флешку")
    respond("нет")
    assert (env["desk"] / "Отчет.txt").exists() and not (env["flash"] / "Отчет.txt").exists()


def test_copy_keeps_original(env):
    (env["down"] / "Бюджет.xlsx").write_text("x")
    respond("скопируй файл бюджет из загрузок на рабочий стол")
    respond("да")
    assert (env["down"] / "Бюджет.xlsx").exists() and (env["desk"] / "Бюджет.xlsx").exists()


def test_several_matches_asks_which(env):
    (env["desk"] / "Курсовая работа.docx").write_text("1")
    (env["desk"] / "Курсовая старая.docx").write_text("2")
    reply = respond("перенеси курсовую на флешку")
    assert reply.expects_answer and "Курсовая работа.docx" in reply.text and "Курсовая старая.docx" in reply.text
    reply = respond("вторую")
    assert reply.expects_answer and "Курсовая старая.docx" in reply.text
    respond("да")
    assert (env["flash"] / "Курсовая старая.docx").exists()
    assert (env["desk"] / "Курсовая работа.docx").exists()


def test_several_flash_drives_asks_which(env):
    env["flashes"].append(drives.Drive("F", "", True))
    (env["desk"] / "Отчет.txt").write_text("x")
    reply = respond("перенеси отчет на флешку")
    assert reply.expects_answer and "E" in reply.text and "F" in reply.text
    reply = respond("эф")
    assert reply.expects_answer
    respond("да")
    assert (env["flash2"] / "Отчет.txt").exists()


def test_no_flash(env):
    env["flashes"].clear()
    (env["desk"] / "Отчет.txt").write_text("x")
    reply = respond("перенеси отчет на флешку")
    assert not reply.expects_answer and (env["desk"] / "Отчет.txt").exists()


@pytest.mark.parametrize("answer,expected", [
    ("заменить", {"Отчет.txt": "новый"}),
    ("оставь оба", {"Отчет.txt": "старый", "Отчет (2).txt": "новый"}),
    ("отмена", {"Отчет.txt": "старый"}),
])
def test_clash_asks_what_to_do(env, answer, expected):
    (env["desk"] / "Отчет.txt").write_text("новый", encoding="utf-8")
    (env["flash"] / "Отчет.txt").write_text("старый", encoding="utf-8")
    respond("перенеси отчет на флешку")
    reply = respond("да")
    assert reply.expects_answer and "Отчет.txt" in reply.text
    respond(answer)
    got = {p.name: p.read_text(encoding="utf-8") for p in env["flash"].iterdir()}
    assert got == expected


def test_rename(env):
    (env["desk"] / "Курсовая.docx").write_text("x")
    reply = respond("переименуй файл курсовая в диплом")
    assert "Диплом" in reply.text
    respond("да")
    assert (env["desk"] / "Диплом.docx").exists() and not (env["desk"] / "Курсовая.docx").exists()


def test_delete_goes_to_recycle_bin_after_yes(env):
    (env["desk"] / "Telegram.lnk").write_text("x")
    reply = respond("удали ярлык телеграм с рабочего стола")
    assert "корзин" in reply.text and env["recycled"] == []
    respond("да")
    assert env["recycled"] == ["Telegram.lnk"]


def test_move_here_uses_context(env):
    (env["desk"] / "Фото.jpg").write_text("x")
    respond("открой загрузки")
    respond("перенеси фото с рабочего стола сюда")
    respond("да")
    assert (env["down"] / "Фото.jpg").exists()


def test_not_found(env):
    reply = respond("перенеси файл несуществующий на флешку")
    assert not reply.expects_answer


def test_english_move(env):
    (env["desk"] / "Coursework").mkdir()
    reply = respond("муф", {"en": "move folder coursework from desktop to flash drive"})
    assert reply.lang == "en" and reply.expects_answer
    respond("ес", {"en": "yes"})
    assert (env["flash"] / "Coursework").is_dir()


@pytest.mark.parametrize("phrase", [
    "переименуй файл тест в проверка",
    "перемены тест в проверка",
    "переименован и файл тест в проверка",
    "переменной файл тест в проверку",
])
def test_rename_as_vosk_hears_it(env, phrase):
    (env["desk"] / "Тест.docx").write_text("x")
    reply = respond(phrase)
    assert reply.expects_answer, reply.text
    respond("да")
    assert not (env["desk"] / "Тест.docx").exists()
    assert any(p.name.startswith("Проверк") for p in env["desk"].iterdir())


@pytest.mark.parametrize("phrase", [
    "скопируй файл тест на флэшку", "скопировать файл тест на флажка", "скопируй тест на флешку",
])
def test_flash_spellings(env, phrase):
    (env["desk"] / "Тест.docx").write_text("x")
    reply = respond(phrase)
    assert reply.expects_answer and "флешк" in reply.text, reply.text
    respond("да")
    assert (env["flash"] / "Тест.docx").exists()


def test_where_question_accepts_answer(env):
    (env["desk"] / "Тест.docx").write_text("x")
    reply = respond("скопируй файл тест")
    assert reply.expects_answer
    reply = respond("на флэшку")
    assert reply.expects_answer and "флешк" in reply.text
    respond("да")
    assert (env["flash"] / "Тест.docx").exists()


def test_where_question_other_command_cancels(env):
    (env["desk"] / "Тест.docx").write_text("x")
    respond("скопируй файл тест")
    reply = respond("подбрось монетку")
    assert "ор" in reply.text.lower() or "решк" in reply.text.lower()


@pytest.mark.parametrize("phrase", [
    "открой файл ридми", "открой файл ридми точка мд", "открой файл рид ми точка эм дэ",
    "открой ридми", "открой файл readme.md", "открой файл ридми мд",
])
def test_open_readme_by_voice(env, phrase, monkeypatch):
    (env["desk"] / "README.md").write_text("x")
    (env["desk"] / "notes.txt").write_text("x")
    opened = []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p.name))
    respond(phrase)
    assert opened == ["README.md"], phrase


def test_open_file_in_subfolder_and_place(env, monkeypatch):
    (env["down"] / "Проекты").mkdir()
    (env["down"] / "Проекты" / "Отчет.pdf").write_text("x")
    opened = []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p.name))
    respond("открой файл отчет пдф в загрузках")
    assert opened == ["Отчет.pdf"]


def test_open_file_several_asks(env):
    (env["desk"] / "Отчет.docx").write_text("x")
    (env["desk"] / "Отчет.pdf").write_text("x")
    reply = respond("открой файл отчет")
    assert reply.expects_answer and "Отчет.docx" in reply.text and "Отчет.pdf" in reply.text


def test_sound_key():
    assert fileops.sound_key("ридми") == fileops.sound_key("README")
    assert fileops.sound_key("телеграм") == fileops.sound_key("Telegram")


def test_open_this_file_is_last(env, monkeypatch):
    opened = []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p.name))
    respond("создай текстовый файл с названием план")
    respond("открой этот файл")
    assert opened == ["План.txt"]


# ---- по логу Nita 21:06–21:12 ----

@pytest.mark.parametrize("phrase", ["открой диск", "открой диск це", "открой диска"])
def test_disk_never_opens_discord(env, monkeypatch, phrase):
    from commands import apps
    launched = []
    monkeypatch.setattr(apps, "_launch", lambda app: launched.append(app["process"]) or True)
    monkeypatch.setattr(drives, "list_drives", lambda: [drives.Drive("C", "", False)])
    respond(phrase)
    assert launched == []


def test_open_folder_found_anywhere(env, monkeypatch):
    (env["desk"] / "TNV").mkdir()
    opened = []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p.name))
    respond("открой загрузки")
    respond("открой папку тнв")
    assert opened == ["Downloads", "TNV"]


def test_move_it_uses_last_file(env):
    respond("создай документ ворд с названием кент")
    reply = respond("перенеси его на флэшку")
    assert reply.expects_answer and "Кент.docx" in reply.text
    respond("да")
    assert (env["flash"] / "Кент.docx").exists()


@pytest.mark.parametrize("phrase", ["удалить фэйл кент", "вдали файлов кент", "удали файл кент"])
def test_delete_word_forms(env, phrase):
    (env["desk"] / "Кент.docx").write_text("x")
    reply = respond(phrase)
    assert reply.expects_answer and "Кент.docx" in reply.text, reply.text


def test_ritme_finds_readme(env, monkeypatch):
    (env["desk"] / "README.md").write_text("x")
    opened = []
    monkeypatch.setattr(folders, "_open_in_explorer", lambda p: opened.append(p.name))
    respond("открой файл ритме")
    assert opened == ["README.md"]


def test_russian_noise_does_not_become_english_command():
    reply = respond("на груди устройство он тоже оснащена слушать и запоминать",
                    {"en": "pupils beautiful talk on pleasures national should use opening night"})
    assert reply.lang == "ru"


def test_not_found_has_no_space_before_comma(env):
    for _ in range(8):
        reply = respond("удали файл несуществующий")
        assert " ," not in reply.text and "  " not in reply.text


# ---- по логу Nita 21:28–21:32 ----

def test_delete_several_files(env):
    (env["desk"] / "Тест.docx").write_text("x")
    (env["desk"] / "Кент.docx").write_text("x")
    reply = respond("удали файлы тест и кент")
    assert reply.expects_answer and "Тест.docx" in reply.text and "Кент.docx" in reply.text
    respond("да")
    assert sorted(env["recycled"]) == ["Кент.docx", "Тест.docx"]


def test_move_several_files_with_clash(env):
    (env["desk"] / "Отчет.txt").write_text("новый", encoding="utf-8")
    (env["desk"] / "Бюджет.txt").write_text("x", encoding="utf-8")
    (env["flash"] / "Отчет.txt").write_text("старый", encoding="utf-8")
    respond("перенеси отчет и бюджет на флешку")
    reply = respond("да")
    assert reply.expects_answer and "Отчет.txt" in reply.text
    respond("оставь оба")
    names = sorted(p.name for p in env["flash"].iterdir())
    assert names == ["Бюджет.txt", "Отчет (2).txt", "Отчет.txt"]


def test_several_files_one_ambiguous(env):
    (env["desk"] / "Тест.docx").write_text("x")
    (env["desk"] / "Тест.xlsx").write_text("x")
    (env["desk"] / "Кент.docx").write_text("x")
    reply = respond("удали тест и кент")
    assert not reply.expects_answer and "Тест.docx" in reply.text


def test_open_file_in_notepad(env, monkeypatch):
    from commands import apps
    (env["desk"] / "README.md").write_text("x")
    monkeypatch.setattr(apps, "app_exe", lambda app: "notepad.exe" if app["process"] == "notepad.exe" else None)
    used = []
    monkeypatch.setattr(folders, "open_with", lambda p, exe: used.append((p.name, exe)))
    reply = respond("открой файл readme.md в блокноте")
    assert used == [("README.md", "notepad.exe")] and "Блокнот" in reply.text


_ORIGINAL_OPEN = folders._open_in_explorer  # фикстура env подменяет её в тестах


def test_no_app_for_file_falls_back_to_notepad(monkeypatch, tmp_path):
    import subprocess
    f = tmp_path / "README.md"
    f.write_text("x")
    calls = []
    monkeypatch.setattr(folders.sys, "platform", "win32")
    def boom(path):
        raise OSError("Приложение не найдено")
    monkeypatch.setattr(folders.os, "startfile", boom, raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    _ORIGINAL_OPEN(f)
    assert calls == [["notepad.exe", str(f)]]


def test_error_is_not_read_aloud(env, monkeypatch):
    from commands.phrases import PHRASES
    def boom(p):
        raise OSError("[WinError -2147221003] Приложение не найдено: C:\\\\x")
    monkeypatch.setattr(folders, "_open_in_explorer", boom)
    (env["desk"] / "README.md").write_text("x")
    reply = respond("открой файл readme.md")
    assert reply.to_speak in PHRASES["ru"]["error_short"] and "WinError" in reply.text


# ---- «какой из них?» с типом файла (пожелание Nita) ----

def test_which_reads_name_and_type(env):
    (env["desk"] / "Тест.docx").write_text("x")
    (env["desk"] / "Тест.xlsx").write_text("x")
    reply = respond("переименуй тест в проверка")
    assert "документ Ворд" in reply.to_speak and "таблица Эксель" in reply.to_speak
    assert "первый" in reply.to_speak and not any(c.isdigit() for c in reply.to_speak)
    assert "Тест.docx" in reply.text and "Тест.xlsx" in reply.text


@pytest.mark.parametrize("answer,expected", [
    ("эксель", "Проверка.xlsx"), ("таблицу", "Проверка.xlsx"), ("ворд", "Проверка.docx"),
    ("документ", "Проверка.docx"), ("второй", "Проверка.xlsx"), ("1", "Проверка.docx"),
])
def test_which_accepts_type_answer(env, answer, expected):
    (env["desk"] / "Тест.docx").write_text("x")
    (env["desk"] / "Тест.xlsx").write_text("x")
    respond("переименуй тест в проверка")
    reply = respond(answer)
    assert reply.expects_answer, reply.text
    respond("да")
    assert (env["desk"] / expected).exists()


def test_type_words_ignored_when_types_equal(env):
    (env["desk"] / "Курсовая работа.docx").write_text("1")
    (env["desk"] / "Курсовая старая.docx").write_text("2")
    respond("удали курсовую")
    reply = respond("ворд")  # оба Word — «ворд» не выбирает ни один
    assert not reply.expects_answer or "Курсовая" not in reply.text
    assert env["recycled"] == []


# -- фразы из разговора 13.12 (сестра Nita) ---------------------------------

def test_session_create_presentation_then_rename_this_file(env):
    reply = respond("открой файл презентация либо его создай")
    created = env["desk"] / "Новая презентация Microsoft PowerPoint (2).pptx"
    if not created.exists():
        created = env["desk"] / "Новая презентация Microsoft PowerPoint.pptx"
    assert created.exists(), reply.text
    for phrase in ("переименуй этот файл в презентация лизы", "переименуй файл в лиза презентация"):
        reply = respond(phrase)
        assert reply.expects_answer, (phrase, reply.text)
        respond("нет")


def test_session_rename_with_pod_nazvaniem(env):
    (env["desk"] / "Новая презентация Microsoft PowerPoint (2).pptx").write_text("x")
    reply = respond("переименуй новую презентацию microsoft powerpoint 2 под названием лиза презентация")
    assert reply.expects_answer, reply.text
    respond("да")
    assert (env["desk"] / "Лиза презентация.pptx").exists()


def test_session_create_type_from_name(env):
    respond("сохрани файл под названием новая презентация лиза")
    assert (env["desk"] / "Новая презентация лиза.pptx").exists()


def test_session_create_excel_with_wrong_verb_form(env):
    respond("создал файл excel")
    assert any(p.suffix == ".xlsx" for p in env["desk"].iterdir())


def test_unknown_type_waits_for_answer(env):
    reply = respond("создай файл под названием отчёт")
    assert reply.expects_answer
    respond("ворд")
    assert (env["desk"] / "Отчет.docx").exists() or (env["desk"] / "Отчёт.docx").exists()


def test_how_to_open_file_is_a_hint_not_a_search(env):
    reply = respond("как открыть файл")
    assert "открой файл" in reply.text and "как" not in reply.text.lower().split()[:1]


def test_how_to_save_on_flash(env):
    assert "флешк" in respond("как сохранить файл на флешку").text


def test_open_file_without_name_asks_which(env):
    (env["desk"] / "Курсовая.docx").write_text("x")
    reply = respond("открой файл")
    assert reply.expects_answer, reply.text
    reply = respond("курсовая")
    assert "Курсовая" in reply.text
