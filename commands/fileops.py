"""Перенос, копирование, переименование и удаление файлов и папок голосом.

«перенеси папку курсовая с рабочего стола на флешку»
«скопируй файл бюджет из загрузок на диск эн»
«переименуй файл курсовая в диплом»
«удали ярлык телеграм с рабочего стола» (в корзину)

Перед каждым действием Axel говорит, что и куда, и ждёт «да».
Если похожих файлов несколько или флешек несколько — спрашивает какой.
Если на месте уже есть файл с таким именем — спрашивает: заменить,
оставить оба или отменить (решения Nita).
"""
from __future__ import annotations

import difflib
import shutil
import sys
from pathlib import Path

from commands import drives, folders
from commands.files import DRIVE_LETTERS
from commands.phrases import say
from core.context import CONTEXT, NO_WORDS, Choice

VERBS = {
    "move": ("перенес", "перемест", "перетащ", "move"),
    "copy": ("скопир", "копир", "copy"),
    "rename": ("переимен", "перемен", "rename"),
    "delete": ("удал", "вдали", "delete", "remove", "trash"),
}
KIND_WORDS = {
    "папку": "dir", "папка": "dir", "папки": "dir", "folder": "dir", "directory": "dir",
    "файл": "file", "файла": "file", "файлов": "file", "фэйл": "file", "фейл": "file", "файлы": "file",
    "file": "file", "files": "file", "ярлык": "link", "ярлыки": "link", "shortcut": "link",
    "папки": "dir", "folders": "dir",
    "документ": ".docx", "document": ".docx", "таблицу": ".xlsx", "spreadsheet": ".xlsx",
    "презентацию": ".pptx", "presentation": ".pptx",
}
PREPS_FROM = {"с", "со", "из", "from", "отсюда"}
PREPS_TO = {"на", "в", "во", "to", "into", "onto", "сюда", "туда", "as"}
FILLERS = {"мне", "пожалуйста", "the", "my", "a", "please", "это", "этот", "эту"}
ORDINALS = [
    ("первый", "первую", "первая", "первое", "первой", "один", "одну", "first", "one", "1"),
    ("второй", "вторую", "вторая", "второе", "два", "две", "second", "two", "2"),
    ("третий", "третью", "третья", "третье", "три", "third", "three", "3"),
    ("четвертый", "четвертую", "четвертая", "четыре", "fourth", "four", "4"),
    ("пятый", "пятую", "пятая", "пять", "fifth", "five", "5"),
]
REPLACE_WORDS = ("замени", "заменить", "заменяй", "замена", "перезапиши", "перезаписать",
                 "replace", "overwrite")
BOTH_WORDS = ("оба", "обе", "оставь оба", "оставь обе", "оставить оба", "сохрани оба",
              "сохранить оба", "оба оставь", "both", "keep both")
CANCEL_WORDS = NO_WORDS + ("отмена", "отменить", "ничего", "оставь как есть", "не заменяй", "skip")
FLASH = "flash"
# Как Vosk пишет «флешку»: флешку, флэшку, флажка…
FLASH_STEMS = ("флешк", "флэшк", "флажк", "флешек", "флэшек", "флеш", "флэш", "flash", "usb")


def _norm(s: str) -> str:
    return s.lower().replace("ё", "е")


_TRANSLIT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z",
             "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p",
             "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts", "ч": "ch",
             "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya"}


def translit(s: str) -> str:
    """«телеграм» → «telegram»: Vosk пишет кириллицей, а файл может называться латиницей."""
    return "".join(_TRANSLIT.get(ch, ch) for ch in s)


# ---------- разбор фразы ----------

def detect_verb(words: list[str]) -> tuple[str | None, int]:
    for i, w in enumerate(words):
        for op, stems in VERBS.items():
            if any(w.startswith(s) for s in stems):
                return op, i
    return None, -1


RENAME_MARKERS = ("под названием", "с названием", "под именем", "с именем", "на имя",
                  "на название", "назови его", "назови ее", "назови", "named", "to name")


