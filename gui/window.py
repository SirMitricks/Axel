"""Главное окно Axel в стиле «Бенто»: плитки-виджеты вокруг большой красной плитки с голосом.

Слева — голос и последние реплики, в середине — погода и напоминания,
справа — заметки, быстрый запуск программ и нагрузка компьютера.
"""
from __future__ import annotations

import html
import os
import sys
import threading
from datetime import date, datetime, timedelta

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QPlainTextEdit,
                               QPushButton, QSizePolicy, QTextBrowser, QVBoxLayout, QWidget)

from commands import notes, reminders
from core import diaglog
from gui import theme
from gui.bento import HeroTile, Meter, MicButton, Pill, StatusChip, Tile, Wave, letter_badge, ring_bullet

MAX_MESSAGES = 300
HINTS = ["какая погода", "напомни через 10 минут проверить чайник", "запиши заметку …",
         "сколько будет 15% от 2000", "сделай скриншот", "открой Telegram", "что ты умеешь"]
QUICK_APPS = ["telegram", "steam", "discord", "vscode"]
WEATHER_EVERY_MS = 30 * 60 * 1000
SYSTEM_EVERY_MS = 3000

WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
          "октября", "ноября", "декабря"]

# состояние → (заголовок главной плитки, вторая строка бледнее, подпись у кнопки, вторая подпись)
HERO = {
    "ожидание": ("Скажи\n«Аксель»", "", "или нажми", "Ctrl+L"),
    "слушаю": ("Говори,", "я слушаю…", "", ""),
    "выполняю": ("Выполняю", "", "", ""),
    "пауза": ("На паузе", "", "голос выключен", "«Аксель, слушай» или ▶"),
    "микрофон занят": ("Микрофон", "занят", "жду, пока", "он освободится"),
    "запуск": ("Запускаюсь…", "", "секунду", ""),
    "без голоса": ("Пиши", "текстом", "голос недоступен", "поле — сверху"),
}
CHIP = {
    "ожидание": "Жду «Аксель»", "слушаю": "Слушаю", "выполняю": "Выполняю", "пауза": "На паузе",
    "микрофон занят": "Микрофон занят", "запуск": "Запускаюсь", "без голоса": "Без голоса",
}


def today_text(d: date | None = None) -> str:
    """«суббота, 20 декабря»."""
    d = d or date.today()
    return f"{WEEKDAYS[d.weekday()]}, {d.day} {MONTHS[d.month - 1]}"


def temp_text(n: int) -> str:
    """-4 → «−4°» (настоящий минус, как в макете)."""
    return f"−{abs(n)}°" if n < 0 else f"{n}°"


def day_word(d: date, today: date | None = None) -> str:
    today = today or date.today()
    if d == today:
        return "Сегодня"
    if d == today + timedelta(days=1):
        return "Завтра"
    return f"{d.day} {MONTHS[d.month - 1]}"


def icon_button(name: str, tip: str) -> QPushButton:
    b = QPushButton()
    b.setObjectName("iconButton")
    b.setFixedSize(40, 40)
    b.setIcon(theme.line_icon(name, "#A9A2A4", 18))
    b.setIconSize(QSize(18, 18))
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


