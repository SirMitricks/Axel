"""Открытие папок: «открой загрузки», «открой рабочий стол», «открой диск эн»,
«открой папку курсовые». Открытая папка запоминается (core.context),
чтобы следующая команда могла сказать «в этой папке»."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from commands.phrases import say
from core.context import CONTEXT

# Ключи реестра User Shell Folders для известных папок Windows.
KNOWN = {
    "downloads": ("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads", "Загрузки", "Downloads",
                  ("загрузк", "downloads")),
    "documents": ("Personal", "Documents", "Документы", "Documents", ("документы", "документах", "documents")),
    "desktop": ("Desktop", "Desktop", "Рабочий стол", "Desktop", ("рабоч", "desktop")),
    "pictures": ("My Pictures", "Pictures", "Изображения", "Pictures", ("изображени", "картинк", "фотографи", "pictures")),
    "music": ("My Music", "Music", "Музыка", "Music", ("музык", "music")),
    "videos": ("My Video", "Videos", "Видео", "Videos", ("видео", "videos")),
}
# «это», «эта папка», «туда» — значит последняя папка из памяти.
HERE_WORDS = ("в этой папке", "в эту папку", "в ней", "сюда", "туда", "там же", "здесь",
              "в той же папке", "in this folder", "here", "there", "in the same folder")


def known_folder(key: str) -> Path:
    reg_name, fallback, *_ = KNOWN[key]
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                value, _ = winreg.QueryValueEx(k, reg_name)
            path = Path(os.path.expandvars(value))
            if path.is_dir():
                return path
        except OSError:
            pass
    return Path.home() / fallback


def folder_title(path: Path, lang: str = "ru") -> str:
    for key, (_, _, ru, en, _) in KNOWN.items():
        if path == known_folder(key):
            return en if lang == "en" else ru
    return str(path)


def find_known(text: str) -> Path | None:
    words = text.split()
    for key, (*_, stems) in KNOWN.items():
        if any(w.startswith(s) for s in stems for w in words):
            return known_folder(key)
    return None


def refers_to_here(text: str) -> bool:
    padded = f" {text} "
    return any(f" {w} " in padded for w in HERE_WORDS)


# Файлы, которые можно открыть Блокнотом, если для них не назначена программа.
TEXT_EXTS = {".md", ".txt", ".log", ".json", ".py", ".ini", ".cfg", ".csv", ".xml", ".yaml", ".yml",
             ".toml", ".bat", ".ps1", ".js", ".ts", ".html", ".css", ".gitignore", ""}


def _open_in_explorer(path: Path) -> None:
    """Открыть папку или файл программой по умолчанию.

    Если для файла программа не назначена (Windows: «Приложение не найдено»),
    текстовые файлы открываем Блокнотом, остальные — окном «Открыть с помощью»."""
    if sys.platform != "win32":
        subprocess.Popen(["xdg-open", str(path)])
        return
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except OSError:
        if path.is_file() and path.suffix.lower() in TEXT_EXTS:
            subprocess.Popen(["notepad.exe", str(path)])
        elif path.is_file():
            subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", str(path)])
        else:
            raise


def open_with(path: Path, exe: str) -> None:
    """Открыть файл конкретной программой («в блокноте», «в VS Code»)."""
    subprocess.Popen([exe, str(path)])


def resolve_folder(text: str) -> Path | None:
    """Какую папку имеют в виду: диск, известная папка, «папка X» или «эта папка»."""
    from commands.files import extract_drive
    drive = extract_drive(text)
    sub = extract_subfolder(text)
    base = drive or (find_known(text) if sub is None else None)
    if sub:
        for root in [drive, CONTEXT.last_folder, known_folder("desktop")]:
            if root and (root / sub).is_dir():
                return root / sub
        from commands.fileops import find_folder
        found = find_folder(sub, [drive] if drive else None)
        if found:
            return found
        return (drive or CONTEXT.last_folder or known_folder("desktop")) / sub
    if base:
        return base
    if refers_to_here(text):
        return CONTEXT.last_folder
    return None


def extract_subfolder(text: str) -> str | None:
    """«папку курсовые» → «Курсовые» (до слов «на диске», «в …»)."""
    padded = f" {text} "
    for marker in (" папку ", " папке ", " folder "):
        i = padded.find(marker)
        if i != -1:
            before = padded[:i].split()
            if before and before[-1] in ("этой", "эту", "той", "же", "this", "same"):
                continue  # «в этой папке» — это память, а не имя папки
            rest = padded[i + len(marker):].split()
            stop = {"на", "в", "on", "in", "с", "под", "и"}
            words = []
            for w in rest:
                if w in stop:
                    break
                words.append(w)
            if words and words[0] not in ("эту", "этой", "this", "the", "same"):
                name = " ".join(words)
                return name[0].upper() + name[1:]
    return None


def open_folder(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    # «открой яндекс музыку» — это сайт, а не папка «Музыка».
    from commands import apps, web
    if " папк" not in f" {text}" and " folder" not in f" {text}":
        if apps.find_app(text, apps.load_apps()) or web.find_site(text):
            return apps.open_app(text, lang, alt_texts)
    path = resolve_folder(text)
    if path is None:
        return say("folder_unknown", lang)
    if not path.exists():
        return say("folder_not_found", lang, folder=str(path))
    _open_in_explorer(path)
    CONTEXT.remember("open_folder", folder=path)
    return say("folder_opened", lang, folder=folder_title(path, lang))


def open_last_file(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    path = CONTEXT.last_file
    if path is None or not path.exists():
        return say("no_last_file", lang)
    _open_in_explorer(path)
    CONTEXT.remember("open_file", file=path)
    return say("file_opened", lang, name=path.name)


# Как сказать о месте с предлогом: (откуда, куда) на русском и английском.
# (откуда, куда, где) на русском и английском.
_PLACE_FORMS = {
    "desktop": (("с рабочего стола", "на рабочий стол", "на рабочем столе"),
                ("from the desktop", "to the desktop", "on the desktop")),
    "downloads": (("из загрузок", "в загрузки", "в загрузках"), ("from Downloads", "to Downloads", "in Downloads")),
    "documents": (("из документов", "в документы", "в документах"),
                  ("from Documents", "to Documents", "in Documents")),
    "pictures": (("из изображений", "в изображения", "в изображениях"),
                 ("from Pictures", "to Pictures", "in Pictures")),
    "music": (("из музыки", "в музыку", "в музыке"), ("from Music", "to Music", "in Music")),
    "videos": (("из видео", "в видео", "в видео"), ("from Videos", "to Videos", "in Videos")),
}


def place_phrase(path: Path, direction: str, lang: str = "ru") -> str:
    """direction: from / to / in.
    place_phrase(desktop, "from") → «с рабочего стола»; флешка → «на флешку E»."""
    i = {"from": 0, "to": 1, "in": 2}[direction]
    for key, (ru, en) in _PLACE_FORMS.items():
        if path == known_folder(key):
            return (en if lang == "en" else ru)[i]
    from commands import drives
    flash = next((d for d in drives.removable_drives() if d.path == path), None)
    en_prep = ("from", "to", "on")[i]
    if flash:
        if lang == "en":
            return f"{en_prep} flash drive {flash.letter}"
        return f"{('с флешки', 'на флешку', 'на флешке')[i]} {flash.letter}"
    if path.parent == path:  # корень диска
        letter = str(path)[0].upper()
        if lang == "en":
            return f"{en_prep} drive {letter}"
        return f"{('с диска', 'на диск', 'на диске')[i]} {letter}"
    if lang == "en":
        return f"{('from', 'to', 'in')[i]} {path.name or path}"
    return f"{('из папки', 'в папку', 'в папке')[i]} {path.name or path}"


def open_drive(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """«открой диск эн». Если букву не разобрали — спрашиваем, какой диск."""
    from commands import drives
    from commands.files import DRIVE_LETTERS, extract_drive
    from core.context import Choice

    path = extract_drive(text)
    if path is None:
        # буква могла прийти отдельным словом без «диск» рядом: «открой диск и эн»
        for w in text.split():
            letter = DRIVE_LETTERS.get(w)
            if letter and w not in ("и", "с", "а"):  # частые слова не считаем буквой
                path = Path(f"{letter}:\\")
                break
    if path is not None:
        if not path.exists():
            return say("folder_not_found", lang, folder=str(path))
        _open_in_explorer(path)
        CONTEXT.remember("open_folder", folder=path)
        letter = str(path)[0].upper()
        return say("folder_opened", lang, folder=f"{'drive' if lang == 'en' else 'диск'} {letter}")
    available = drives.list_drives()
    if not available:
        return say("which_drive", lang, options="C, N")
    choices = []
    for d in available:
        words = [d.letter.lower()] + [k for k, v in DRIVE_LETTERS.items() if v == d.letter]
        if d.label:
            words.append(d.label.lower())

        def go(d=d) -> str:
            _open_in_explorer(d.path)
            CONTEXT.remember("open_folder", folder=d.path)
            return say("folder_opened", lang, folder=f"{'drive' if lang == 'en' else 'диск'} {d.letter}")
        choices.append(Choice(tuple(words), go))
    CONTEXT.ask_choice(choices, lang)
    return say("which_drive", lang, options=", ".join(d.letter for d in available))