def parse(text: str) -> dict:
    """→ {op, kind, name, src, dst} (src/dst — списки слов после предлога)."""
    words = text.split()
    op, vi = detect_verb(words)
    if op == "rename":
        # «переименуй … под названием лиза» = «переименуй … в лиза»
        padded = f" {text} "
        for m in RENAME_MARKERS:
            padded = padded.replace(f" {m} ", " в ")
        words = padded.split()
        op, vi = detect_verb(words)
    rest = [w for w in words[vi + 1:] if w not in FILLERS]
    while rest and rest[0] == "и":  # «переименован и файл …» — «и» от распознавания
        rest = rest[1:]
    kind = None
    if rest and rest[0] in KIND_WORDS:
        kind = KIND_WORDS[rest[0]]
        rest = rest[1:]
    name, segments, cur = [], [], None
    for w in rest:
        if w in PREPS_FROM or w in PREPS_TO:
            cur = ("from" if w in PREPS_FROM else "to", [w])
            segments.append(cur)
        elif cur is None:
            name.append(w)
        else:
            cur[1].append(w)
    src = next((seg for d, seg in segments if d == "from"), None)
    dst_segments = [seg for d, seg in segments if d == "to"]
    new_name = None
    if op == "rename" and dst_segments:
        last = dst_segments.pop()
        new_name = " ".join(last[1:]) or None
        if new_name:
            new_name = new_name[0].upper() + new_name[1:]
        # «переименуй курсовая на рабочем столе в диплом»: «на рабочем столе» — это где лежит
        if src is None and dst_segments:
            src = dst_segments.pop()
    dst = dst_segments[-1] if dst_segments else None
    if op == "delete" and dst and src is None:  # «удали файл на рабочем столе»
        src, dst = dst, None
    return {"op": op, "kind": kind, "name": " ".join(name), "src": src, "dst": dst,
            "new_name": new_name}


def resolve_place(segment: list[str] | None):
    """Слова места («с рабочего стола», «на флешку», «на диск эн», «в папку курсовые»)
    → Path, FLASH или None."""
    if not segment:
        return None
    text = " ".join(segment)
    words = segment
    if any(w.startswith(FLASH_STEMS) for w in words):
        return FLASH
    for i, w in enumerate(words):
        if w.startswith(("диск", "drive", "disk")) and i + 1 < len(words):
            token = words[i + 1]
            letter = DRIVE_LETTERS.get(token) or (token.upper() if len(token) == 1 and token.isascii() else None)
            if letter:
                return Path(f"{letter}:\\")
    if words[0] in ("сюда", "туда", "отсюда") or any(w in ("эту", "этой", "этого", "here", "there", "this")
                                                     for w in words):
        return CONTEXT.last_folder or folders.known_folder("desktop")
    sub = folders.extract_subfolder(f"папку {' '.join(words[2:])}") if len(words) > 2 and \
        words[1].startswith(("папк", "folder")) else None
    if sub:
        for root in [CONTEXT.last_folder, folders.known_folder("desktop")]:
            if root and (root / sub).is_dir():
                return root / sub
        return (CONTEXT.last_folder or folders.known_folder("desktop")) / sub
    stems = {"desktop": ("рабоч", "desktop"), "downloads": ("загруз", "downloads"),
             "documents": ("документы", "документов", "документах", "documents"),
             "pictures": ("изображени", "картинк", "pictures"), "music": ("музык", "music"),
             "videos": ("видео", "videos")}
    for key, st in stems.items():
        if any(w.startswith(s) for s in st for w in words):
            return folders.known_folder(key)
    return None


# ---------- поиск файла ----------

def _matches_kind(p: Path, kind: str | None) -> bool:
    if kind is None:
        return True
    if kind == "dir":
        return p.is_dir()
    if kind == "file":
        return p.is_file()
    if kind == "link":
        return p.suffix.lower() in (".lnk", ".url")
    return p.suffix.lower() == kind


