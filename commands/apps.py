"""Запуск и закрытие программ по названию.

Список программ ниже (DEFAULT_APPS). Его можно дополнить или поправить
в config.json, в разделе "apps" (тот же формат, ключ — внутреннее имя).

Формат программы:
    title    — как называть программу в русском ответе (title_en — в английском)
    names    — как её называют голосом: так, как пишет русская модель Vosk
               (кириллицей), и английские названия для английской модели
    launch   — варианты запуска по порядку, берётся первый существующий:
               строка — путь к exe/ярлыку (переменные %APPDATA% раскрываются),
               список — [путь к exe, аргументы...],
               "uri:steam://open/main" — ссылка-протокол
    shortcut — имя ярлыка в меню «Пуск», если пути выше не нашлись
    process  — имя процесса для закрытия (как в диспетчере задач)
"""
from __future__ import annotations

import difflib
import json
import os
import subprocess
from pathlib import Path

from commands.phrases import say
from core import paths

DEFAULT_APPS: dict[str, dict] = {
    "telegram": {
        "title": "Телеграм",
        "title_en": "Telegram",
        "names": ["телеграм", "телеграмм", "телега", "telegram"],
        "launch": [r"%APPDATA%\Telegram Desktop\Telegram.exe"],
        "shortcut": "Telegram",
        "process": "Telegram.exe",
    },
    "steam": {
        "title": "Стим",
        "title_en": "Steam",
        "names": ["стим", "стиме", "стима", "с тем", "стем", "steam"],
        "launch": [r"%ProgramFiles(x86)%\Steam\steam.exe", r"%ProgramFiles%\Steam\steam.exe",
                   "uri:steam://open/main"],
        "shortcut": "Steam",
        "process": "steam.exe",
    },
    "discord": {
        "title": "Дискорд",
        "title_en": "Discord",
        "names": ["дискорд", "дискот", "ди скотт", "ди скот", "где скотт", "discord"],
        "launch": [[r"%LOCALAPPDATA%\Discord\Update.exe", "--processStart", "Discord.exe"]],
        "shortcut": "Discord",
        "process": "Discord.exe",
    },
    "vscode": {
        "title": "VS Code",
        "title_en": "VS Code",
        "names": ["вс код", "ви эс код", "визуал студио код", "вскод", "код", "vscode", "vs code",
                  "visual studio code", "visual studio", "code"],
        "launch": [r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
                   r"%ProgramFiles%\Microsoft VS Code\Code.exe"],
        "shortcut": "Visual Studio Code",
        "process": "Code.exe",
    },
    "claude": {
        "title": "Claude",
        "title_en": "Claude",
        "names": ["клод", "клауд", "клоуд", "клад", "клод код", "клауд код", "клад код", "claude", "claude code"],
        "launch": [r"%LOCALAPPDATA%\AnthropicClaude\claude.exe"],
        "shortcut": "Claude",
        "process": "claude.exe",
    },
    "notepad": {
        "title": "Блокнот",
        "title_en": "Notepad",
        "names": ["блокнот", "блокноте", "блокнотом", "notepad"],
        "launch": [r"%SystemRoot%\System32\notepad.exe", r"%SystemRoot%\notepad.exe"],
        "shortcut": "Notepad",
        "process": "notepad.exe",
    },
    # Встроенные программы Windows
    "calculator": {
        "title": "Калькулятор",
        "title_en": "Calculator",
        "names": ["калькулятор", "калькулятора", "калькулятором", "calculator", "calc"],
        "launch": [r"%SystemRoot%\System32\calc.exe"],
        "process": "CalculatorApp.exe",
    },
    "explorer": {
        "title": "Проводник",
        "title_en": "File Explorer",
        "names": ["проводник", "проводника", "explorer", "file explorer", "мой компьютер", "этот компьютер"],
        "launch": [r"%SystemRoot%\explorer.exe"],
        "process": "explorer.exe",
        "no_close": True,  # закрыть explorer.exe — значит убрать панель задач
    },
    "taskmgr": {
        "title": "Диспетчер задач",
        "title_en": "Task Manager",
        "names": ["диспетчер задач", "диспетчер", "task manager"],
        "launch": [r"%SystemRoot%\System32\Taskmgr.exe"],
        "process": "Taskmgr.exe",
    },
    "settings": {
        "title": "Параметры Windows",
        "title_en": "Windows Settings",
        "names": ["параметры windows", "параметры виндовс", "параметры", "настройки windows",
                  "настройки виндовс", "настройки компьютера", "windows settings"],
        "launch": ["uri:ms-settings:"],
        "process": "SystemSettings.exe",
    },
    "control": {
        "title": "Панель управления",
        "title_en": "Control Panel",
        "names": ["панель управления", "панель управлению", "control panel"],
        "launch": [r"%SystemRoot%\System32\control.exe"],
        "process": "control.exe",
        "no_close": True,
    },
    "paint": {
        "title": "Paint",
        "title_en": "Paint",
        "names": ["paint", "пэйнт", "пейнт", "паинт", "пайнт"],
        "launch": [r"%SystemRoot%\System32\mspaint.exe",
                   r"%LOCALAPPDATA%\Microsoft\WindowsApps\mspaint.exe", "uri:ms-paint:"],
        "process": "mspaint.exe",
    },
    "cmd": {
        "title": "Командная строка",
        "title_en": "Command Prompt",
        "names": ["командная строка", "командную строку", "командной строки", "консоль", "cmd",
                  "терминал", "terminal", "command prompt"],
        "launch": [r"%LOCALAPPDATA%\Microsoft\WindowsApps\wt.exe", r"%SystemRoot%\System32\cmd.exe"],
        "process": "WindowsTerminal.exe",
    },
    "vpnus": {
        "title": "VPN",
        "title_en": "VPN",
        "names": ["впн", "впнус", "вэпээн", "vpnus", "vpn"],
        "launch": [r"%ProgramFiles%\VPNUS\vpnus.exe"],
        "shortcut": "VPNUS",
        "process": "vpnus.exe",
    },
}

