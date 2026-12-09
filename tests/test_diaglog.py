import logging

from core import diaglog
from core.dispatcher import respond


def test_command_written_to_diagnostics(tmp_path, monkeypatch):
    monkeypatch.setattr(diaglog, "LOG_DIR", tmp_path)
    monkeypatch.setattr(diaglog, "_handler", None)
    before = list(diaglog.log.handlers)
    try:
        diaglog.setup({"stt": {"engine": "google"}}, "тест")
        respond("сколько будет два плюс два", {"en": "how much is two plus two"})
        respond("абракадабра")
        for h in diaglog.log.handlers:
            h.flush()
        text = diaglog.tail()
        assert "ЗАПУСК" in text and "распознавание=google" in text
        assert 'ru="сколько будет два плюс два"' in text and 'en="how much is two plus two"' in text
        assert "→ calc (ru)" in text and "не понял" in text
    finally:
        for h in diaglog.log.handlers:
            if h not in before:
                diaglog.log.removeHandler(h)
                h.close()


def test_errors_get_traceback(tmp_path, monkeypatch):
    monkeypatch.setattr(diaglog, "LOG_DIR", tmp_path)
    monkeypatch.setattr(diaglog, "_handler", None)
    before = list(diaglog.log.handlers)
    try:
        diaglog.setup()
        try:
            raise ValueError("сломалось")
        except ValueError as e:
            diaglog.error("проверка", e)
        assert "ОШИБКА проверка" in diaglog.tail() and "ValueError: сломалось" in diaglog.tail()
    finally:
        for h in diaglog.log.handlers:
            if h not in before:
                diaglog.log.removeHandler(h)
                h.close()


def test_nothing_written_without_setup(tmp_path, monkeypatch):
    monkeypatch.setattr(diaglog, "LOG_DIR", tmp_path)
    respond("который час")
    assert not (tmp_path / diaglog.FILE_NAME).exists()
    assert logging.getLogger("axel.diag").propagate is False


def test_save_config_keeps_other_keys(tmp_path):
    import json
    from core.config import save_config
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"tts": {"engine": "silero", "rate": 200}}), encoding="utf-8")
    save_config({"tts": {"engine": "sapi"}, "weather": {"city": "Тверь"}}, p)
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data == {"tts": {"engine": "sapi", "rate": 200}, "weather": {"city": "Тверь"}}
