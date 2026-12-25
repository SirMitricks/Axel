"""Папки Axel: из исходников всё рядом с кодом, у установленного — данные в профиле."""
import json
import sys
from pathlib import Path

import pytest

from core import paths

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def installed(tmp_path, monkeypatch):
    app = tmp_path / "Programs" / "Axel"
    app.mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app / "Axel.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return app


def test_source_run_uses_project_folder():
    assert paths.app_dir() == REPO
    assert paths.user_dir() == REPO


def test_installed_splits_program_and_user_data(installed, tmp_path):
    assert paths.app_dir() == installed
    assert paths.user_dir() == tmp_path / "Local" / "Axel"


def test_first_start_creates_config_and_keeps_user_changes(installed, tmp_path):
    (installed / "config.default.json").write_text('{"stt": {"engine": "vosk"}}', encoding="utf-8")
    paths.prepare_user_dir()
    cfg = tmp_path / "Local" / "Axel" / "config.json"
    assert json.loads(cfg.read_text(encoding="utf-8"))["stt"]["engine"] == "vosk"

    cfg.write_text('{"stt": {"engine": "google"}}', encoding="utf-8")
    paths.prepare_user_dir()     # обновление Axel не трогает настройки
    assert json.loads(cfg.read_text(encoding="utf-8"))["stt"]["engine"] == "google"


def test_source_run_does_not_touch_config():
    before = (REPO / "config.json").read_bytes()
    paths.prepare_user_dir()
    assert (REPO / "config.json").read_bytes() == before


def test_autostart_of_installed_axel(installed):
    from gui import autostart
    assert autostart.launch_command() == f'"{installed / "Axel.exe"}" --minimized'


def test_default_config_has_no_personal_settings():
    cfg = json.loads((REPO / "installer" / "config.default.json").read_text(encoding="utf-8"))
    assert cfg["audio"]["device"] is None
    assert cfg["stt"]["engine"] == "vosk"
    assert cfg["tts"]["engine"] == "silero"
    assert not (cfg.get("weather") or {}).get("city")
    assert "apps" not in cfg and "custom_commands" not in cfg


def test_whisper_hidden_when_not_available(monkeypatch):
    pytest.importorskip("PySide6")
    from gui import settings
    monkeypatch.setattr(settings, "find_spec", lambda name: None)
    assert "whisper" not in dict(settings.stt_engines("vosk"))
    assert "whisper" in dict(settings.stt_engines("whisper"))   # уже выбранный не прячем


def test_native_path_avoids_cyrillic(tmp_path, monkeypatch):
    """Vosk (Kaldi) в Windows не открывает абсолютный путь с кириллицей (C:\\Users\\Иван\\…)."""
    app = tmp_path / "Иван"
    (app / "models" / "m").mkdir(parents=True)
    monkeypatch.chdir(app)
    assert paths.native_path(app / "models" / "m") == str(Path("models") / "m")


def test_native_path_keeps_ascii(monkeypatch):
    p = Path("C:/Axel/models/m") if sys.platform == "win32" else Path("/axel/models/m")
    assert paths.native_path(p) == str(p)


def test_silero_model_is_opened_by_python(tmp_path, monkeypatch):
    """torch сам не открывает файл по пути с кириллицей, поэтому передаём открытый файл."""
    torch = pytest.importorskip("torch")
    from core import speaker
    seen = {}

    class Model:
        def to(self, device):
            pass

    class Importer:
        def __init__(self, source):
            seen["name"], seen["data"] = source.name, source.read()

        def load_pickle(self, *a):
            return Model()

    monkeypatch.setattr(torch.package, "PackageImporter", Importer)
    f = tmp_path / "голос.pt"
    f.write_bytes(b"x")
    speaker._silero_load(f, "")
    assert seen == {"name": str(f), "data": b"x"}