_SOUND = [("ph", "f"), ("ck", "k"), ("ch", "c"), ("sh", "s"), ("zh", "z"), ("th", "t"),
          ("ts", "c"), ("x", "ks"), ("q", "k"), ("w", "v"), ("c", "k"), ("y", "i"), ("j", "dz"),
          # звонкие ≈ глухие: Vosk путает «ридми» и «ритме»
          ("d", "t"), ("b", "p"), ("g", "k"), ("z", "s"), ("v", "f")]


def sound_key(s: str) -> str:
    """Грубый «скелет» звучания: латиница, без гласных и повторов.
    «ридми» и «readme» → «rdm», «телеграм» и «telegram» → «tlgrm»."""
    s = translit(_norm(s))
    for a, b in _SOUND:
        s = s.replace(a, b)
    out = []
    for ch in s:
        if ch.isalnum() and ch not in "aeiou" and (not out or out[-1] != ch):
            out.append(ch)
    return "".join(out)


def _word_match(fw: str, sw: str) -> bool:
    # «курсовую» ~ «курсовая»: сравниваем без окончания
    return sw.startswith(fw) or (len(fw) >= 5 and sw.startswith(fw[:-2]))


def _hits(frag: str, stem: str) -> bool:
    return stem.startswith(frag) or all(any(_word_match(fw, sw) for sw in stem.split())
                                        for fw in frag.split())


def find_items(folder: Path, fragment: str, kind: str | None) -> list[Path]:
    if not folder or not folder.is_dir() or not fragment:
        return []
    items = [p for p in folder.iterdir() if _matches_kind(p, kind)]
    frag = _norm(fragment)
    stems = {p: _norm(p.stem if p.is_file() else p.name) for p in items}
    if not frag.isascii() and not any(_hits(frag, s) for s in stems.values()):
        frag = translit(frag)  # ищем латиницей, если кириллицей ничего нет
    exact = [p for p, s in stems.items() if s == frag or _norm(p.name) == frag]
    if exact:
        return sorted(exact, key=lambda p: p.name)
    partial = [p for p, s in stems.items() if _hits(frag, s)]
    if partial:
        return sorted(partial, key=lambda p: p.name)
    close = difflib.get_close_matches(frag, list(stems.values()), n=5, cutoff=0.7)
    if close:
        return sorted([p for p, s in stems.items() if s in close], key=lambda p: p.name)
    # по звучанию: «ридми» → README, «рид ми» → readme
    key = sound_key(frag.replace(" ", ""))
    if len(key) >= 2:
        by_sound = [p for p, s in stems.items() if sound_key(s.replace(" ", "")) == key]
        if by_sound:
            return sorted(by_sound, key=lambda p: p.name)
    return []


def _search_roots(src) -> list[Path]:
    if isinstance(src, Path):
        return [src]
    roots = []
    for r in (CONTEXT.last_folder, folders.known_folder("desktop")):
        if r and r not in roots:
            roots.append(r)
    return roots


def _tidy(text: str) -> str:
    """Убрать двойные пробелы и пробел перед запятой, если место пустое."""
    while "  " in text:
        text = text.replace("  ", " ")
    return text.replace(" ,", ",").strip()


# ---------- «какой из них?» ----------

