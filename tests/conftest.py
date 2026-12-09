"""Общие настройки тестов: данные Axel (заметки, напоминания) пишутся во
временную папку, а не в data/ проекта."""
import pytest


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
    from core import storage
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path / "data")
    yield
    from commands import reminders
    reminders.stop_all()
