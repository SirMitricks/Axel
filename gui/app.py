"""Десктоп-приложение Axel: окно + иконка в трее + голосовой цикл в фоне.

Поток окна (Qt) и поток голоса (WakeLoop из main.run_assistant) общаются
сигналами Qt: голос шлёт события через GuiUI, окно отвечает через
loop.post / loop.toggle_pause / loop.request_activation — эти методы
можно вызывать из любого потока.
"""
from __future__ import annotations

import logging
import sys
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core import diaglog
from gui import theme
from gui.mini import MiniWindow
from gui.window import MainWindow

log = logging.getLogger(__name__)
SERVER_NAME = "axel-voice-assistant"


class Bridge(QObject):
    """Сигналы из потока голоса в поток окна."""
    state = Signal(str)
    heard = Signal(str, str, str)   # текст, источник, доп. текст (английская модель)
    reply = Signal(str, bool)       # текст, событие без команды (таймер, напоминание)
    ready = Signal()
    failed = Signal(str)
    stop = Signal()
    ui_action = Signal(str)
    speaking = Signal(bool)         # Axel говорит / замолчал


class GuiUI:
    """То же, что main.ConsoleUI, но события уходят в окно."""

    def __init__(self, bridge: Bridge):
        self.bridge = bridge
        self.loop = None
        self.speak = None

    def on_state(self, state) -> None:
        self.bridge.state.emit(state.value)

    def on_heard(self, text: str, alt: dict) -> None:
        self.bridge.heard.emit(text, "голос", alt.get("en", ""))

    def on_reply(self, reply) -> None:
        self.bridge.reply.emit(reply.text, bool(getattr(reply, "is_event", False)))

    def on_loop(self, loop, speak) -> None:
        self.loop, self.speak = loop, speak
        self.bridge.ready.emit()

    def on_stop(self) -> None:
        self.bridge.stop.emit()

    def on_speaking(self, on: bool) -> None:
        self.bridge.speaking.emit(on)