# Тип файла понятными словами: (рус. текст, рус. речь, англ., слова для ответа)
_TYPES = [
    ((".docx", ".doc", ".rtf", ".odt"), "документ Word", "документ Ворд", "Word document",
     ("ворд", "word", "~документ", "~вордовск")),
    ((".xlsx", ".xls", ".ods"), "таблица Excel", "таблица Эксель", "Excel spreadsheet",
     ("~эксел", "excel", "~таблиц")),
    ((".csv",), "таблица CSV", "таблица цэ эс вэ", "CSV table", ("csv", "~таблиц")),
    ((".pptx", ".ppt"), "презентация PowerPoint", "презентация Пауэрпоинт", "PowerPoint presentation",
     ("~презентац", "~пауэрпоинт", "powerpoint")),
    ((".txt",), "текстовый файл", "текстовый файл", "text file", ("~текст", "txt", "блокнот")),
    ((".md",), "файл Markdown", "файл маркдаун", "Markdown file", ("~маркдаун", "markdown", "мд")),
    ((".pdf",), "файл PDF", "файл пэ дэ эф", "PDF file", ("пдф", "pdf")),
    ((".lnk", ".url"), "ярлык", "ярлык", "shortcut", ("~ярлык", "shortcut")),
    ((".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"), "картинка", "картинка", "picture",
     ("~картинк", "~фото", "~изображ", "picture", "image")),
    ((".mp3", ".wav", ".flac", ".ogg"), "аудио", "аудио", "audio file", ("~аудио", "~музык", "~песн")),
    ((".mp4", ".avi", ".mkv", ".mov"), "видео", "видео", "video", ("~видео", "video")),
    ((".py",), "файл Python", "файл питон", "Python file", ("~питон", "python")),
    ((".exe", ".msi"), "программа", "программа", "program", ("~программ", "exe")),
    ((".zip", ".rar", ".7z"), "архив", "архив", "archive", ("~архив", "zip", "rar")),
]
_ORD_SPEECH = ["первый", "второй", "третий", "четвёртый", "пятый"]
_ORD_SPEECH_EN = ["first", "second", "third", "fourth", "fifth"]


def describe(path: Path, lang: str = "ru") -> tuple[str, str, tuple[str, ...]]:
    """(текст, речь, слова для ответа): «Тест, документ Word», «Тест, документ Ворд», (ворд, …)."""
    name = path.stem if path.is_file() else path.name
    if path.is_dir():
        kind = ("папка", "папка", "folder", ("~папк", "folder"))
    else:
        ext = path.suffix.lower()
        kind = next(((t, sp, en, w) for exts, t, sp, en, w in _TYPES if ext in exts), None)
        if kind is None:
            e = ext.lstrip(".") or "без расширения"
            kind = (f"файл {e}", f"файл {e}", f"{e} file", (e,))
    text_kind, speech_kind, en_kind, words = kind
    if lang == "en":
        return f"{name}, {en_kind}", f"{name}, {en_kind}", words
    return f"{name}, {text_kind}", f"{name}, {speech_kind}", words


def ask_which(items: list[Path], act, lang: str):
    """Спросить, какой из похожих файлов нужен. Варианты зачитываются с типом:
    «первый: Тест, документ Ворд; второй: Тест, таблица Эксель». Ответить можно
    номером, именем или типом («ворд», «эксель», «папку»)."""
    items = items[:len(ORDINALS)]
    descs = [describe(it, lang) for it in items]
    # слова типа помогают, только если тип у вариантов разный
    kinds = [d[0].split(", ", 1)[-1] for d in descs]
    choices = []
    for i, (item, (_, _, type_words)) in enumerate(zip(items, descs)):
        words = ORDINALS[i] + (_norm(item.stem if item.is_file() else item.name), _norm(item.name))
        if kinds.count(kinds[i]) == 1:
            words += type_words
        choices.append(Choice(words, lambda item=item: act(item)))
    choices.append(Choice(CANCEL_WORDS, lambda: say("op_cancelled", lang)))
    CONTEXT.ask_choice(choices, lang)
    ords = _ORD_SPEECH_EN if lang == "en" else _ORD_SPEECH
    # на экране ещё и полное имя файла, голосом — только понятные слова
    text_opts = "; ".join(f"{i + 1}: {d[0]} ({it.name})" for i, (d, it) in enumerate(zip(descs, items)))
    speech_opts = "; ".join(f"{ords[i]}: {d[1]}" for i, d in enumerate(descs))
    template = say("which_item", lang, options="{o}")
    return template.replace("{o}", text_opts), template.replace("{o}", speech_opts)


# ---------- корзина ----------

def _recycle(path: Path) -> None:
    """Удалить в корзину (Windows). Восстановить можно из корзины."""
    if sys.platform != "win32":
        raise OSError("корзина есть только в Windows")
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    FO_DELETE, FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_SILENT = 3, 0x40, 0x10, 0x4
    op = SHFILEOPSTRUCTW(None, FO_DELETE, str(path) + "\0", None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)):
        raise OSError(f"не удалось отправить в корзину: {path.name}")


