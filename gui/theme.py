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

BG = "#1C2124"           # фон окна (чуть темнее графита, чтобы панели читались)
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
QWidget {{ background: {BG}; color: {TEXT}; font-family: "Segoe UI", sans-serif; font-size: 10pt; }}
QMainWindow, QDialog {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
    stop:0 {WINE}, stop:0.16 {BG}, stop:1 {BG}); }}
QWidget#root {{ background: transparent; }}
QWidget#root QLabel {{ background: transparent; }}
QDialog QLabel, QDialog QCheckBox, QGroupBox {{ background: transparent; }}
QToolTip {{ background: {GRAPHITE}; color: {TEXT}; border: 1px solid {BORDEAUX}; padding: 4px 6px; }}

QTabWidget::pane {{ border: 1px solid #323A3E; background: {PANEL}; border-radius: 10px; top: -1px; }}
QTabWidget > QWidget > QWidget {{ background: {PANEL}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 14px; border: 0;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {BRIGHT_RED}; font-weight: 600; }}

QTextBrowser, QListWidget, QPlainTextEdit {{ background: {PANEL}; border: 0; border-radius: 10px; padding: 8px;
    selection-background-color: {BORDEAUX}; selection-color: white; }}
QListWidget::item {{ padding: 7px 6px; border-bottom: 1px solid #343B3F; }}
QListWidget::item:hover {{ background: #2F363A; }}
QListWidget::item:selected {{ background: {WINE}; color: {TEXT}; border-left: 3px solid {RED}; }}

QLineEdit, QComboBox, QSpinBox {{ background: {FIELD}; border: 1px solid {SLATE}; border-radius: 7px;
    padding: 6px 9px; selection-background-color: {BORDEAUX}; selection-color: white; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: #6A636C; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {BRIGHT_RED}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox::down-arrow {{ image: url({_ARROW}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {GRAPHITE}; border: 1px solid {SLATE}; outline: 0;
    selection-background-color: {WINE}; selection-color: {TEXT}; }}

QPushButton {{ background: {BUTTON}; color: {TEXT}; border: 1px solid #41474D; border-radius: 7px;
    padding: 7px 14px; }}
QPushButton:hover {{ background: {SLATE}; border-color: #5E5760; }}
QPushButton:pressed {{ background: {WINE}; border-color: {BORDEAUX}; }}
QPushButton:disabled {{ background: #262B2E; color: #6B6670; border-color: #2E3438; }}
QPushButton#primary {{ background: {RED}; color: white; font-weight: 600; border: 1px solid {RED}; }}
QPushButton#primary:hover {{ background: {BRIGHT_RED}; border-color: {BRIGHT_RED}; }}
QPushButton#primary:pressed {{ background: {BORDEAUX}; border-color: {BORDEAUX}; }}
QPushButton#primary:disabled {{ background: #4A2224; color: #A88A8B; border-color: #4A2224; }}
QPushButton:checked {{ background: {WINE}; color: #FFB3AE; border-color: {BORDEAUX}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {SLATE}; border-radius: 4px;
    background: {FIELD}; }}
QCheckBox::indicator:hover {{ border-color: {BRIGHT_RED}; }}
QCheckBox::indicator:checked {{ background: {RED}; border-color: {RED}; image: url({_CHECK}); }}

QLabel#status {{ color: {MUTED}; background: transparent; }}
QLabel#title {{ font-size: 16pt; font-weight: 700; color: white; background: transparent; }}
QGroupBox {{ border: 1px solid #39403F; border-radius: 10px; margin-top: 16px; padding: 12px 10px 10px 10px;
    background: {PANEL}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {ACCENT_TEXT};
    font-weight: 600; }}
QDialogButtonBox QPushButton {{ min-width: 80px; }}

QMenu {{ background: {GRAPHITE}; border: 1px solid {SLATE}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {WINE}; }}
QMenu::separator {{ height: 1px; background: {SLATE}; margin: 4px 6px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {SLATE}; border-radius: 3px; min-height: 24px; min-width: 24px; }}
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
