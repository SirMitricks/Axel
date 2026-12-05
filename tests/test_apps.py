import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from commands import apps  # noqa: E402

APPS = apps.DEFAULT_APPS


@pytest.mark.parametrize("phrase,key", [
    ("открой телеграм", "telegram"),
    ("запусти телеграмм", "telegram"),
    ("открой стим", "steam"),
    ("запусти дискорд", "discord"),
    ("открой вс код", "vscode"),
    ("открой визуал студио код", "vscode"),
    ("запусти клод", "claude"),
    ("включи впн", "vpnus"),
    ("закрой программу телеграм", "telegram"),
    ("открой телеграма", "telegram"),   # неточное распознавание
    ("запусти дискот", "discord"),
    ("запусти с тем", "steam"),       # так Vosk слышит «стим»
    ("запусти стем", "steam"),
    ("запусти ди скотт", "discord"),  # так Vosk слышит «дискорд»
    ("open vs code", "vscode"),       # английские имена для второй модели
    ("запусти visual studio code", "vscode"),
    ("запусти telegram", "telegram"),
])
def test_find_app(phrase, key):
    assert apps.find_app(phrase, APPS) is APPS[key]


def test_unknown_app():
    assert apps.find_app("открой фотошоп", APPS) is None


def test_launch_uses_existing_path(tmp_path, monkeypatch):
    exe = tmp_path / "Telegram.exe"
    exe.write_text("")
    started = []
    monkeypatch.setattr(apps.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    app = {"launch": [str(tmp_path / "missing.exe"), str(exe)]}
    assert apps._launch(app) is True
    assert started == [[str(exe)]]


def test_close_is_soft(monkeypatch):
    calls = []
    monkeypatch.setattr(apps, "is_running", lambda p: True)
    monkeypatch.setattr(apps.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    apps.close_app("закрой телеграм")
    assert calls == [["taskkill", "/IM", "Telegram.exe"]]  # без /F


def test_config_overrides(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text('{"apps": {"vpnus": {"launch": ["C:/vpn/vpn.exe"]}}}', encoding="utf-8")
    loaded = apps.load_apps(cfg)
    assert loaded["vpnus"]["launch"] == ["C:/vpn/vpn.exe"]
    assert loaded["vpnus"]["process"] == "vpnus.exe"
