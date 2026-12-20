"""Окно Axel без экрана (Qt offscreen): собирается, показывает события, шлёт текстовые команды."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtWidgets import QApplication  # noqa: E402

from commands import notes, reminders  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class FakeLoop:
    def __init__(self):
        self.posted, self.activated, self.toggled, self.stopped = [], 0, 0, False

    def post(self, fn):
        self.posted.append(fn)

    def request_activation(self):
        self.activated += 1

    def toggle_pause(self):
        self.toggled += 1

    def stop(self):
        self.stopped = True


@pytest.fixture
def axel(qapp, monkeypatch):
    import main
    from core.config import load_config
    from gui import app as gui_app

    loop, spoken = FakeLoop(), []

    def fake_run(cfg, ui=None):
        ui.on_loop(loop, lambda text, lang="ru": spoken.append(text))
        return 0

    monkeypatch.setattr(main, "run_assistant", fake_run)
    a = gui_app.AxelApp(qapp, load_config(), start_hidden=True)
    for _ in range(50):
        qapp.processEvents()
        if a.voice_ok:
            break
    yield a, loop, spoken
    notes._listeners.clear()
    reminders._listeners.clear()
    from commands import ui
    ui.set_handler(None)
    a.tray.hide()


def test_voice_ready_and_buttons(axel, qapp):
    a, loop, _ = axel
    assert a.voice_ok and a.window.listen_btn.isEnabled()
    a.window.listen_btn.click()
    a.window.pause_btn.click()
    assert loop.activated == 1 and loop.toggled == 1


def test_states_update_window_and_tray(axel, qapp):
    a, *_ = axel
    a.bridge.state.emit("слушаю")
    qapp.processEvents()
    assert a.window.status.text() == "Слушаю…" and "Слушаю" in a.tray.toolTip()
    a.bridge.state.emit("пауза")
    qapp.processEvents()
    assert a.window.pause_btn.isChecked() and a.pause_action.text() == "Продолжить"


def test_typed_command_goes_through_dispatcher(axel, qapp):
    a, loop, spoken = axel
    a.window.input.setText("сколько будет два плюс два")
    a.window.input.returnPressed.emit()
    assert len(loop.posted) == 1
    loop.posted[0]()          # так его выполнит поток голоса
    qapp.processEvents()
    html = a.window.chat.toPlainText()
    assert "сколько будет два плюс два" in html and "4" in html
    assert spoken and "четыре" in spoken[-1]


def test_voice_events_shown(axel, qapp):
    a, *_ = axel
    a.ui.on_heard("открой стим", {"en": "open steam"})
    from core.dispatcher import Reply
    a.ui.on_reply(Reply("Запускаю Стим", "ru"))
    qapp.processEvents()
    text = a.window.chat.toPlainText()
    assert "открой стим" in text and "open steam" in text and "Запускаю Стим" in text


def test_notes_tab_follows_changes(axel, qapp):
    a, *_ = axel
    notes.add("купить хлеб")
    qapp.processEvents()
    assert a.window.notes_count() == 1 and a.window.notes_title.text() == "Заметки · 1"
    a.window.notes_list.setCurrentRow(0)
    a.window._delete_note()
    qapp.processEvents()
    assert a.window.notes_count() == 0 and a.window.notes_title.text() == "Заметки"


def test_voice_ui_commands(axel, qapp):
    a, *_ = axel
    from core.dispatcher import respond
    respond("покажи окно")
    qapp.processEvents()
    assert a.window.isVisible()
    respond("спрячься")
    qapp.processEvents()
    assert not a.window.isVisible()


def test_failed_voice_keeps_text_mode(qapp, monkeypatch):
    import main
    from core.config import load_config
    from gui import app as gui_app

    def boom(cfg, ui=None):
        raise RuntimeError("нет микрофона")
    monkeypatch.setattr(main, "run_assistant", boom)
    a = gui_app.AxelApp(qapp, load_config(), start_hidden=True)
    import time
    deadline = time.monotonic() + 5     # ошибка приходит из фонового потока: ждём по времени, а не по циклам
    while time.monotonic() < deadline and "нет микрофона" not in a.window.chat.toPlainText():
        qapp.processEvents()
        time.sleep(0.01)
    assert not a.window.listen_btn.isEnabled()
    assert "нет микрофона" in a.window.chat.toPlainText()
    a.tray.hide()


def test_log_tab_shows_diagnostics(axel, qapp, tmp_path, monkeypatch):
    from core import diaglog
    monkeypatch.setattr(diaglog, "LOG_DIR", tmp_path)
    p = diaglog.path()
    p.write_text("КОМАНДА [голос] ru=\"тест\"\n", encoding="utf-8")
    a, *_ = axel
    a.window.refresh_log()
    assert "тест" in a.window.log_view.toPlainText()


def test_settings_dialog_saves_config(qapp, tmp_path):
    import json
    from core.config import load_config
    from gui.settings import SettingsDialog
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"apps": {"x": {"title": "X"}}}), encoding="utf-8")
    cfg = load_config(path)
    dlg = SettingsDialog(cfg, path)
    dlg.city.setText("Казань")
    dlg.stt.setCurrentIndex(dlg.stt.findData("google"))
    dlg.accept()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["weather"]["city"] == "Казань" and saved["apps"] == {"x": {"title": "X"}}
    assert saved["stt"]["engine"] == "google" and dlg.restart_needed


def test_settings_voice_gender(qapp, tmp_path):
    import json
    from core.config import load_config
    from gui.settings import SettingsDialog
    path = tmp_path / "config.json"
    path.write_text("{}", encoding="utf-8")
    dlg = SettingsDialog(load_config(path), path)
    assert dlg.gender.currentData() == "male"
    dlg.gender.setCurrentIndex(dlg.gender.findData("female"))
    dlg.accept()
    assert json.loads(path.read_text(encoding="utf-8"))["tts"]["gender"] == "female"
    assert dlg.restart_needed
    dlg = SettingsDialog(load_config(path), path)
    assert dlg.gender.currentData() == "female"


def test_settings_rejects_bad_hotkey(qapp, tmp_path):
    from core.config import load_config
    from gui.settings import SettingsDialog
    path = tmp_path / "config.json"
    dlg = SettingsDialog(load_config(path), path)
    dlg.hotkey.setText("ctrl+???")
    dlg.accept()
    assert not path.exists()


def test_settings_keeps_microphone_by_name(qapp, tmp_path, monkeypatch):
    import json
    from core.config import load_config
    from gui import settings
    monkeypatch.setattr(settings, "_input_devices",
                        lambda: [(1, "USB Audio Device"), (5, "USB Audio Device"), (2, "FaceCam 1000X")])
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"audio": {"device": "USB Audio"}}), encoding="utf-8")
    dlg = settings.SettingsDialog(load_config(path), path)
    assert dlg.mic.count() == 3 and dlg.mic.currentData() == "USB Audio Device"
    dlg.accept()
    assert json.loads(path.read_text(encoding="utf-8"))["audio"]["device"] == "USB Audio Device"


def test_reminders_tile_shows_next(axel, qapp):
    from datetime import datetime, timedelta
    a, *_ = axel
    soon = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    reminders.add("оплатить интернет", soon)
    reminders.add("позвонить маме", soon + timedelta(hours=2))
    qapp.processEvents()
    w = a.window
    assert w.rem_time.text() == "10:00" and w.rem_day.text() == "Завтра"
    assert w.rem_text.text() == "оплатить интернет" and w.rem_list.count() == 1


def test_listening_state_changes_hero(axel, qapp):
    a, *_ = axel
    w = a.window
    a.bridge.state.emit("слушаю")
    qapp.processEvents()
    assert w.chip.label.text() == "Слушаю" and w.listen_btn.active and w.hero.listening
    assert all(e.isEnabled() for e in w._dimmed)
    a.ui.on_heard("открой стим", {})
    a.bridge.state.emit("выполняю")
    qapp.processEvents()
    assert "открой стим" in w.hero_title.text() and not any(e.isEnabled() for e in w._dimmed)


def test_quick_launch_sends_open_command(axel, qapp):
    a, loop, _ = axel
    w = a.window
    assert [b.text() for b in w.app_buttons] == ["Telegram", "Steam", "Discord", "VS Code"]
    w.app_buttons[0].click()
    assert len(loop.posted) == 1 and "открой Телеграм" in w.chat.toPlainText()


def test_weather_tile(axel, qapp):
    a, *_ = axel
    w = a.window
    w._show_weather({"city": "Казань", "temp": -4, "sky": "пасмурно", "wind": 3, "hi": -2, "lo": -7,
                     "precip": 60})
    assert w.weather_title.text() == "Казань" and w.weather_temp.text() == "−4°"
    assert "зонт" in w.weather_text.text()
    w._show_weather("нет связи с сервером погоды")
    assert w.weather_temp.text() == "−4°"      # старые цифры остаются
    w._show_weather(None)
    assert "Город не задан" in w.weather_text.text()


def test_mic_button_toggles_listening(axel, qapp):
    a, loop, _ = axel
    calls = []
    loop.toggle_listening = lambda: calls.append("toggle")
    a.window.listen_btn.click()
    a.window.listen_btn.click()
    assert calls == ["toggle", "toggle"]
