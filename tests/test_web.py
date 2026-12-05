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
