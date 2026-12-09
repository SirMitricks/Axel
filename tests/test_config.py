import json

from core.config import DEFAULTS, load_config, resolve_path


def test_missing_file_gives_defaults(tmp_path):
    assert load_config(tmp_path / "nope.json") == DEFAULTS


def test_partial_override_keeps_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"tts": {"rate": 150}, "wakeword": {"beep": False}}), encoding="utf-8")
    cfg = load_config(p)
    assert cfg["tts"]["rate"] == 150
    assert cfg["tts"]["volume"] == DEFAULTS["tts"]["volume"]
    assert cfg["audio"] == DEFAULTS["audio"]
    assert cfg["wakeword"] == {"beep": False}


def test_project_config_is_valid():
    cfg = load_config()
    assert cfg["audio"]["sample_rate"] == 16000
    assert cfg["vosk"]["model_path"]


def test_resolve_path(tmp_path):
    assert resolve_path("models/x", tmp_path) == tmp_path / "models" / "x"
    assert resolve_path(tmp_path / "abs") == tmp_path / "abs"