# ---------- выполнение ----------

def _unique(target: Path) -> Path:
    stem, suffix = (target.stem, target.suffix) if not target.is_dir() else (target.name, "")
    n = 2
    candidate = target
    while candidate.exists():
        candidate = target.with_name(f"{stem} ({n}){suffix}")
        n += 1
    return candidate


def _transfer(op: str, item: Path, target: Path) -> None:
    if op == "move" or op == "rename":
        shutil.move(str(item), str(target))
    elif item.is_dir():
        shutil.copytree(item, target)
    else:
        shutil.copy2(item, target)


def _ask_on_clash(op: str, item: Path, target: Path, lang: str) -> str:
    """На месте уже есть такое имя: заменить / оставить оба / отменить."""
    def replace() -> str:
        _recycle(target)  # старый — в корзину, а не насовсем
        return _do(op, item, target, lang)

    def both() -> str:
        return _do(op, item, _unique(target), lang)

    def cancel() -> str:
        return say("op_cancelled", lang)

    CONTEXT.ask_choice([Choice(REPLACE_WORDS, replace), Choice(BOTH_WORDS, both),
                        Choice(CANCEL_WORDS, cancel)], lang)
    return say("ask_clash", lang, name=target.name, where=folders.place_phrase(target.parent, "to", lang)
               .split(" ", 1)[-1])


def _do(op: str, item: Path, target: Path, lang: str) -> str:
    _transfer(op, item, target)
    CONTEXT.remember(op, file=target if target.is_file() else None,
                     folder=target if target.is_dir() else None, source=str(item))
    key = {"move": "moved", "copy": "copied", "rename": "renamed"}[op]
    return say(key, lang, what=item.name, new=target.name,
               dst=folders.place_phrase(target.parent, "to", lang))


def _execute(op: str, item: Path, dest_dir: Path | None, new_name: str | None, lang: str) -> str:
    if op == "delete":
        _recycle(item)
        CONTEXT.remember("delete", folder=item.parent, source=str(item))
        return say("deleted", lang, what=item.name)
    if op == "rename":
        name = new_name
        if item.is_file() and not Path(name).suffix:
            name += item.suffix
        target = item.with_name(name)
    else:
        target = dest_dir / item.name
    if target.exists():
        return _ask_on_clash(op, item, target, lang)
    return _do(op, item, target, lang)


def _confirm(op: str, item: Path, dest_dir: Path | None, new_name: str | None, lang: str) -> str:
    src_phrase = folders.place_phrase(item.parent, "from", lang)
    if op == "delete":
        question = say("confirm_delete", lang, what=item.name, src=src_phrase)
    elif op == "rename":
        question = say("confirm_rename", lang, what=item.name, new=new_name)
    else:
        if dest_dir == item.parent:
            return say("same_place", lang)
        question = say("confirm_" + op, lang, what=item.name, src=src_phrase,
                       dst=folders.place_phrase(dest_dir, "to", lang))
    CONTEXT.ask(lambda: _execute(op, item, dest_dir, new_name, lang),
                lambda: say("op_cancelled", lang), lang)
    return question


def _with_dest(op: str, item: Path, dst, new_name: str | None, lang: str) -> str:
    """Выбрали файл; теперь выясняем, куда (флешка может потребовать вопроса)."""
    if op in ("delete", "rename"):
        return _confirm(op, item, None, new_name, lang)
    if dst == FLASH:
        flashes = drives.removable_drives()
        if not flashes:
            return say("no_flash", lang)
        if len(flashes) == 1:
            return _confirm(op, item, flashes[0].path, new_name, lang)
        choices = []
        for i, d in enumerate(flashes):
            words = [d.letter.lower()] + [k for k, v in DRIVE_LETTERS.items() if v == d.letter]
            if d.label:
                words.append(_norm(d.label))
            if i < len(ORDINALS):
                words += ORDINALS[i]
            choices.append(Choice(tuple(words), lambda d=d: _confirm(op, item, d.path, new_name, lang)))
        choices.append(Choice(CANCEL_WORDS, lambda: say("op_cancelled", lang)))
        CONTEXT.ask_choice(choices, lang)
        names = ", ".join(f"{d.letter}" + (f" ({d.label})" if d.label else "") for d in flashes)
        return say("which_flash", lang, options=names)
    if dst is None:
        # Спрашиваем «куда?» и принимаем ответ вроде «на флэшку» / «в загрузки».
        def answer(reply_text: str) -> str | None:
            place = resolve_place(reply_text.split())
            if place is None:
                return None
            return _with_dest(op, item, place, new_name, lang)
        CONTEXT.ask_free(answer, lang)
        return say("op_where", lang)
    if not dst.exists():
        return say("folder_not_found", lang, folder=str(dst))
    return _confirm(op, item, dst, new_name, lang)