START_MENU_DIRS = [r"%APPDATA%\Microsoft\Windows\Start Menu\Programs",
                   r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"]
# Слова-команды, которые не являются частью названия программы.
COMMAND_WORDS = {"открой", "открыть", "запусти", "запустить", "включи", "включить",
                 "закрой", "закрыть", "заверши", "завершить", "выйди", "из",
                 "программу", "программа", "приложение", "мне",
                 "open", "launch", "start", "run", "close", "quit", "exit", "kill",
                 "the", "app", "application", "program", "please", "me"}
_CONFIG = paths.user_dir() / "config.json"


def load_apps(config_path: Path = _CONFIG) -> dict[str, dict]:
    apps = {k: dict(v) for k, v in DEFAULT_APPS.items()}
    if config_path.exists():
        user = json.loads(config_path.read_text(encoding="utf-8")).get("apps", {})
        for key, value in user.items():
            apps.setdefault(key, {}).update(value)
    return apps


def find_app(text: str, apps: dict[str, dict]) -> dict | None:
    """Найти программу по фразе. Сначала точное вхождение, потом похожее слово."""
    found = find_app_named(text, apps)
    return found[0] if found else None


def find_app_named(text: str, apps: dict[str, dict]) -> tuple[dict, str] | None:
    """Как find_app, но ещё возвращает, по какому названию нашли."""
    words = [w for w in text.split() if w not in COMMAND_WORDS]
    phrase = " ".join(words)
    if not phrase:
        return None
    # точное вхождение названия (длинные названия проверяем первыми)
    candidates = sorted(((n, a) for a in apps.values() for n in a.get("names", [])),
                        key=lambda p: -len(p[0]))
    for name, app in candidates:
        if f" {name} " in f" {phrase} ":
            return app, name
    # нечёткое совпадение: название распознано чуть иначе
    by_name = {n: a for n, a in candidates}
    for piece in [phrase] + words:
        match = difflib.get_close_matches(piece, by_name, n=1, cutoff=0.75)
        if match:
            return by_name[match[0]], match[0]
    # по звучанию: кириллица ↔ латиница («стим» → Steam, «вижуал студио код» → VS Code)
    hit = sound_match(words, by_name)
    if hit:
        return by_name[hit], hit
    return None


def sound_match(words: list[str], names) -> str | None:
    """Ищем название, совпадающее по «скелету» звучания с 1–3 соседними словами фразы."""
    from commands.fileops import sound_key
    keys = {}
    for n in names:
        k = sound_key(n.replace(" ", ""))
        if len(k) >= 3:
            keys.setdefault(k, n)
    for size in (3, 2, 1):
        for i in range(len(words) - size + 1):
            k = sound_key("".join(words[i:i + size]))
            if len(k) >= 3 and k in keys:
                return keys[k]
    return None


def _expand(path: str) -> str:
    return os.path.expandvars(path)


def _find_shortcut(name: str) -> Path | None:
    for base in START_MENU_DIRS:
        root = Path(_expand(base))
        if root.is_dir():
            for lnk in root.rglob("*.lnk"):
                if lnk.stem.lower() == name.lower():
                    return lnk
    return None


def _launch(app: dict) -> bool:
    for option in app.get("launch", []):
        if isinstance(option, str) and option.startswith("uri:"):
            os.startfile(option[4:])  # type: ignore[attr-defined]  # только Windows
            return True
        cmd = [option] if isinstance(option, str) else list(option)
        exe = _expand(cmd[0])
        if Path(exe).exists():
            subprocess.Popen([exe, *cmd[1:]], cwd=str(Path(exe).parent))
            return True
    if app.get("shortcut"):
        lnk = _find_shortcut(app["shortcut"])
        if lnk:
            os.startfile(str(lnk))  # type: ignore[attr-defined]
            return True
    return False


def is_running(process: str) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {process}", "/NH"],
                         capture_output=True, text=True).stdout
    return process.lower() in out.lower()