class LogDialog(QDialog):
    """Журнал для разбора ошибок (раньше был вкладкой)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Axel — журнал")
        self.resize(760, 520)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(12)
        info = QLabel("Что услышал Axel, какую команду выбрал и что ответил. "
                      "Если что-то работает не так, нажми «Скопировать» и отправь текст.")
        info.setObjectName("muted")
        info.setWordWrap(True)
        v.addWidget(info)
        frame = Tile()
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.view.setStyleSheet('font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px;')
        frame.body.addWidget(self.view)
        v.addWidget(frame, 1)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(8)
        v.addLayout(self.buttons)


class MainWindow(QMainWindow):
    command_entered = Signal(str)     # текст из поля ввода или кнопки быстрого запуска
    listen_clicked = Signal()
    pause_clicked = Signal()
    settings_clicked = Signal()
    hide_requested = Signal()
    lists_changed = Signal()          # заметки/напоминания поменялись (из любого потока)
    weather_loaded = Signal(object)   # dict, None (город не задан) или str (ошибка)

    def __init__(self, quick_apps: list[str] | None = None):
        super().__init__()
        self.setWindowTitle("Axel")
        self.setWindowIcon(theme.state_icon("ожидание"))
        self.resize(1000, 660)
        self.setMinimumSize(880, 600)
        self._messages = 0
        self._state = "запуск"
        self._last_heard = ""
        self._weather_started = False
        theme.load_fonts()

        root = QWidget()
        root.setObjectName("root")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(14)
        lay.addLayout(self._top_bar())

        grid = QHBoxLayout()
        grid.setSpacing(12)
        lay.addLayout(grid, 1)

        col1 = QVBoxLayout()
        col1.setSpacing(12)
        col1.addWidget(self._hero(), 0)
        self.dialog_tile = self._dialog_tile()
        col1.addWidget(self.dialog_tile, 1)
        c1 = QWidget()
        c1.setFixedWidth(360)
        c1.setLayout(col1)
        col1.setContentsMargins(0, 0, 0, 0)

        self.col2 = QWidget()
        self.col2.setFixedWidth(280)
        col2 = QVBoxLayout(self.col2)
        col2.setContentsMargins(0, 0, 0, 0)
        col2.setSpacing(12)
        col2.addWidget(self._weather_tile(), 0)
        col2.addWidget(self._reminders_tile(), 1)

        self.col3 = QWidget()
        col3 = QVBoxLayout(self.col3)
        col3.setContentsMargins(0, 0, 0, 0)
        col3.setSpacing(12)
        col3.addWidget(self._notes_tile(), 1)
        col3.addWidget(self._apps_tile(quick_apps or QUICK_APPS), 0)
        col3.addWidget(self._system_tile(), 0)

        grid.addWidget(c1)
        grid.addWidget(self.col2)
        grid.addWidget(self.col3, 1)
        self.setCentralWidget(root)

        # пока Axel слушает, остальные плитки приглушены — внимание на голосе
        self._dimmed = []
        for w in (self.dialog_tile, self.col2, self.col3):
            eff = QGraphicsOpacityEffect(w)
            eff.setOpacity(0.38)
            eff.setEnabled(False)
            w.setGraphicsEffect(eff)
            self._dimmed.append(eff)

        self.log = LogDialog(self)
        self.log_view = self.log.view
        self._log_buttons()

        self._hint = 0
        hint_timer = QTimer(self)
        hint_timer.timeout.connect(self._next_hint)
        hint_timer.start(8000)
        clock = QTimer(self)
        clock.timeout.connect(self._tick_minute)
        clock.start(60_000)
        self._sys_timer = QTimer(self)
        self._sys_timer.timeout.connect(self.refresh_system)
        self._weather_timer = QTimer(self)
        self._weather_timer.timeout.connect(self.refresh_weather)

        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.listen_clicked.emit)
        QShortcut(QKeySequence("Esc"), self, activated=self.hide_requested.emit)

        self.lists_changed.connect(self._refresh_lists)
        self.weather_loaded.connect(self._show_weather)
        notes.on_change(self.lists_changed.emit)
        reminders.on_change(self.lists_changed.emit)
        self._refresh_lists()
        self._show_weather(None)
        self.set_state("запуск")
        self.add_system("Привет! Скажи «Аксель» и команду, нажми на микрофон или напиши команду сверху.")

    # ------------------------------------------------------------ шапка

    def _top_bar(self) -> QHBoxLayout:
        top = QHBoxLayout()
        top.setContentsMargins(6, 0, 0, 0)
        top.setSpacing(14)
        brand = QLabel("axel")
        brand.setObjectName("brand")
        top.addWidget(brand)
        from core.version import VERSION_LABEL
        self.version_label = QLabel(VERSION_LABEL)
        self.version_label.setStyleSheet(f"color: {theme.ACCENT_TEXT}; background: rgba(229, 30, 27, 30);"
                                         " border-radius: 10px; padding: 0 8px; font-size: 11px; font-weight: 500;")
        self.version_label.setFixedHeight(20)
        self.version_label.setAlignment(Qt.AlignCenter)
        top.addWidget(self.version_label, 0, Qt.AlignVCenter)
        self.date_label = QLabel(today_text())
        self.date_label.setObjectName("date")
        top.addWidget(self.date_label, 1)

        self.input_frame = Pill()
        self.input_frame.setFixedSize(360, 40)
        row = QHBoxLayout(self.input_frame)
        row.setContentsMargins(16, 0, 6, 0)
        row.setSpacing(6)
        self.input = QLineEdit()
        self.input.setObjectName("bare")
        self.input.setPlaceholderText("Спроси или прикажи…")
        self.input.returnPressed.connect(self._submit)
        self.input.installEventFilter(self)
        send = QPushButton()
        send.setObjectName("iconButton")
        send.setStyleSheet("QPushButton#iconButton { background: transparent; border-radius: 15px; }"
                           "QPushButton#iconButton:hover { background: rgba(255, 255, 255, 20); }")
        send.setFixedSize(30, 30)
        send.setIcon(theme.line_icon("arrow-right", theme.MUTED, 16))
        send.setToolTip("Отправить (Enter)")
        send.setCursor(Qt.PointingHandCursor)
        send.clicked.connect(self._submit)
        row.addWidget(self.input, 1)
        row.addWidget(send)
        top.addWidget(self.input_frame)

        self.pause_btn = icon_button("pause", "Пауза: не слушать, пока не включишь снова (или «Аксель, слушай»)")
        self.pause_btn.setCheckable(True)
        self.pause_btn.clicked.connect(self.pause_clicked)
        log_btn = icon_button("log", "Журнал: что услышал и что ответил Axel")
        log_btn.clicked.connect(self.open_log)
        settings_btn = icon_button("sliders", "Настройки")
        settings_btn.clicked.connect(self.settings_clicked)
        for b in (self.pause_btn, log_btn, settings_btn):
            top.addWidget(b)
        return top

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if obj is self.input and event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.input_frame.setProperty("focused", event.type() == QEvent.FocusIn)
            self.input_frame.update()
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------ плитки

    def _hero(self) -> QWidget:
        self.hero = HeroTile()
        self.hero.setFixedHeight(330)
        v = QVBoxLayout(self.hero)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(0)
        chip_row = QHBoxLayout()
        self.chip = StatusChip()
        chip_row.addWidget(self.chip)
        chip_row.addStretch(1)
        v.addLayout(chip_row)
        v.addStretch(1)
        self.hero_title = QLabel()
        self.hero_title.setWordWrap(True)
        self.hero_title.setTextFormat(Qt.RichText)
        v.addWidget(self.hero_title)
        v.addStretch(1)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.listen_btn = MicButton()
        self.listen_btn.setToolTip("Слушать команду без слова «Аксель» (Ctrl+L)")
        self.listen_btn.clicked.connect(self.listen_clicked)
        bottom.addWidget(self.listen_btn)
        hints = QVBoxLayout()
        hints.setSpacing(2)
        self.hero_hint = QLabel()
        self.hero_hint.setStyleSheet("color: rgba(255, 255, 255, 180); font-size: 13px;")
        self.hero_key = QLabel()
        self.hero_key.setStyleSheet("color: white; font-size: 14px; font-weight: 600;")
        hints.addStretch(1)
        hints.addWidget(self.hero_hint)
        hints.addWidget(self.hero_key)
        hints.addStretch(1)
        self.hero_hints = QWidget()
        self.hero_hints.setLayout(hints)
        hints.setContentsMargins(0, 0, 0, 0)
        bottom.addWidget(self.hero_hints, 1)
        self.wave = Wave()
        self.wave.hide()
        bottom.addWidget(self.wave, 1)
        v.addLayout(bottom)
        # «статус» — подпись состояния целиком (для трея и тестов); на плитке — короткая
        self.status = QLabel()
        self.status.hide()
        return self.hero

    def _dialog_tile(self) -> Tile:
        t = Tile("Последнее")
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.chat.setFrameShape(QFrame.NoFrame)
        t.body.addWidget(self.chat, 1)
        return t

    def _weather_tile(self) -> Tile:
        t = Tile("Погода")
        t.setFixedHeight(250)
        refresh = QPushButton()
        refresh.setObjectName("iconButton")
        refresh.setStyleSheet("QPushButton#iconButton { background: transparent; border-radius: 13px; }"
                              "QPushButton#iconButton:hover { background: rgba(255, 255, 255, 20); }")
        refresh.setFixedSize(26, 26)
        refresh.setIcon(theme.line_icon("cloud", theme.MUTED, 18))
        refresh.setIconSize(QSize(18, 18))
        refresh.setToolTip("Обновить погоду")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_weather)
        t.head.addWidget(refresh)
        self.weather_title = t.title
        self.weather_temp = QLabel("—")
        self.weather_temp.setObjectName("big")
        self.weather_temp.setStyleSheet(theme.head_css(64, theme.TEXT, -3))
        self.weather_text = QLabel()
        self.weather_text.setObjectName("muted")
        self.weather_text.setWordWrap(True)
        self.weather_text.setStyleSheet("font-size: 14px;")
        t.body.addWidget(self.weather_temp)
        t.body.addWidget(self.weather_text)
        t.body.addStretch(1)
        return t

    def _reminders_tile(self) -> Tile:
        t = Tile("Напоминания", icon="bell")
        self.rem_day = QLabel()
        self.rem_day.setObjectName("dim")
        self.rem_time = QLabel()
        self.rem_time.setStyleSheet(theme.head_css(36, theme.ACCENT_TEXT, -2))
        self.rem_text = QLabel()
        self.rem_text.setWordWrap(True)
        self.rem_next = QWidget()
        nv = QVBoxLayout(self.rem_next)
        nv.setContentsMargins(0, 0, 0, 0)
        nv.setSpacing(4)
        nv.addWidget(self.rem_day)
        nv.addWidget(self.rem_time)
        nv.addWidget(self.rem_text)
        self.rem_next.setContextMenuPolicy(Qt.CustomContextMenu)
        self.rem_next.customContextMenuRequested.connect(self._next_reminder_menu)
        t.body.addWidget(self.rem_next)
        self.rem_line = QFrame()
        self.rem_line.setFixedHeight(1)
        self.rem_line.setStyleSheet("background: rgba(255, 255, 255, 18);")
        t.body.addWidget(self.rem_line)
        self.rem_list = QListWidget()
        self.rem_list.setWordWrap(True)
        self.rem_list.setStyleSheet(f"color: {theme.MUTED}; font-size: 13px;")
        self.rem_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.rem_list.customContextMenuRequested.connect(self._reminder_menu)
        t.body.addWidget(self.rem_list, 1)
        self.rem_empty = QLabel("Пока пусто. Скажи «Аксель, напомни через 20 минут …» "
                                "или «напомни в 19:30 …».")
        self.rem_empty.setObjectName("dim")
        self.rem_empty.setWordWrap(True)
        t.body.addWidget(self.rem_empty)
        t.body.addStretch(0)
        return t

    def _notes_tile(self) -> Tile:
        t = Tile("Заметки")
        self.notes_title = t.title
        self.notes_list = QListWidget()
        self.notes_list.setWordWrap(True)
        self.notes_list.setIconSize(QSize(16, 16))
        self.notes_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.notes_list.customContextMenuRequested.connect(self._note_menu)
        QShortcut(QKeySequence.Delete, self.notes_list, activated=self._delete_note)
        t.body.addWidget(self.notes_list, 1)
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Новая заметка — Enter")
        self.note_input.returnPressed.connect(self._add_note)
        t.body.addWidget(self.note_input)
        return t

    def _apps_tile(self, keys: list[str]) -> Tile:
        t = Tile("Быстрый запуск")
        grid = QGridLayout()
        grid.setSpacing(8)
        self.app_buttons: list[QPushButton] = []
        try:
            from commands.apps import load_apps
            apps = load_apps()
        except Exception as exc:
            diaglog.error("быстрый запуск: список программ", exc)
            apps = {}
        shown = [(k, apps[k]) for k in keys if k in apps][:4]
        for i, (_key, app) in enumerate(shown):
            name = app.get("title_en") or app["title"]
            b = QPushButton(name)
            b.setObjectName("app")
            b.setIcon(letter_badge(name, self.devicePixelRatioF()))
            b.setIconSize(QSize(26, 26))
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"Открыть {name}")
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(lambda _=False, title=app["title"]: self.command_entered.emit(f"открой {title}"))
            grid.addWidget(b, i // 2, i % 2)
            self.app_buttons.append(b)
        t.body.addLayout(grid)
        if not shown:
            t.hide()
        return t

    def _system_tile(self) -> Tile:
        t = Tile("Система")
        t.body.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.meters: dict[str, tuple[QLabel, Meter]] = {}
        for name in ("CPU", "RAM"):
            col = QVBoxLayout()
            col.setSpacing(6)
            head = QHBoxLayout()
            label = QLabel(name)
            label.setObjectName("muted")
            value = QLabel("—")
            value.setStyleSheet(theme.head_css(13, theme.TEXT))
            head.addWidget(label)
            head.addStretch(1)
            head.addWidget(value)
            meter = Meter()
            col.addLayout(head)
            col.addWidget(meter)
            row.addLayout(col, 1)
            self.meters[name] = (value, meter)
        t.body.addLayout(row)
        return t

    # ------------------------------------------------------------ показ / скрытие

    def showEvent(self, e) -> None:  # noqa: N802 (Qt)
        super().showEvent(e)
        self.refresh_system()
        self._sys_timer.start(SYSTEM_EVERY_MS)
        self._tick_minute()
        if not self._weather_started:      # погоду грузим при первом показе окна, не при запуске в трей
            self._weather_started = True
            self.refresh_weather()
            self._weather_timer.start(WEATHER_EVERY_MS)

    def hideEvent(self, e) -> None:  # noqa: N802 (Qt)
        super().hideEvent(e)
        self._sys_timer.stop()         # в трее окно не тратит процессор

    def _tick_minute(self) -> None:
        self.date_label.setText(today_text())
        self._refresh_lists()          # «Сегодня/Завтра» у напоминаний после полуночи

    # ------------------------------------------------------------ диалог

    def _append(self, html_text: str) -> None:
        self._messages += 1
        if self._messages > MAX_MESSAGES:
            self.chat.clear()
            self._messages = 1
        self.chat.append(html_text)
        sb = self.chat.verticalScrollBar()
        sb.setValue(sb.maximum())

    @staticmethod
    def _time() -> str:
        return datetime.now().strftime("%H:%M")

    def add_user(self, text: str, source: str = "голос", extra: str = "") -> None:
        if source != "текст":
            self._last_heard = text
        mark = "⌨ " if source == "текст" else ""
        tail = f' <span style="color:{theme.DIM}">[{html.escape(extra)}]</span>' if extra else ""
        self._append(f'<p style="margin-top:10px; margin-bottom:0"><span style="color:{theme.DIM}">{mark}</span>'
                     f'<span style="color:{theme.TEXT}; font-weight:500">{html.escape(text)}</span>'
                     f'&nbsp;&nbsp;<span style="color:{theme.DIM}; font-size:12px">{self._time()}</span>{tail}</p>')

    def add_axel(self, text: str) -> None:
        self._append(f'<p style="margin-top:2px; margin-bottom:0; color:{theme.MUTED}">{html.escape(text)}</p>')

    def add_system(self, text: str) -> None:
        self._append(f'<p style="margin-top:10px; margin-bottom:0; color:#C9A27E">{html.escape(text)}</p>')

    # ------------------------------------------------------------ состояние

    def set_state(self, state: str) -> None:
        self._state = state
        listening = state == "слушаю"
        self.status.setText(theme.state_label(state))
        self.chip.label.setText(CHIP.get(state, theme.state_label(state)))
        self.chip.set_dot("#FFFFFF" if listening else "#E8A33D" if state == "микрофон занят" else "#FFB3AD")
        self.hero.set_listening(listening)
        self.listen_btn.set_active(listening)
        self.listen_btn.setToolTip("Перестать слушать и ждать «Аксель» (Ctrl+L)" if listening else
                                   "Слушать команду без слова «Аксель» (Ctrl+L)")
        self._set_hero_text(state)
        moving = state in ("слушаю", "выполняю")
        self.wave.setVisible(moving)
        self.hero_hints.setVisible(not moving)
        self.wave.set_state(state)
        for eff in self._dimmed:
            eff.setEnabled(listening)
        paused = state == "пауза"
        self.pause_btn.setChecked(paused)
        self.pause_btn.setIcon(theme.line_icon("play" if paused else "pause",
                                               theme.ACCENT_TEXT if paused else "#A9A2A4", 18))
        self.pause_btn.setToolTip("Продолжить слушать" if paused else
                                  "Пауза: не слушать, пока не включишь снова (или «Аксель, слушай»)")
        self.setWindowIcon(theme.state_icon(state))

    def _set_hero_text(self, state: str) -> None:
        main, faded, hint, key = HERO.get(state, (theme.state_label(state), "", "", ""))
        if state == "выполняю" and self._last_heard:
            main, faded = self._last_heard, ""
        size = 34 if len(main) <= 16 else 28 if len(main) <= 40 else 22
        body = html.escape(main).replace("\n", "<br>")
        if faded:
            body += f'<br><span style="color:#F2A7A2">{html.escape(faded)}</span>'
        self.hero_title.setText(f'<div style="font-family:\'{theme.HEAD}\'; font-size:{size}px; font-weight:500;'
                                f' color:white; line-height:115%">{body}</div>')
        self.hero_hint.setText(hint)
        self.hero_key.setText(key)
        self.hero_hint.setVisible(bool(hint))
        self.hero_key.setVisible(bool(key))

    def set_voice_available(self, ok: bool) -> None:
        self.listen_btn.setEnabled(ok)
        self.pause_btn.setEnabled(ok)

    def _submit(self) -> None:
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.command_entered.emit(text)

    def _next_hint(self) -> None:
        self._hint = (self._hint + 1) % (len(HINTS) + 1)
        self.input.setPlaceholderText("Спроси или прикажи…" if self._hint == len(HINTS)
                                      else "например: " + HINTS[self._hint])

    # ------------------------------------------------------------ погода

    def refresh_weather(self) -> None:
        def run() -> None:
            from commands import weather
            try:
                result = weather.snapshot()
            except ValueError as exc:
                result = str(exc)
            except Exception as exc:  # нет сети, сервер не ответил
                diaglog.error("плитка погоды", exc)
                result = "нет связи с сервером погоды"
            self.weather_loaded.emit(result)

        threading.Thread(target=run, name="axel-weather", daemon=True).start()

    def _show_weather(self, data) -> None:
        if isinstance(data, dict):
            self.weather_title.setText(data["city"])
            self.weather_temp.setText(temp_text(data["temp"]))
            lines = [f"{data['sky'].capitalize()}, ветер {data['wind']} м/с".lstrip(", "),
                     f"днём {temp_text(data['hi'])}, ночью {temp_text(data['lo'])}"]
            if data.get("precip") is not None and data["precip"] >= 50:
                lines.append(f"осадки {data['precip']}% — возьми зонт")
            self.weather_text.setText("\n".join(lines))
        elif isinstance(data, str):     # ошибка: старые цифры оставляем, пишем, что не обновилось
            if self.weather_temp.text() == "—":
                self.weather_text.setText(data.capitalize())
            else:
                self.weather_text.setToolTip(f"Не обновилось: {data}")
        else:
            self.weather_title.setText("Погода")
            self.weather_temp.setText("—")
            self.weather_text.setText("Город не задан. Спроси «какая погода в Казани» "
                                      "или укажи город в настройках.")

    # ------------------------------------------------------------ система

    def refresh_system(self) -> None:
        cpu = ram = None
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent
        except ImportError:
            try:
                from commands.system import _memory
                mem = _memory()
                if mem:
                    ram = mem[0] / mem[1] * 100
            except Exception:
                pass
        for name, val in (("CPU", cpu), ("RAM", ram)):
            label, meter = self.meters[name]
            label.setText("—" if val is None else f"{round(val)}%")
            meter.set_value(val or 0)

    # ------------------------------------------------------------ заметки и напоминания

    def _refresh_lists(self) -> None:
        self.notes_list.clear()
        bullet = ring_bullet(self.devicePixelRatioF())
        for i, n in reversed(list(enumerate(notes.load()))):
            item = QListWidgetItem(bullet, n["text"])
            item.setToolTip(n.get("time", "").replace("T", " ")[:16])
            item.setData(Qt.UserRole, i)
            self.notes_list.addItem(item)
        count = self.notes_list.count()
        self.notes_title.setText(f"Заметки · {count}" if count else "Заметки")
        if not count:
            item = QListWidgetItem("Пусто. Скажи «Аксель, запиши …» или напиши ниже.")
            item.setFlags(Qt.NoItemFlags)
            item.setForeground(Qt.gray)
            item.setData(Qt.UserRole, -1)
            self.notes_list.addItem(item)

        items = reminders.load()
        self.rem_list.clear()
        self._next_reminder = items[0]["id"] if items else None
        if items:
            due = datetime.fromisoformat(items[0]["due"])
            self.rem_day.setText(day_word(due.date()))
            self.rem_time.setText(due.strftime("%H:%M"))
            self.rem_text.setText(items[0]["text"])
        for r in items[1:]:
            due = datetime.fromisoformat(r["due"])
            item = QListWidgetItem(f"{day_word(due.date())} {due:%H:%M} · {r['text']}")
            item.setData(Qt.UserRole, r["id"])
            self.rem_list.addItem(item)
        self.rem_next.setVisible(bool(items))
        self.rem_line.setVisible(len(items) > 1)
        self.rem_list.setVisible(len(items) > 1)
        self.rem_empty.setVisible(not items)

    def notes_count(self) -> int:
        return sum(1 for i in range(self.notes_list.count()) if self.notes_list.item(i).data(Qt.UserRole) >= 0)

    def _add_note(self) -> None:
        text = self.note_input.text().strip()
        if text:
            self.note_input.clear()
            notes.add(text)

    def _delete_note(self) -> None:
        item = self.notes_list.currentItem()
        if item is None:
            return
        items = notes.load()
        idx = item.data(Qt.UserRole)
        if 0 <= idx < len(items):
            items.pop(idx)
            notes.save(items)

    def _note_menu(self, pos) -> None:
        item = self.notes_list.itemAt(pos)
        if item is None or item.data(Qt.UserRole) < 0:
            return
        self.notes_list.setCurrentItem(item)
        menu = QMenu(self)
        menu.addAction("Копировать", lambda: self._copy_selected(self.notes_list))
        menu.addAction("Удалить", self._delete_note)
        menu.exec(self.notes_list.viewport().mapToGlobal(pos))

    def _delete_reminder(self) -> None:
        item = self.rem_list.currentItem()
        if item is not None:
            reminders.remove(item.data(Qt.UserRole))

    def _reminder_menu(self, pos) -> None:
        item = self.rem_list.itemAt(pos)
        if item is None:
            return
        self.rem_list.setCurrentItem(item)
        menu = QMenu(self)
        menu.addAction("Удалить напоминание", self._delete_reminder)
        menu.exec(self.rem_list.viewport().mapToGlobal(pos))

    def _next_reminder_menu(self, pos) -> None:
        if not self._next_reminder:
            return
        rid = self._next_reminder
        menu = QMenu(self)
        menu.addAction("Удалить напоминание", lambda: reminders.remove(rid))
        menu.exec(self.rem_next.mapToGlobal(pos))

    def _copy_selected(self, lst: QListWidget) -> None:
        item = lst.currentItem()
        if item is not None:
            QGuiApplication.clipboard().setText(item.text())

    # ------------------------------------------------------------ журнал

    def _log_buttons(self) -> None:
        row = self.log.buttons
        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self.refresh_log)
        copy = QPushButton("Скопировать")
        copy.setObjectName("primary")
        copy.clicked.connect(self._copy_log)
        open_file = QPushButton("Открыть файл")
        open_file.clicked.connect(lambda: self._open_path(diaglog.path()))
        open_dir = QPushButton("Папка")
        open_dir.clicked.connect(lambda: self._open_path(diaglog.path().parent))
        for b in (refresh, copy, open_file, open_dir):
            row.addWidget(b)
        row.addStretch(1)

    def open_log(self) -> None:
        self.refresh_log()
        self.log.show()
        self.log.raise_()
        self.log.activateWindow()

    def refresh_log(self) -> None:
        self.log_view.setPlainText(diaglog.tail(400) or "Журнал пока пуст.")
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _copy_log(self) -> None:
        QGuiApplication.clipboard().setText(diaglog.tail(400))
        self.add_system("Журнал скопирован, можно вставить в сообщение.")

    @staticmethod
    def _open_path(path) -> None:
        if sys.platform == "win32" and os.path.exists(path):
            os.startfile(str(path))  # type: ignore[attr-defined]

    # ------------------------------------------------------------ закрытие → трей

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt)
        event.ignore()
        self.hide_requested.emit()
