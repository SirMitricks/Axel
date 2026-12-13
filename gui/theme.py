"""Цвета, стиль окна и значки. Значок Axel — gui/icons/axel.svg (нарисован в Figma)."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

# Палитра Nita: графит + бордово-красные акценты.
GRAPHITE = "#282F32"     # панели
SLATE = "#4D474F"        # рамки, наведение, второстепенное
WINE = "#371211"         # тёмно-бордовый: выделение, фон активного
BORDEAUX = "#7D1416"     # бордовый: нажатие, рамки акцента
RED = "#C0191F"          # красный: главные кнопки, индикаторы
BRIGHT_RED = "#E51E1B"   # ярко-красный: наведение, «слушаю»

BG = "#0E1112"           # фон окна HUD: почти чёрный графит с сеткой
GRID = "#1A2022"         # линии сетки фона
PANEL_BG = "#141A1C"     # фон панелей
PANEL = GRAPHITE
FIELD = "#20262A"        # поля ввода
BUTTON = "#353B40"       # обычные кнопки
TEXT = "#EDE9EB"         # основной текст (контраст 11:1 на панели)
MUTED = "#A8A2AA"        # подписи (5.4:1 на панели)
ACCENT = RED
ACCENT_TEXT = "#FF6B63"  # красный для текста на тёмном (4.9:1 — читается, в отличие от E51E1B)

ICONS = Path(__file__).parent / "icons"
APP_SVG = ICONS / "axel.svg"
_CHECK = (ICONS / "check.svg").as_posix()
_ARROW = (ICONS / "arrow.svg").as_posix()
FONTS = Path(__file__).parent / "fonts"
MONO = "JetBrains Mono"   # шрифт всего окна; лежит в gui/fonts, ставить в систему не нужно
_fonts_loaded = False


def load_fonts() -> None:
    """Подключить встроенный JetBrains Mono (один раз, после создания QApplication)."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    from PySide6.QtGui import QFontDatabase
    for f in sorted(FONTS.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    _fonts_loaded = True


def hud_label(state: str) -> str:
    """Короткая подпись под кольцом: [ СЛУШАЮ ]."""
    return HUD_LABELS.get(state, state.upper())

HUD_LABELS = {
    "ожидание": "ЖДУ «АКСЕЛЬ»", "слушаю": "СЛУШАЮ", "выполняю": "ВЫПОЛНЯЮ", "пауза": "ПАУЗА",
    "микрофон занят": "МИКРОФОН ЗАНЯТ", "запуск": "ЗАПУСК", "без голоса": "БЕЗ ГОЛОСА",
}

# состояние → (цвет, подпись)
STATES = {
    "ожидание": (BORDEAUX, "Жду «Аксель»"),
    "слушаю": (BRIGHT_RED, "Слушаю…"),
    "выполняю": (RED, "Выполняю"),
    "пауза": (SLATE, "На паузе"),
    "микрофон занят": ("#E8A33D", "Микрофон занят другой программой"),
    "запуск": (SLATE, "Запускаюсь…"),
    "без голоса": ("#3A3F44", "Голос недоступен, работают текстовые команды"),
}

QSS = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: "{MONO}", Consolas, monospace; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#root, QWidget#root QLabel, QDialog QLabel, QDialog QCheckBox {{ background: transparent; }}
QToolTip {{ background: {PANEL_BG}; color: {TEXT}; border: 1px solid {BORDEAUX}; padding: 4px 6px; }}

QLabel#brand {{ color: {BRIGHT_RED}; font-size: 17pt; font-weight: 800; letter-spacing: 2px; }}
QLabel#status, QLabel#muted {{ color: {MUTED}; font-size: 9pt; }}
QLabel#hud {{ color: {ACCENT_TEXT}; font-size: 10pt; font-weight: 700; letter-spacing: 2px; }}
QLabel#prompt {{ color: {BRIGHT_RED}; font-weight: 800; }}
QLabel#caption {{ color: #8E8792; font-size: 8pt; letter-spacing: 1px; }}

QTabWidget::pane {{ border: 0; background: transparent; }}
QTabWidget > QWidget > QWidget {{ background: transparent; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: #8E8792; padding: 6px 10px; border: 0; font-size: 9pt;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {ACCENT_TEXT}; border-bottom: 2px solid {BRIGHT_RED}; font-weight: 700; }}

QAbstractScrollArea > QWidget, QStackedWidget, QStackedWidget > QWidget {{ background: transparent; }}
QTextBrowser, QListWidget, QPlainTextEdit {{ background: transparent; border: 0; padding: 4px;
    selection-background-color: {BORDEAUX}; selection-color: white; }}
QListWidget::item {{ padding: 7px 4px; border-bottom: 1px solid #222A2D; }}
QListWidget::item:hover {{ background: #1A2124; }}
QListWidget::item:selected {{ background: {WINE}; color: {TEXT}; border-left: 2px solid {BRIGHT_RED}; }}

QLineEdit, QComboBox, QSpinBox {{ background: {PANEL_BG}; border: 1px solid {SLATE}; border-radius: 0;
    padding: 6px 8px; selection-background-color: {BORDEAUX}; selection-color: white; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: #6A636C; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {BRIGHT_RED}; }}
QLineEdit#bare {{ background: transparent; border: 0; padding: 6px 2px; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox::down-arrow {{ image: url({_ARROW}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {PANEL_BG}; border: 1px solid {BORDEAUX}; outline: 0;
    selection-background-color: {WINE}; selection-color: {TEXT}; }}

QPushButton {{ background: {PANEL_BG}; color: {TEXT}; border: 1px solid {BORDEAUX}; border-radius: 0;
    padding: 7px 14px; font-weight: 700; }}
QPushButton:hover {{ background: {WINE}; border-color: {RED}; }}
QPushButton:pressed {{ background: {BORDEAUX}; }}
QPushButton:disabled {{ color: #6B6670; border-color: #2E3438; }}
QPushButton#primary {{ background: {RED}; color: white; border-color: {BRIGHT_RED}; }}
QPushButton#primary:hover {{ background: {BRIGHT_RED}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {SLATE}; border-radius: 0; background: {PANEL_BG}; }}
QCheckBox::indicator:hover {{ border-color: {BRIGHT_RED}; }}
QCheckBox::indicator:checked {{ background: {RED}; border-color: {BRIGHT_RED}; image: url({_CHECK}); }}

QGroupBox {{ border: 1px solid {BORDEAUX}; border-radius: 0; margin-top: 16px; padding: 12px 10px 10px 10px;
    background: {PANEL_BG}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {ACCENT_TEXT}; font-weight: 700; }}
QDialogButtonBox QPushButton {{ min-width: 90px; }}

QMenu {{ background: {PANEL_BG}; border: 1px solid {BORDEAUX}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; }}
QMenu::item:selected {{ background: {WINE}; }}
QMenu::separator {{ height: 1px; background: {BORDEAUX}; margin: 4px 6px; }}

QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle {{ background: {SLATE}; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {BORDEAUX}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""

_icon_cache: dict[str | None, QIcon] = {}


def state_color(state: str) -> str:
    return STATES.get(state, (MUTED, ""))[0]


def state_label(state: str) -> str:
    return STATES.get(state, (MUTED, state))[1]


# у этих состояний на значке нет цветной точки: обычная работа
_PLAIN_STATES = {"ожидание", "запуск"}


def make_pixmap(color: str | None = None, size: int = 64) -> QPixmap:
    """Значок Axel нужного размера. color — точка состояния в правом нижнем углу (None — без точки)."""
    from PySide6.QtSvg import QSvgRenderer

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    QSvgRenderer(str(APP_SVG)).render(p, QRectF(0, 0, size, size))
    if color:
        d = size * 0.40
        rect = QRectF(size - d - size * 0.01, size - d - size * 0.01, d, d)
        ring = QPen(QColor(BG))
        ring.setWidthF(max(1.5, size * 0.06))
        p.setPen(ring)
        p.setBrush(QColor(color))
        p.drawEllipse(rect)
    p.end()
    return pm


def state_icon(state: str) -> QIcon:
    color = None if state in _PLAIN_STATES else state_color(state)
    if color not in _icon_cache:
        icon = QIcon()
        for s in (16, 24, 32, 48, 64, 128, 256):
            icon.addPixmap(make_pixmap(color, s))
        _icon_cache[color] = icon
    return _icon_cache[color]


def write_ico(path, sizes=(16, 24, 32, 48, 64, 128, 256)) -> None:
    """Файл .ico для ярлыка Windows: несколько размеров внутри, каждый в PNG."""
    import struct
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    blobs = []
    for s in sizes:
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        make_pixmap(None, s).save(buf, "PNG")
        buf.close()
        blobs.append((s, bytes(data)))
    out = bytearray(struct.pack("<HHH", 0, 1, len(blobs)))
    offset = 6 + 16 * len(blobs)
    for s, b in blobs:
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(b), offset)
        offset += len(b)
    for _, b in blobs:
        out += b
    Path(path).write_bytes(bytes(out))


def dark_titlebar(widget) -> None:
    """Тёмная рамка окна Windows 10/11, чтобы белый заголовок не выбивался из темы."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        value = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE: 20 (Win10 20H1+), 19 (старые сборки)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value),
                                                          ctypes.sizeof(value)) == 0:
                break
        color = ctypes.c_int(0x00322F28)  # COLORREF 0x00BBGGRR = #282F32; только Windows 11, иначе игнорируется
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), ctypes.sizeof(color))
    except Exception:
        pass


class DarkTitlebarFilter(QObject):
    """Для всех окон приложения (главное, настройки, диалоги) включает тёмную рамку при первом показе."""

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if (event.type() == QEvent.Show and getattr(obj, "isWindow", None) and obj.isWindow()
                and not obj.property("_axel_dark")):
            obj.setProperty("_axel_dark", True)
            dark_titlebar(obj)
        return False