def file_op(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    p = parse(text)
    op = p["op"]
    if (op is not None and not p["name"] and p["kind"] in (None, "file", ".docx", ".xlsx", ".pptx")
            and CONTEXT.last_file is not None and CONTEXT.last_file.exists()):
        # «переименуй файл в …», «переименуй этот файл в …» — тот, с которым только что работали
        p["name"] = "этот"
    if op is None or not p["name"]:
        return say("op_what", lang)
    if op == "rename" and not p["new_name"]:
        return say("rename_how", lang)
    src = resolve_place(p["src"])
    dst = resolve_place(p["dst"])
    # «перенеси его на флешку» — последний файл или папка, с которыми работали
    if p["name"] in ("его", "ее", "её", "это", "этот", "эту", "ее же", "it", "this", "that"):
        last = CONTEXT.last_file if CONTEXT.last_file and CONTEXT.last_file.exists() else None
        if last is None:
            return say("no_last_file", lang)
        return _with_dest(op, last, dst, p["new_name"], lang)
    if src == FLASH:
        flashes = drives.removable_drives()
        src = flashes[0].path if len(flashes) == 1 else None
        if src is None:
            return say("no_flash", lang) if not flashes else say("which_flash_src", lang)
    import re
    names = [n.strip() for n in re.split(r"\s+(?:и|and)\s+|,", p["name"]) if n.strip()]
    if len(names) > 1 and op in ("move", "copy", "delete"):
        return _multi(op, names, p["kind"], src, dst, lang)
    items: list[Path] = []
    for root in _search_roots(src):
        items = find_items(root, p["name"], p["kind"])
        if items:
            break
    if not items:
        where = folders.place_phrase(src, "in", lang) if isinstance(src, Path) else ""
        return _tidy(say("item_not_found", lang, name=p["name"], where=where))
    if len(items) == 1:
        return _with_dest(op, items[0], dst, p["new_name"], lang)
    return ask_which(items, lambda item: _with_dest(op, item, dst, p["new_name"], lang), lang)


# ---------- несколько файлов в одной команде ----------

def _multi(op: str, names: list[str], kind, src, dst, lang: str) -> str:
    """«удали файлы тест и кент», «перенеси отчет и бюджет на флешку»."""
    chosen: list[Path] = []
    for name in names:
        found: list[Path] = []
        for root in _search_roots(src):
            found = find_items(root, name, kind)
            if found:
                break
        if not found:
            return _tidy(say("item_not_found", lang, name=name, where=""))
        if len(found) > 1:
            return say("files_ambiguous", lang, name=name, options=", ".join(f.name for f in found[:5]))
        chosen.append(found[0])
    listed = ", ".join(f"«{c.name}»" for c in chosen)
    if op == "delete":
        def run() -> str:
            for c in chosen:
                _recycle(c)
                CONTEXT.remember("delete", folder=c.parent, source=str(c))
            return say("files_done", lang, count=str(len(chosen)), names=listed)
        CONTEXT.ask(run, lambda: say("op_cancelled", lang), lang)
        return say("files_confirm_delete", lang, names=listed, count=str(len(chosen)))
    if dst == FLASH:
        flashes = drives.removable_drives()
        if not flashes:
            return say("no_flash", lang)
        if len(flashes) > 1:
            return say("which_flash_src", lang)
        dst = flashes[0].path
    if dst is None:
        return say("op_where", lang)
    dst_phrase = folders.place_phrase(dst, "to", lang)

    def run_all(on_clash: str | None = None) -> str:
        clashes = [c for c in chosen if (dst / c.name).exists()]
        if clashes and on_clash is None:
            CONTEXT.ask_choice([
                Choice(REPLACE_WORDS, lambda: run_all("replace")),
                Choice(BOTH_WORDS, lambda: run_all("both")),
                Choice(CANCEL_WORDS, lambda: say("op_cancelled", lang))], lang)
            return say("ask_clash", lang, name=", ".join(c.name for c in clashes), where=dst_phrase.split(" ", 1)[-1])
        for c in chosen:
            target = dst / c.name
            if target.exists():
                if on_clash == "replace":
                    _recycle(target)
                else:
                    target = _unique(target)
            _transfer(op, c, target)
            CONTEXT.remember(op, file=target if target.is_file() else None,
                             folder=target if target.is_dir() else None, source=str(c))
        return say("files_done", lang, count=str(len(chosen)), names=listed)

    CONTEXT.ask(lambda: run_all(), lambda: say("op_cancelled", lang), lang)
    return say("files_confirm_" + op, lang, names=listed, dst=dst_phrase, count=str(len(chosen)))


# ---------- открыть файл по имени ----------

# Как расширение звучит голосом → суффикс файла.
SPOKEN_EXT = {
    "мд": ".md", "эмдэ": ".md", "эмди": ".md", "эмде": ".md", "маркдаун": ".md", "md": ".md",
    "тэиксты": ".txt", "тэикстэ": ".txt", "тхт": ".txt", "txt": ".txt",
    "пдф": ".pdf", "пэдээф": ".pdf", "pdf": ".pdf",
    "докс": ".docx", "докикс": ".docx", "docx": ".docx", "док": ".doc",
    "иксэлэсикс": ".xlsx", "xlsx": ".xlsx", "пиптикс": ".pptx", "pptx": ".pptx",
    "пай": ".py", "пи": ".py", "py": ".py", "питон": ".py",
    "джейсон": ".json", "json": ".json", "экзе": ".exe", "exe": ".exe",
    "зип": ".zip", "zip": ".zip", "джипег": ".jpg", "jpg": ".jpg", "пнг": ".png", "png": ".png",
}
OPEN_FILE_WORDS = {"открой", "открыть", "открою", "запусти", "покажи", "найди", "файл", "файлы",
                   "документ", "open", "file", "show", "find", "the", "мне", "пожалуйста"}


def split_extension(words: list[str]) -> tuple[list[str], str | None]:
    """«ридми точка мд» → (["ридми"], ".md"); «отчет пдф» → (["отчет"], ".pdf")."""
    words = list(words)
    if "точка" in words or "dot" in words:
        i = words.index("точка") if "точка" in words else words.index("dot")
        tail = "".join(words[i + 1:])
        return words[:i], SPOKEN_EXT.get(tail) or ("." + tail if tail.isascii() and tail else None)
    if len(words) >= 2 and words[-1] in SPOKEN_EXT:
        return words[:-1], SPOKEN_EXT[words[-1]]
    if len(words) == 1 and "." in words[0]:  # «readme.md» пришло одним словом
        stem, ext = words[0].rsplit(".", 1)
        return [stem], "." + ext
    return words, None


def _walk(root: Path, depth: int = 2, limit: int = 3000):
    """Папки для поиска: сама папка и подпапки до depth уровней."""
    seen, queue = 0, [(root, 0)]
    while queue and seen < limit:
        folder, d = queue.pop(0)
        yield folder
        if d >= depth:
            continue
        try:
            for p in folder.iterdir():
                seen += 1
                if p.is_dir() and not p.name.startswith((".", "$")) and p.name not in ("node_modules", "venv", ".venv", "__pycache__"):
                    queue.append((p, d + 1))
        except OSError:
            continue


def search_file(name_words: list[str], ext: str | None, roots: list[Path]) -> list[Path]:
    fragment = " ".join(name_words)
    if not fragment:
        return []
    for root in roots:
        for folder in _walk(root):
            hits = [p for p in find_items(folder, fragment, ext or "file") if p.is_file()]
            if hits:
                return hits
    return []


def _open(path: Path, lang: str) -> str:
    folders._open_in_explorer(path)
    CONTEXT.remember("open_file", file=path)
    return say("file_opened", lang, name=path.name)


def open_file(text: str, lang: str = "ru", alt_texts: list[str] | None = None, quiet: bool = False):
    """«открой файл ридми точка мд», «открой документ курсовая».

    quiet=True — не отвечать «не нашёл», а вернуть None (для запасного поиска).
    """
    words = [w for w in text.split() if w not in OPEN_FILE_WORDS]
    if not words and (CONTEXT.last_file is None or not CONTEXT.last_file.exists()):
        # «открой файл» без названия и без недавнего файла — спросить какой
        def answer(reply_text: str) -> str | None:
            if not reply_text.strip() or detect_verb(reply_text.split())[0] is not None:
                return None  # это новая команда, а не название
            return open_file(reply_text, lang, alt_texts)
        CONTEXT.ask_free(answer, lang)
        return say("which_file_open", lang)
    if not words or all(w in ("этот", "его", "ее", "последний", "последний", "it", "this", "last") for w in words):
        return folders.open_last_file(text, lang, alt_texts)  # «открой этот файл»
    # программа: «… в блокноте», «… через vs code»
    app = None
    from commands import apps as apps_mod
    for i, w in enumerate(words):
        if w in ("в", "во", "через", "in", "with", "using") and i + 1 < len(words):
            found = apps_mod.find_app(" ".join(words[i + 1:]), apps_mod.load_apps())
            if found and apps_mod.app_exe(found):
                app, words = found, words[:i]
                break
    # место поиска: «… в загрузках», «… на рабочем столе», «… на диске эн»
    place = None
    for i, w in enumerate(words):
        if w in PREPS_FROM or w in PREPS_TO:
            place = resolve_place(words[i:])
            if place is not None and place != FLASH:
                words = words[:i]
                break
            place = None
    words, ext = split_extension(words)
    roots = [place] if isinstance(place, Path) else []
    for r in (CONTEXT.last_folder, folders.known_folder("desktop"), folders.known_folder("downloads"),
              folders.known_folder("documents")):
        if r and r not in roots and r.exists():
            roots.append(r)
    hits = search_file(words, ext, roots)
    if not hits:
        return None if quiet else _tidy(say("item_not_found", lang, name=" ".join(words) + (ext or ""),
                                            where=""))
    def go(h: Path) -> str:
        if app is None:
            return _open(h, lang)
        folders.open_with(h, apps_mod.app_exe(app))
        CONTEXT.remember("open_file", file=h)
        title = app.get("title_en", app["title"]) if lang == "en" else app["title"]
        return say("file_opened_with", lang, name=h.name, app=title)

    if len(hits) == 1:
        return go(hits[0])
    return ask_which(hits, go, lang)


def find_folder(name: str, extra_roots: list[Path] | None = None) -> Path | None:
    """Папка по имени: в последней папке, на рабочем столе, в загрузках, документах
    и в корнях дисков, с подпапками до 2 уровней. Учитывает латиницу по звучанию
    («тнв» → «TNV»)."""
    roots: list[Path] = []
    for r in [*(extra_roots or []), CONTEXT.last_folder, folders.known_folder("desktop"),
              folders.known_folder("downloads"), folders.known_folder("documents"),
              *(d.path for d in drives.list_drives() if not d.removable)]:
        if r and r not in roots and r.exists():
            roots.append(r)
    for root in roots:
        for folder in _walk(root, depth=2 if root.parent != root else 1):
            hits = [p for p in find_items(folder, name, "dir") if p.is_dir()]
            if hits:
                return hits[0]
    return None
