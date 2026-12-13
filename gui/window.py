"""Главное окно Axel."""
from __future__ import annotations

import html
import os
import sys
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QPlainTextEdit, QPushButton, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from commands import notes, reminders
from core import diaglog
from gui import theme

MAX_MESSAGES = 300
HINTS = ["который час", "какая погода", "напомни через 10 минут проверить чайник", "запиши заметку …",
         "сколько будет 15% от 2000", "сделай скриншот", "открой Telegram", "что ты умеешь"]


class StatusDot(QLabel):
    """Круг цвета состояния; пульсирует, пока Axel слушает."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(18, 18)
        self._color = theme.MUTED
        self._on = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._blink)
        self._paint()

    def set_state(self, state: str) -> None:
        self._color = theme.state_color(state)
        if state == "слушаю":
            self._timer.start(450)
        else:
            self._timer.stop()
            self._on = True
        self._paint()

    def _blink(self) -> None:
        self._on = not self._on
        self._paint()

    def _paint(self) -> None:
        color = self._color if self._on else theme.WINE
        self.setStyleSheet(f"background: {color}; border-radius: 9px;")


class MainWindow(QMainWindow):
    command_entered = Signal(str)     # текст из поля ввода
    listen_clicked = Signal()
    pause_clicked = Signal()
    settings_clicked = Signal()
    hide_requested = Signal()
    mini_clicked = Signal()           # показать/скрыть мини-окно
    lists_changed = Signal()          # заметки/напоминания поменялись (из любого потока)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Axel")
        self.setWindowIcon(theme.state_icon("ожидание"))
        self.resize(560, 680)
        self.setMinimumSize(420, 480)
        self._messages = 0

        root = QWidget()
        root.setObjectName("root")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        # шапка: значок состояния, название, статус, кнопки
        head = QHBoxLayout()
        self.dot = StatusDot()
        head.addWidget(self.dot)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("Axel")
        title.setObjectName("title")
        self.status = QLabel(theme.state_label("запуск"))
        self.status.setObjectName("status")
        titles.addWidget(title)
        titles.addWidget(self.status)
        head.addLayout(titles, 1)
        self.listen_btn = QPushButton("🎤 Слушать")
        self.listen_btn.setObjectName("primary")
        self.listen_btn.setToolTip("Начать слушать команду без слова «Аксель»")
        self.listen_btn.clicked.connect(self.listen_clicked)
        self.pause_btn = QPushButton("⏸ Пауза")
        self.pause_btn.setCheckable(True)
        self.pause_btn.setToolTip("Не слушать, пока не включишь снова (или «Аксель, слушай»)")
        self.pause_btn.clicked.connect(self.pause_clicked)
        mini_btn = QPushButton("◉")
        mini_btn.setToolTip("Мини-окно поверх всех окон")
        mini_btn.clicked.connect(self.mini_clicked)
        settings_btn = QPushButton("⚙")
        settings_btn.setToolTip("Настройки")
        settings_btn.clicked.connect(self.settings_clicked)
        for b in (self.listen_btn, self.pause_btn, mini_btn, settings_btn):
            head.addWidget(b)
        lay.addLayout(head)

        # вкладки
        self.tabs = QTabWidget()
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        self.tabs.addTab(self.chat, "Диалог")
        self.tabs.addTab(self._notes_tab(), "Заметки")
        self.tabs.addTab(self._reminders_tab(), "Напоминания")
        self.tabs.addTab(self._log_tab(), "Журнал")
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addWidget(self.tabs, 1)

        # ввод команды текстом
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Напиши команду, например: " + HINTS[0])
        self.input.returnPressed.connect(self._submit)
        send = QPushButton("Отправить")
        send.clicked.connect(self._submit)
        row.addWidget(self.input, 1)
        row.addWidget(send)
        lay.addLayout(row)
        self.setCentralWidget(root)

        self._hint = 0
        hint_timer = QTimer(self)
        hint_timer.timeout.connect(self._next_hint)
        hint_timer.start(8000)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.listen_clicked.emit)
        QShortcut(QKeySequence("Esc"), self, activated=self.hide_requested.emit)

        self.lists_changed.connect(self._refresh_lists)
        notes.on_change(self.lists_changed.emit)
        reminders.on_change(self.lists_changed.emit)
        self._refresh_lists()
        self.add_system("Привет! Скажи «Аксель» и команду, нажми «Слушать» или напиши команду ниже.")

    # ------------------------------------------------------------ вкладки

    def _notes_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        self.notes_list = QListWidget()
        self.notes_list.setWordWrap(True)
        v.addWidget(self.notes_list, 1)
        row = QHBoxLayout()
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Новая заметка")
        self.note_input.returnPressed.connect(self._add_note)
        add = QPushButton("Добавить")
        add.clicked.connect(self._add_note)
        delete = QPushButton("Удалить")
        delete.clicked.connect(self._delete_note)
        copy = QPushButton("Копировать")
        copy.clicked.connect(lambda: self._copy_selected(self.notes_list))
        for x in (self.note_input,):
            row.addWidget(x, 1)
        for b in (add, delete, copy):
            row.addWidget(b)
        v.addLayout(row)
        return w

    def _reminders_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        self.rem_list = QListWidget()
        self.rem_list.setWordWrap(True)
        v.addWidget(self.rem_list, 1)
        hint = QLabel("Добавить: «Аксель, напомни через 20 минут …» или «напомни в 19:30 …»")
        hint.setObjectName("status")
        hint.setWordWrap(True)
        v.addWidget(hint)
        row = QHBoxLayout()
        row.addStretch(1)
        delete = QPushButton("Удалить выбранное")
        delete.clicked.connect(self._delete_reminder)
        row.addWidget(delete)
        v.addLayout(row)
        return w

    def _log_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        info = QLabel("Журнал для разбора ошибок: что услышал Axel, какую команду выбрал и что ответил. "
                      "Если что-то работает не так, нажми «Скопировать» и отправь текст.")
        info.setObjectName("status")
        info.setWordWrap(True)
        v.addWidget(info)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log_view.setStyleSheet("font-family: Consolas, monospace; font-size: 9pt;")
        v.addWidget(self.log_view, 1)
        row = QHBoxLayout()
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
        v.addLayout(row)
        return w

    def _tab_changed(self, index: int) -> None:
        if self.tabs.tabText(index) == "Журнал":
            self.refresh_log()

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
        icon = "⌨" if source == "текст" else "🎤"
        tail = f' <span style="color:{theme.MUTED}">[{html.escape(extra)}]</span>' if extra else ""
        self._append(f'<p style="margin:6px 0"><span style="color:{theme.MUTED}">{self._time()} {icon} Ты:</span> '
                     f'{html.escape(text)}{tail}</p>')

    def add_axel(self, text: str) -> None:
        self._append(f'<p style="margin:6px 0"><span style="color:{theme.ACCENT_TEXT}; font-weight:600">{self._time()} Axel:</span> '
                     f'{html.escape(text)}</p>')

    def add_system(self, text: str) -> None:
        self._append(f'<p style="margin:6px 0; color:{theme.MUTED}"><i>{html.escape(text)}</i></p>')

    def set_state(self, state: str) -> None:
        self.dot.set_state(state)
        self.status.setText(theme.state_label(state))
        self.pause_btn.setChecked(state == "пауза")
        self.pause_btn.setText("▶ Продолжить" if state == "пауза" else "⏸ Пауза")
        self.setWindowIcon(theme.state_icon(state))

    def set_voice_available(self, ok: bool) -> None:
        self.listen_btn.setEnabled(ok)
        self.pause_btn.setEnabled(ok)

    def _submit(self) -> None:
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.command_entered.emit(text)

    def _next_hint(self) -> None:
        self._hint = (self._hint + 1) % len(HINTS)
        self.input.setPlaceholderText("Напиши команду, например: " + HINTS[self._hint])

    # ------------------------------------------------------------ заметки и напоминания

    def _refresh_lists(self) -> None:
        self.notes_list.clear()
        for i, n in reversed(list(enumerate(notes.load()))):
            item = QListWidgetItem(f"{n['text']}\n{n.get('time', '').replace('T', ' ')[:16]}")
            item.setData(Qt.UserRole, i)
            self.notes_list.addItem(item)
        self.rem_list.clear()
        for r in reminders.load():
            due = r["due"].replace("T", " ")[:16]
            item = QListWidgetItem(f"⏰ {due} — {r['text']}")
            item.setData(Qt.UserRole, r["id"])
            self.rem_list.addItem(item)
        self.tabs.setTabText(1, f"Заметки ({self.notes_list.count()})" if self.notes_list.count() else "Заметки")
        self.tabs.setTabText(2, f"Напоминания ({self.rem_list.count()})" if self.rem_list.count()
                             else "Напоминания")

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

    def _delete_reminder(self) -> None:
        item = self.rem_list.currentItem()
        if item is not None:
            reminders.remove(item.data(Qt.UserRole))

    def _copy_selected(self, lst: QListWidget) -> None:
        item = lst.currentItem()
        if item is not None:
            QGuiApplication.clipboard().setText(item.text().split("\n")[0])

    # ------------------------------------------------------------ журнал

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
