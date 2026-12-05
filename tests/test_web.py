import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import web  # noqa: E402


def test_exe_from_command():
    chrome = r'"C:\Program Files\Google\Chrome\Application\chrome.exe" --single-argument %1'
    assert web.exe_from_command(chrome) == r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    assert web.exe_from_command(r"C:\Program Files\Mozilla Firefox\firefox.exe -osint -url %1") == \
        r"C:\Program Files\Mozilla Firefox\firefox.exe"
    assert web.exe_from_command("") is None


def test_open_browser_launches_exe_without_url(monkeypatch):
    started, opened = [], []
    monkeypatch.setattr(web, "default_browser_exe", lambda: r"C:\chrome.exe")
    monkeypatch.setattr(web.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    monkeypatch.setattr(web.webbrowser, "open", lambda *a, **kw: opened.append(a))
    web.open_browser()
    assert started == [[r"C:\chrome.exe"]] and opened == []


def test_open_browser_fallback_is_http(monkeypatch):
    opened = []
    monkeypatch.setattr(web, "default_browser_exe", lambda: None)
    monkeypatch.setattr(web.webbrowser, "open", lambda url, **kw: opened.append(url))
    web.open_browser()
    assert opened == [web.FALLBACK_URL] and opened[0].startswith("http")


def test_find_site():
    assert web.find_site("открой сайт ютуб")["url"].startswith("https://www.youtube")
    assert web.find_site("open site youtube")["url"].startswith("https://www.youtube")
    assert web.find_site("открой сайт кинопоиск") is None


import pytest  # noqa: E402


@pytest.mark.parametrize("phrase,url", [
    ("открой сайт яндекс музыку", "https://music.yandex.ru"),
    ("открой сайт яндекс", "https://ya.ru"),
    ("открой сайт стим", "https://store.steampowered.com"),
    ("открой сайт с тем", "https://store.steampowered.com"),
    ("открой сайт дискорд", "https://discord.com/app"),
    ("открой сайт где скотт", "https://discord.com/app"),
    ("открой сайт гитхаб", "https://github.com"),
    ("open site github", "https://github.com"),
])
def test_new_sites(phrase, url):
    assert web.find_site(phrase)["url"] == url