def _taskkill(process: str) -> None:
    subprocess.run(["taskkill", "/IM", process], capture_output=True)


def _title(app: dict, lang: str) -> str:
    return app.get("title_en", app["title"]) if lang == "en" else app["title"]


def _pick(text: str, alt_texts: list[str] | None) -> dict | None:
    """Ищем программу в основной фразе, потом по очереди в текстах других моделей.

    Если русская фраза и модель названий указывают на разные программы,
    берём более длинное (точное) название: «клад код» + names «claude code»
    → Claude, а не VS Code по слову «код».
    """
    apps = load_apps()
    found = [f for f in (find_app_named(c, apps) for c in [text, *(alt_texts or [])] if c) if f]
    if not found:
        return None
    first = found[0]
    best = max(found, key=lambda f: len(f[1].split()))
    return best[0] if len(best[1].split()) > len(first[1].split()) else first[0]


def open_app(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    app = _pick(text, alt_texts)
    if app is None:
        # Программы с таким именем нет, а сайт есть — открываем сайт.
        from commands import fileops, web
        if web.pick_site(text, alt_texts):
            return web.open_site(text, lang, alt_texts)
        # «открой ридми» — может, это файл
        found = fileops.open_file(text, lang, alt_texts, quiet=True)
        if found is not None:
            return found
        return say("unknown_app", lang)
    if _launch(app):
        return say("open_app", lang, title=_title(app, lang))
    return say("app_not_found", lang, title=_title(app, lang))


def close_app(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """Мягкое закрытие: программа получает обычный запрос «закройся».

    Telegram, Discord и Steam на такой запрос часто прячутся в трей,
    а не выходят. Принудительно не завершаем (так решила Nita).
    """
    app = _pick(text, alt_texts)
    if app is None:
        return say("unknown_app", lang)
    if app.get("no_close"):
        return say("no_close", lang, title=_title(app, lang))
    process = app["process"]
    if not is_running(process):
        return say("not_running", lang, title=_title(app, lang))
    _taskkill(process)
    return say("close_app", lang, title=_title(app, lang))


def app_exe(app: dict) -> str | None:
    """Путь к exe программы (первый существующий вариант запуска), без аргументов."""
    for option in app.get("launch", []):
        if isinstance(option, str) and option.startswith("uri:"):
            continue
        cmd = [option] if isinstance(option, str) else list(option)
        if len(cmd) > 1:  # Discord: Update.exe --processStart — файл так не передать
            continue
        exe = _expand(cmd[0])
        if Path(exe).exists():
            return exe
    return None