class AxelApp:
    def __init__(self, app: QApplication, cfg: dict, config_path=None, start_hidden: bool = False):
        self.app = app
        self.cfg = cfg
        self.config_path = config_path
        self.bridge = Bridge()
        self.ui = GuiUI(self.bridge)
        self.voice_ok = False
        self._tray_hint_shown = False

        self.window = MainWindow()
        self.window.set_voice_available(False)
        self.window.set_state("запуск")
        mini_opts = (cfg.get("gui") or {}).get("mini") or {}
        self.mini = MiniWindow(mini_opts)
        self.mini.set_state("запуск")
        self.mini.show_main.connect(self.show_window)
        self.mini.changed.connect(self._save_mini)
        self.tray = self._make_tray()

        b = self.bridge
        b.state.connect(self._on_state)
        b.heard.connect(lambda t, src, en: self.window.add_user(t, src, f"en: {en}" if en else ""))
        b.reply.connect(self._on_reply)
        b.ready.connect(self._on_ready)
        b.failed.connect(self._on_failed)
        b.stop.connect(self.quit)
        b.ui_action.connect(self._on_ui_action)
        b.speaking.connect(self.mini.set_speaking)

        w = self.window
        w.command_entered.connect(self.typed_command)
        w.listen_clicked.connect(self.listen)
        w.pause_clicked.connect(self.toggle_pause)
        w.settings_clicked.connect(self.open_settings)
        w.hide_requested.connect(self.hide_window)
        w.mini_clicked.connect(self.toggle_mini)

        from commands import ui as ui_commands
        ui_commands.set_handler(self.bridge.ui_action.emit)

        if not start_hidden:
            w.show()
        if mini_opts.get("visible"):
            self.mini.show()
        self._start_voice()

    # ------------------------------------------------------------ трей

    def _make_tray(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(theme.state_icon("запуск"), self.app)
        tray.setToolTip("Axel — запускаюсь")
        menu = QMenu()
        menu.addAction("Показать окно", self.show_window)
        self.listen_action = menu.addAction("Слушать команду", self.listen)
        self.pause_action = menu.addAction("Пауза", self.toggle_pause)
        self.mini_action = menu.addAction("Мини-окно", self.toggle_mini)
        menu.addSeparator()
        menu.addAction("Выход", self.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_clicked)
        self._tray_menu = menu  # держим ссылку, иначе меню удалит сборщик мусора
        tray.show()
        return tray

    def _tray_clicked(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.window.isVisible() and not self.window.isMinimized():
                self.hide_window()
            else:
                self.show_window()

    def toggle_mini(self) -> None:
        if self.mini.isVisible():
            self.mini.hide()
        else:
            if "x" not in ((self.cfg.get("gui") or {}).get("mini") or {}):
                # первый раз — в правый нижний угол экрана, над панелью задач
                geo = self.app.primaryScreen().availableGeometry()
                self.mini.move(geo.right() - self.mini.width() - 24, geo.bottom() - self.mini.height() - 24)
            self.mini.show()
            self.mini.raise_()
        self._save_mini({"visible": self.mini.isVisible()})

    def _save_mini(self, opts: dict) -> None:
        opts = dict(opts, visible=self.mini.isVisible())
        self.cfg.setdefault("gui", {}).setdefault("mini", {}).update(opts)
        try:
            from core.config import save_config
            save_config({"gui": {"mini": opts}}, self.config_path)
        except Exception as exc:
            diaglog.error("не сохранил мини-окно", exc)

    def show_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def hide_window(self) -> None:
        self.window.hide()
        if not self._tray_hint_shown and QSystemTrayIcon.supportsMessages():
            self._tray_hint_shown = True
            self.tray.showMessage("Axel", "Я в трее и продолжаю слушать. Выход — правой кнопкой по значку.",
                                  theme.state_icon("ожидание"), 4000)

    # ------------------------------------------------------------ голос

    def _start_voice(self) -> None:
        def run() -> None:
            import main
            try:
                code = main.run_assistant(self.cfg, ui=self.ui)
                if code and self.ui.loop is None:
                    self.bridge.failed.emit("не найдена модель распознавания (папка models)")
            except Exception as exc:  # окно остаётся рабочим для текстовых команд
                diaglog.error("голосовой режим не запустился", exc)
                self.bridge.failed.emit(f"{type(exc).__name__}: {exc}")

        threading.Thread(target=run, name="axel-voice", daemon=True).start()

    def _on_ready(self) -> None:
        self.voice_ok = True
        self.window.set_voice_available(True)
        diaglog.event("ОКНО: голосовой цикл запущен")

    def _on_failed(self, why: str) -> None:
        self.voice_ok = False
        self.window.set_voice_available(False)
        self._on_state("без голоса")
        self.window.add_system(f"Голос не запустился: {why}. Команды можно писать текстом.")

    def _on_state(self, state: str) -> None:
        self.window.set_state(state)
        self.mini.set_state(state)
        self.tray.setIcon(theme.state_icon(state))
        self.tray.setToolTip(f"Axel — {theme.state_label(state)}")
        self.pause_action.setText("Продолжить" if state == "пауза" else "Пауза")

    def _on_reply(self, text: str, is_event: bool = False) -> None:
        self.window.add_axel(text)
        if is_event and not self.window.isVisible() and QSystemTrayIcon.supportsMessages():
            # напоминание или таймер, пока окно спрятано
            self.tray.showMessage("Axel", text, theme.state_icon("ожидание"), 6000)

    def listen(self) -> None:
        if self.ui.loop is not None:
            self.ui.loop.request_activation()

    def toggle_pause(self) -> None:
        if self.ui.loop is not None:
            self.ui.loop.toggle_pause()

    def typed_command(self, text: str) -> None:
        """Команда, набранная в поле ввода: тот же dispatcher, что и для голоса."""
        self.window.add_user(text, "текст")
        speak_typed = (self.cfg.get("gui") or {}).get("speak_typed", True)

        def handle() -> None:
            import main
            from core import dispatcher
            if main.is_stop(text.lower(), {}):
                self.bridge.stop.emit()
                return
            reply = dispatcher.respond(text, source="текст")
            self.bridge.reply.emit(reply.text, False)
            if speak_typed and self.ui.speak is not None and reply.to_speak:
                try:
                    self.ui.speak(reply.to_speak, reply.lang)
                except Exception as exc:
                    diaglog.error("синтез речи", exc)

        if self.ui.loop is not None:
            self.ui.loop.post(handle)   # в потоке голоса: не перебивает речь и вопросы
        else:
            threading.Thread(target=handle, daemon=True).start()

    # ------------------------------------------------------------ команды окну голосом

    def _on_ui_action(self, action: str) -> None:
        if action == "show":
            self.show_window()
        elif action == "hide":
            self.hide_window()
        elif action == "settings":
            self.show_window()
            self.open_settings()

    def open_settings(self) -> None:
        from core.config import load_config
        from gui.settings import SettingsDialog
        dlg = SettingsDialog(self.cfg, self.config_path, self.window)
        if dlg.exec():
            self.cfg.update(load_config(self.config_path))
            if dlg.restart_needed:
                self.window.add_system("Настройки сохранены. Микрофон, голос и распознавание "
                                       "поменяются после перезапуска Axel (Выход в трее и запуск заново).")
            else:
                self.window.add_system("Настройки сохранены.")

    def quit(self) -> None:
        diaglog.event("ОКНО: выход")
        if self.ui.loop is not None:
            self.ui.loop.stop()
        self.tray.hide()
        self.mini.hide()
        self.app.quit()


def _already_running() -> bool:
    """Второй запуск: просим первый показать окно и выходим."""
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def run_gui(cfg: dict, config_path=None, start_hidden: bool | None = None) -> int:
    if sys.platform == "win32":
        try:  # своя иконка на панели задач, а не значок Python
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Axel.VoiceAssistant")
        except Exception:
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Axel")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(theme.QSS)
    app._axel_titlebar = theme.DarkTitlebarFilter(app)
    app.installEventFilter(app._axel_titlebar)
    app.setWindowIcon(theme.state_icon("ожидание"))
    if _already_running():
        return 0
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    diaglog.setup(cfg, "окно")
    if start_hidden is None:
        start_hidden = (cfg.get("gui") or {}).get("start_minimized", False)
    axel = AxelApp(app, cfg, config_path, start_hidden=start_hidden)

    def on_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.readyRead.connect(axel.show_window)

    server.newConnection.connect(on_connection)
    app._axel = axel  # не даём сборщику мусора удалить
    return app.exec()
