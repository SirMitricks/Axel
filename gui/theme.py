"""Цвета, шрифты, стиль окна и значки (дизайн «Бенто»). Значок Axel — gui/icons/axel.svg."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

# Палитра Nita: тёплый чёрный + бордово-красные акценты.
GRAPHITE = "#282F32"
SLATE = "#4D474F"        # рамки полей, второстепенное
WINE = "#371211"         # тёмно-бордовый: выделение, конец градиента главной плитки
BORDEAUX = "#7D1416"     # бордовый: середина градиента, полоски
RED = "#C0191F"          # красный: начало градиента главной плитки
BRIGHT_RED = "#E51E1B"   # ярко-красный: «слушаю», точки, полоски нагрузки

BG = "#110E0F"           # фон окна: тёплый чёрный
TILE = "#1C1718"         # плитки
TILE_BORDER = "#2A2526"  # рамка плитки (белый ~5% поверх плитки)
FIELD = "#221D1E"        # поля ввода, кнопки внутри плиток
FIELD_HOVER = "#2C2627"
PANEL_BG = TILE          # для старого кода и диалогов
TEXT = "#F2EEEF"         # основной текст
MUTED = "#8E8789"        # подписи
DIM = "#6E6769"          # совсем второстепенное (время, пустые списки)
ACCENT = RED
ACCENT_TEXT = "#FF6B63"  # красный для текста на тёмном (читается лучше E51E1B)

ICONS = Path(__file__).parent / "icons"
APP_SVG = ICONS / "axel.svg"
_CHECK = (ICONS / "check.svg").as_posix()
_ARROW = (ICONS / "arrow.svg").as_posix()
FONTS = Path(__file__).parent / "fonts"
HEAD = "Unbounded"       # крупные цифры и заголовки; лежит в gui/fonts, ставить в систему не нужно
BODY = "Golos Text"      # весь остальной текст
_fonts_loaded = False


def load_fonts() -> None:
    """Подключить встроенные Unbounded и Golos Text (один раз, после создания QApplication)."""
    global _fonts_loaded
    if _fonts_loaded:
        return
    from PySide6.QtGui import QFontDatabase
    for f in sorted(FONTS.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    _fonts_loaded = True


def font(family: str = BODY, px: int = 14, weight: int = 400) -> QFont:
    """Шрифт в пикселях (как в макете Figma), weight 400/500/600."""
    f = QFont(family)
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def head_css(px: int, color: str = TEXT, spacing: float = 0, weight: int = 500) -> str:
    """Стиль для крупных цифр шрифтом Unbounded (QSS приложения иначе перебивает setFont)."""
    return (f'font-family: "{HEAD}"; font-size: {px}px; font-weight: {weight}; color: {color};'
            f' letter-spacing: {spacing}px; background: transparent;')


def icon_pixmap(name: str, color: str, size: int = 18, ratio: float = 1.0) -> QPixmap:
    """Линейный значок из gui/icons/<name>.svg, перекрашенный в color (в svg стоит currentColor)."""
    from PySide6.QtSvg import QSvgRenderer

    data = (ICONS / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", color)
    px = max(1, round(size * ratio))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(data.encode("utf-8"))).render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def line_icon(name: str, color: str = MUTED, size: int = 18) -> QIcon:
    icon = QIcon()
    for ratio in (1.0, 1.5, 2.0):
        icon.addPixmap(icon_pixmap(name, color, size, ratio))
    return icon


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
QWidget {{ background: {BG}; color: {TEXT}; font-family: "{BODY}", "Segoe UI", sans-serif; font-size: 14px; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#root, QWidget#root QLabel, QDialog QLabel, QDialog QCheckBox, QFrame#tile, QFrame#tile QWidget,
QFrame#hero, QFrame#hero QWidget {{ background: transparent; }}
QToolTip {{ background: {TILE}; color: {TEXT}; border: 1px solid {TILE_BORDER}; border-radius: 8px; padding: 5px 8px; }}

QLabel#brand {{ font-family: "{HEAD}"; font-size: 20px; font-weight: 600; letter-spacing: -0.4px; }}
QLabel#date, QLabel#status, QLabel#muted, QLabel#tileTitle {{ color: {MUTED}; font-size: 13px; }}
QLabel#tileTitle {{ font-weight: 500; }}
QLabel#dim {{ color: {DIM}; font-size: 13px; }}
QLabel#big {{ font-family: "{HEAD}"; font-weight: 500; }}

QTextBrowser, QListWidget, QPlainTextEdit {{ background: transparent; border: 0; padding: 0;
    selection-background-color: {BORDEAUX}; selection-color: white; }}
QListWidget {{ outline: 0; }}
QListWidget::item {{ padding: 5px 2px; border: 0; border-radius: 8px; }}
QListWidget::item:hover {{ background: {FIELD}; }}
QListWidget::item:selected {{ background: {FIELD_HOVER}; color: {TEXT}; }}
QAbstractScrollArea > QWidget {{ background: transparent; }}

QLineEdit, QComboBox, QSpinBox {{ background: {FIELD}; border: 1px solid {TILE_BORDER}; border-radius: 10px;
    padding: 7px 10px; selection-background-color: {BORDEAUX}; selection-color: white; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: {SLATE}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {BORDEAUX}; }}
QLineEdit#bare {{ background: transparent; border: 0; padding: 4px 2px; }}
QComboBox::drop-down {{ border: 0; width: 26px; }}
QComboBox::down-arrow {{ image: url({_ARROW}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {TILE}; border: 1px solid {TILE_BORDER}; outline: 0; padding: 4px;
    selection-background-color: {FIELD_HOVER}; selection-color: {TEXT}; }}

QPushButton {{ background: {FIELD}; color: {TEXT}; border: 1px solid {TILE_BORDER}; border-radius: 10px;
    padding: 8px 16px; font-weight: 500; }}
QPushButton:hover {{ background: {FIELD_HOVER}; border-color: {SLATE}; }}
QPushButton:pressed {{ background: {WINE}; }}
QPushButton:disabled {{ color: {DIM}; }}
QPushButton#primary {{ background: {RED}; color: white; border-color: {RED}; }}
QPushButton#primary:hover {{ background: {BRIGHT_RED}; border-color: {BRIGHT_RED}; }}
QPushButton#iconButton {{ background: rgba(255, 255, 255, 13); border: 0; border-radius: 20px; padding: 0; }}
QPushButton#iconButton:hover {{ background: rgba(255, 255, 255, 26); }}
QPushButton#iconButton:checked {{ background: rgba(229, 30, 27, 46); }}
QPushButton#app {{ background: rgba(255, 255, 255, 13); border: 0; border-radius: 12px; padding: 7px 10px 7px 8px;
    text-align: left; font-size: 13px; color: #E6E1E2; }}
QPushButton#app:hover {{ background: rgba(255, 255, 255, 24); }}
QPushButton#app:pressed {{ background: {WINE}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {SLATE}; border-radius: 5px; background: {FIELD}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT_TEXT}; }}
QCheckBox::indicator:checked {{ background: {RED}; border-color: {RED}; image: url({_CHECK}); }}

QGroupBox {{ border: 1px solid {TILE_BORDER}; border-radius: 16px; margin-top: 18px; padding: 14px 12px 12px 12px;
    background: {TILE}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 4px; color: {MUTED}; font-weight: 500; }}
QDialogButtonBox QPushButton {{ min-width: 90px; }}

QMenu {{ background: {TILE}; border: 1px solid {TILE_BORDER}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {FIELD_HOVER}; }}
QMenu::separator {{ height: 1px; background: {TILE_BORDER}; margin: 4px 6px; }}

QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}
QScrollBar:horizontal {{ background: transparent; height: 6px; margin: 0 2px; }}
QScrollBar::handle {{ background: #3A3435; border-radius: 3px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {SLATE}; }}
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
        color = ctypes.c_int(0x000F0E11)  # COLORREF 0x00BBGGRR = #110E0F (фон окна); только Windows 11, иначе игнорируется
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
