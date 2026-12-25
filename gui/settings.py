"""Окно настроек. Пишет изменения в config.json через core.config.save_config."""
from __future__ import annotations

import os
import sys
from importlib.util import find_spec

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)

from core.config import DEFAULT_CONFIG_PATH, save_config
from gui import autostart

STT_ENGINES = [("google", "Google (бесплатно, нужен интернет)"), ("vosk", "Vosk (офлайн, быстро, хуже)"),
               ("whisper", "Whisper (офлайн, медленно)"), ("yandex", "Yandex SpeechKit (ключ)"),
               ("groq", "Groq Whisper (ключ)")]
TTS_ENGINES = [("silero", "Silero (нейросетевой голос)"), ("sapi", "Голоса Windows")]
VOICE_GENDERS = [("male", "Мужской"), ("female", "Женский")]


def stt_engines(current: str) -> list[tuple[str, str]]:
    """Whisper показываем, только если он установлен (в AxelSetup.exe его нет)."""
    return [(k, t) for k, t in STT_ENGINES
            if k != "whisper" or k == current or find_spec("faster_whisper")]


def _input_devices() -> list[tuple[int, str]]:
    try:
        from core.listener import list_input_devices
        return list_input_devices()
    except Exception:
        return []


class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, config_path=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки Axel")
        self.setMinimumWidth(540)
        self.cfg = cfg
        self.config_path = config_path
        self.restart_needed = False
        wake = cfg.get("wakeword") or {}
        gui = cfg.get("gui") or {}

        lay = QVBoxLayout(self)

        voice = QGroupBox("Голос и микрофон")
        f = QFormLayout(voice)
        self.mic = QComboBox()
        self.mic.addItem("Микрофон Windows по умолчанию", None)
        # по названию, а не номеру: номера меняются, а одно название Windows
        # показывает несколько раз (MME, DirectSound, WASAPI) — см. listener.resolve_device
        names = list(dict.fromkeys(name for _, name in _input_devices()))
        cur = cfg["audio"].get("device")
        if isinstance(cur, str) and cur and not any(cur.lower() in n.lower() for n in names):
            names.insert(0, cur)
        for name in names:
            self.mic.addItem(name, name)
        if isinstance(cur, str) and cur:
            cur = next((n for n in names if cur.lower() in n.lower()), cur)
        for i in range(self.mic.count()):
            if self.mic.itemData(i) == cur:
                self.mic.setCurrentIndex(i)
        f.addRow("Микрофон", self.mic)
        self.stt = QComboBox()
        for key, title in stt_engines(cfg["stt"].get("engine", "vosk")):
            self.stt.addItem(title, key)
        self.stt.setCurrentIndex(max(0, self.stt.findData(cfg["stt"].get("engine", "vosk"))))
        f.addRow("Распознавание команд", self.stt)
        self.tts = QComboBox()
        for key, title in TTS_ENGINES:
            self.tts.addItem(title, key)
        self.tts.setCurrentIndex(max(0, self.tts.findData(cfg["tts"].get("engine", "sapi"))))
        f.addRow("Синтез речи", self.tts)
        self.gender = QComboBox()
        for key, title in VOICE_GENDERS:
            self.gender.addItem(title, key)
        self.gender.setCurrentIndex(max(0, self.gender.findData(cfg["tts"].get("gender") or "male")))
        self.gender.setToolTip("Русский голос: мужской или женский. По-английски Axel всегда говорит женским голосом")
        f.addRow("Голос", self.gender)
        self.hotkey = QLineEdit(wake.get("hotkey", "ctrl+alt+a") or "")
        f.addRow("Пауза (клавиши)", self.hotkey)
        self.beep = QCheckBox("Сигнал после «Аксель»")
        self.beep.setChecked(wake.get("beep", True))
        f.addRow(self.beep)
        self.auto_pause = QCheckBox("Не слушать, пока микрофон занят другой программой")
        self.auto_pause.setChecked(wake.get("auto_pause", True))
        f.addRow(self.auto_pause)
        lay.addWidget(voice)

        misc = QGroupBox("Команды")
        f2 = QFormLayout(misc)
        self.city = QLineEdit((cfg.get("weather") or {}).get("city") or "")
        self.city.setPlaceholderText("например, Москва")
        f2.addRow("Город для погоды", self.city)
        lay.addWidget(misc)

        win = QGroupBox("Окно")
        f3 = QVBoxLayout(win)
        self.start_min = QCheckBox("Запускать свёрнутым в трей")
        self.start_min.setChecked(gui.get("start_minimized", False))
        self.speak_typed = QCheckBox("Озвучивать ответы на команды, набранные текстом")
        self.speak_typed.setChecked(gui.get("speak_typed", True))
        self.autorun = QCheckBox("Запускать Axel вместе с Windows")
        self.autorun.setChecked(autostart.is_enabled())
        self.autorun.setEnabled(sys.platform == "win32")
        for w in (self.start_min, self.speak_typed, self.autorun):
            f3.addWidget(w)
        lay.addWidget(win)

        row = QHBoxLayout()
        edit = QPushButton("Открыть config.json")
        edit.setToolTip("Свои программы (apps) и свои команды (custom_commands)")
        edit.clicked.connect(self._open_config)
        row.addWidget(edit)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel("Микрофон, распознавание, голос и клавиши применяются после перезапуска Axel.")
        note.setObjectName("status")
        note.setWordWrap(True)
        lay.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Сохранить")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _open_config(self) -> None:
        path = str(self.config_path or DEFAULT_CONFIG_PATH)
        if sys.platform == "win32":
            os.startfile(path)  # type: ignore[attr-defined]

    def updates(self) -> dict:
        """Что изменить в config.json (только поля этого окна)."""
        hotkey = self.hotkey.text().strip().lower()
        return {
            "audio": {"device": self.mic.currentData()},
            "stt": {"engine": self.stt.currentData()},
            "tts": {"engine": self.tts.currentData(), "gender": self.gender.currentData()},
            "wakeword": {"hotkey": hotkey, "beep": self.beep.isChecked(),
                         "auto_pause": self.auto_pause.isChecked()},
            "weather": {"city": self.city.text().strip() or None},
            "gui": {"start_minimized": self.start_min.isChecked(),
                    "speak_typed": self.speak_typed.isChecked()},
        }

    def accept(self) -> None:
        hotkey = self.hotkey.text().strip()
        if hotkey:
            from core.hotkey import parse_hotkey
            try:
                parse_hotkey(hotkey)
            except ValueError as e:
                self.hotkey.setFocus()
                self.hotkey.setToolTip(str(e))
                self.hotkey.setStyleSheet("border-color: #e05252;")
                return
        upd = self.updates()
        old = {"device": self.cfg["audio"].get("device"), "stt": self.cfg["stt"].get("engine"),
               "tts": self.cfg["tts"].get("engine"),
               "gender": self.cfg["tts"].get("gender") or "male",
               "wake": {k: (self.cfg.get("wakeword") or {}).get(k) for k in ("hotkey", "beep", "auto_pause")}}
        new = {"device": upd["audio"]["device"], "stt": upd["stt"]["engine"], "tts": upd["tts"]["engine"],
               "gender": upd["tts"]["gender"], "wake": upd["wakeword"]}
        self.restart_needed = old != new
        save_config(upd, self.config_path)
        if sys.platform == "win32" and self.autorun.isChecked() != autostart.is_enabled():
            autostart.set_enabled(self.autorun.isChecked())
        super().accept()
