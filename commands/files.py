"""Создание файлов голосом.

«создай документ ворд» → пустой .docx на рабочем столе с именем,
как у Windows («Новый документ Microsoft Word.docx», затем «(2)» …).
«создай документ ворд на диске эн с названием курсовая работа»
→ N:\\Курсовая работа.docx.

Word, Excel и PowerPoint копируются из готовых пустых шаблонов
commands/templates/ (их делает scripts/make_templates.py), поэтому
никаких дополнительных библиотек не нужно.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from commands.phrases import say
from core.context import CONTEXT

TEMPLATES = Path(__file__).resolve().parent / "templates"


@dataclass(frozen=True)
class FileType:
    key: str
    ext: str
    default_name: str      # имя по умолчанию, как у Windows (рус.)
    default_name_en: str
    title: str             # для ответа: «документ Word»
    title_en: str
    keywords: tuple[str, ...]  # основы слов, по которым узнаём тип
    template: str | None = None


FILE_TYPES: list[FileType] = [
    FileType("pptx", ".pptx", "Новая презентация Microsoft PowerPoint", "New Microsoft PowerPoint Presentation",
             "презентацию", "a PowerPoint presentation",
             ("презентац", "пауэрпоинт", "поверпоинт", "пауэр", "powerpoint", "power", "presentation", "slides"),
             "empty.pptx"),
    FileType("xlsx", ".xlsx", "Новый лист Microsoft Excel", "New Microsoft Excel Worksheet",
             "таблицу Excel", "an Excel spreadsheet",
             ("эксел", "иксел", "excel", "таблиц", "spreadsheet", "table"), "empty.xlsx"),
    FileType("txt", ".txt", "Новый текстовый документ", "New Text Document",
             "текстовый файл", "a text file",
             ("текстов", "блокнот", "тэ икс тэ", "txt", "text", "notepad")),
    FileType("md", ".md", "Новая заметка", "New Note", "файл Markdown", "a Markdown file",
             ("маркдаун", "markdown")),
    FileType("py", ".py", "new_script", "new_script", "файл Python", "a Python file",
             ("питон", "пайтон", "python")),
    # «документ» без уточнения — Word (ДОПУЩЕНИЕ)
    FileType("docx", ".docx", "Новый документ Microsoft Word", "New Microsoft Word Document",
             "документ Word", "a Word document",
             ("ворд", "word", "документ", "document", "док"), "empty.docx"),
]

# Как буквы дисков звучат по-русски (Vosk пишет кириллицей).
DRIVE_LETTERS = {
    "а": "A", "эй": "A", "бэ": "B", "би": "B", "це": "C", "цэ": "C", "си": "C", "с": "C",
    "дэ": "D", "ди": "D", "д": "D", "е": "E", "и": "E", "эф": "F", "ф": "F",
    "гэ": "G", "же": "G", "джи": "G", "аш": "H", "эйч": "H", "икс": "X",
    "эн": "N", "ен": "N", "н": "N", "энн": "N", "нэ": "N", "эм": "M", "ем": "M",
    "цы": "C", "сэ": "C", "си": "C",
    "зет": "Z", "зэт": "Z",
}
NAME_MARKERS = ("с названием", "под названием", "с именем", "под именем", "назови его",
                "назови её", "назови", "named", "called", "with the name", "with name")
PLACE_MARKERS = ("на рабочем столе", "на рабочий стол", "на диске", "на диск", "в папке",
                 "в документах", "в загрузках", "в этой папке", "в эту папку", "в ней", "сюда",
                 "туда", "там же", "здесь", "в той же папке", "on the desktop", "on drive",
                 "on disk", "in folder", "in documents", "in downloads", "in this folder",
                 "here", "there")
_ILLEGAL = re.compile(r'[<>:"/\\|?*]')


def detect_type(text: str) -> FileType | None:
    words = text.split()
    for ft in FILE_TYPES:
        for kw in ft.keywords:
            if " " in kw:
                if f" {kw} " in f" {text} ":
                    return ft
            elif any(w.startswith(kw) for w in words):
                return ft
    return None


def _cut_at_markers(fragment: str, markers: tuple[str, ...]) -> str:
    end = len(fragment)
    for m in markers:
        i = fragment.find(f" {m} ")
        if i == -1 and fragment.endswith(f" {m}"):
            i = len(fragment) - len(m) - 1
        if i != -1:
            end = min(end, i)
    return fragment[:end].strip()


def extract_name(text: str) -> str | None:
    padded = f" {text} "
    for marker in NAME_MARKERS:
        i = padded.find(f" {marker} ")
        if i != -1:
            rest = padded[i + len(marker) + 2:]
            name = _cut_at_markers(f" {rest} ", PLACE_MARKERS).strip()
            name = _ILLEGAL.sub("", name).strip(" .")
            if name:
                return name[0].upper() + name[1:]
    return None


def extract_drive(text: str) -> Path | None:
    """«на диске эн» → N:\\ (или None)."""
    padded = f" {text} "
    for marker in ("на диске", "на диск", "диск", "диска", "диске", "диски", "on drive", "on disk", "drive"):
        i = padded.find(f" {marker} ")
        if i != -1:
            after = padded[i + len(marker) + 2:].split()
            if after:
                token = after[0]
                letter = DRIVE_LETTERS.get(token) or (
                    token.upper() if len(token) == 1 and token.isascii() and token.isalpha() else None)
                if letter:
                    return Path(f"{letter}:\\")
    return None


def strip_name(text: str) -> str:
    """Фраза без части «с названием …», чтобы имя файла не путалось с местом."""
    padded = f" {text} "
    for marker in NAME_MARKERS:
        i = padded.find(f" {marker} ")
        if i != -1:
            rest = padded[i + len(marker) + 2:]
            name = _cut_at_markers(f" {rest} ", PLACE_MARKERS)
            return (padded[:i] + " " + rest.replace(name, "", 1)).strip()
    return text


def unique_path(folder: Path, name: str, ext: str) -> Path:
    path = folder / f"{name}{ext}"
    n = 2
    while path.exists():
        path = folder / f"{name} ({n}){ext}"
        n += 1
    return path


def create_file(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> "str | tuple[str, str]":
    # тип: из самой команды, а если там нет — из названия
    # («сохрани файл под названием презентация лизы» → презентация)
    ft = detect_type(strip_name(text)) or detect_type((extract_name(text) or "").lower())
    if ft is None:
        def answer(reply_text: str) -> str | None:
            chosen = detect_type(reply_text)
            if chosen is None:
                return None  # не тип файла — значит, новая команда
            return _create(chosen, text, lang)
        CONTEXT.ask_free(answer, lang)
        return say("unknown_file_type", lang)
    return _create(ft, text, lang)


def _create(ft: FileType, text: str, lang: str) -> "str | tuple[str, str]":
    from commands import folders

    # Место: явно названное → «в этой папке» (память) → рабочий стол.
    folder = folders.resolve_folder(strip_name(text)) or folders.known_folder("desktop")
    if not folder.exists():
        return say("folder_not_found", lang, folder=str(folder))
    given = extract_name(text)
    name = given or (ft.default_name_en if lang == "en" else ft.default_name)
    what = ft.title_en if lang == "en" else ft.title
    where = folders.folder_title(folder, lang)

    def write(path: Path) -> str:
        if ft.template:
            shutil.copyfile(TEMPLATES / ft.template, path)
        else:
            path.write_text("", encoding="utf-8")
        CONTEXT.remember("create_file", file=path, type=ft.key)
        return say("file_created", lang, what=what, name=path.stem, where=where)

    target = folder / f"{name}{ft.ext}"
    if given and target.exists():
        # Имя назвали явно, а такой файл уже есть — спрашиваем (решение Nita).
        def keep() -> str:
            CONTEXT.remember("keep_file", file=target)
            return say("file_kept", lang, name=target.name)
        CONTEXT.ask(lambda: write(target), keep, lang)
        return say("ask_replace", lang, name=target.name, where=where)
    shown = write(unique_path(folder, name, ft.ext))
    if given:
        return shown
    # стандартное имя длинное — на экране полностью, вслух коротко
    return shown, say("file_created_short", lang, what=what, where=where)
