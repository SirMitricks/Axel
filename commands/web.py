"""Команды браузера."""
from __future__ import annotations

import difflib
import shlex
import subprocess
import sys
import webbrowser
from pathlib import Path

from commands.phrases import say

# Запасной вариант, если браузер по умолчанию не удалось найти в реестре.
FALLBACK_URL = "https://ya.ru"

# Сайты для «открой сайт …» (список утвердила Nita).
SITES: dict[str, dict] = {
    "youtube": {"title": "YouTube", "names": ["ютуб", "ютюб", "ютубе", "youtube", "you tube"],
                "url": "https://www.youtube.com"},
    "yandex": {"title": "Яндекс", "title_en": "Yandex", "names": ["яндекс", "yandex"],
               "url": "https://ya.ru"},
    "google": {"title": "Google", "names": ["гугл", "гугле", "google"],
               "url": "https://www.google.com"},
    "yandex_music": {"title": "Яндекс Музыку", "title_en": "Yandex Music",
                     "names": ["яндекс музыка", "яндекс музыку", "яндекс музыки",
                               "yandex music"],
                     "url": "https://music.yandex.ru"},
    "steam": {"title": "сайт Стима", "title_en": "the Steam website",
              "names": ["стим", "стима", "стиме", "с тем", "стем", "steam"],
              "url": "https://store.steampowered.com"},
    "discord": {"title": "сайт Дискорда", "title_en": "the Discord website",
                "names": ["дискорд", "ди скотт", "ди скот", "где скотт", "discord"],
                "url": "https://discord.com/app"},
    "github": {"title": "GitHub", "names": ["гитхаб", "гит хаб", "github", "git hub"],
               "url": "https://github.com"},
}
SITE_COMMAND_WORDS = {"открой", "открыть", "зайди", "на", "сайт", "сайта", "мне",
                      "open", "go", "to", "the", "site", "website", "page", "please"}

_USER_CHOICE = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"


def exe_from_command(command: str) -> str | None:
    """'"C:\\...\\chrome.exe" --single-argument %1' -> 'C:\\...\\chrome.exe'."""
    command = command.strip()
    if not command:
        return None
    if command.startswith('"'):
        end = command.find('"', 1)
        return command[1:end] if end > 0 else None
    # без кавычек: берём всё до ".exe" включительно (путь может содержать пробелы)
    low = command.lower()
    idx = low.find(".exe")
    if idx >= 0:
        return command[: idx + 4]
    return shlex.split(command, posix=False)[0]


def default_browser_exe() -> str | None:
    """Путь к exe браузера по умолчанию из реестра Windows (или None)."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _USER_CHOICE) as key:
            prog_id, _ = winreg.QueryValueEx(key, "ProgId")
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{prog_id}\shell\open\command") as key:
            command, _ = winreg.QueryValueEx(key, "")
    except OSError:
        return None
    exe = exe_from_command(command)
    return exe if exe and Path(exe).exists() else None


def find_site(text: str) -> dict | None:
    words = [w for w in text.split() if w not in SITE_COMMAND_WORDS]
    phrase = " ".join(words)
    if not phrase:
        return None
    by_name = {n: site for site in SITES.values() for n in site["names"]}
    for name in sorted(by_name, key=len, reverse=True):
        if f" {name} " in f" {phrase} ":
            return by_name[name]
    for piece in [phrase] + words:
        match = difflib.get_close_matches(piece, by_name, n=1, cutoff=0.75)
        if match:
            return by_name[match[0]]
    from commands.apps import sound_match
    hit = sound_match(words, by_name)
    return by_name[hit] if hit else None


def pick_site(text: str, alt_texts: list[str] | None = None) -> dict | None:
    for candidate in [text, *(alt_texts or [])]:
        if candidate:
            site = find_site(candidate)
            if site is not None:
                return site
    return None


def open_site(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """«открой сайт ютуб» / «open site youtube»."""
    site = pick_site(text, alt_texts)
    if site is None:
        return say("unknown_site", lang)
    webbrowser.open(site["url"], new=2)
    title = site.get("title_en", site["title"]) if lang == "en" else site["title"]
    return say("open_site", lang, title=title)


def open_browser(url: str | None = None, lang: str = "ru") -> str:
    """Открыть браузер по умолчанию. Без url — просто запустить браузер."""
    if url:
        webbrowser.open(url, new=2)
        return say("open_browser", lang)
    exe = default_browser_exe()
    if exe:
        subprocess.Popen([exe])
    else:
        webbrowser.open(FALLBACK_URL, new=2)
    return say("open_browser", lang)
