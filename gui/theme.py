"""Цвета, стиль окна и значки (рисуются кодом — без файлов картинок)."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

# состояние → (цвет, подпись)
STATES = {
    "ожидание": ("#4f8cff", "Жду «Аксель»"),
    "слушаю": ("#2ecc71", "Слушаю…"),
    "выполняю": ("#f5a623", "Выполняю"),
    "пауза": ("#7f8796", "На паузе"),
    "микрофон занят": ("#e05252", "Микрофон занят другой программой"),
    "запуск": ("#7f8796", "Запускаюсь…"),
    "без голоса": ("#555b66", "Голос недоступен, работают текстовые команды"),
}

BG = "#15171c"
PANEL = "#1e2128"
TEXT = "#e6e8ee"
MUTED = "#8b92a1"
ACCENT = "#4f8cff"

QSS = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: "Segoe UI", sans-serif; font-size: 10pt; }}
QTabWidget::pane {{ border: 0; background: {PANEL}; border-radius: 8px; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 7px 14px; border: 0; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QTextBrowser, QListWidget, QPlainTextEdit {{ background: {PANEL}; border: 0; border-radius: 8px; padding: 6px; }}
QListWidget::item {{ padding: 6px; border-bottom: 1px solid #2a2e37; }}
QListWidget::item:selected {{ background: #2a3246; }}
QLineEdit, QComboBox, QSpinBox {{ background: #262a33; border: 1px solid #323744; border-radius: 6px;
    padding: 6px 8px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QPushButton {{ background: #2a2f3a; border: 0; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ background: #343a48; }}
QPushButton:pressed {{ background: #3d4454; }}
QPushButton#primary {{ background: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: #6a9dff; }}
QPushButton:checked {{ background: #5a4a1f; color: #ffd27a; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid #4a5160; border-radius: 4px;
    background: #262a33; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QLabel#status {{ color: {MUTED}; }}
QLabel#title {{ font-size: 15pt; font-weight: 600; }}
QGroupBox {{ border: 1px solid #2d323d; border-radius: 8px; margin-top: 14px; padding: 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {MUTED}; }}
QMenu {{ background: {PANEL}; border: 1px solid #2d323d; }}
QMenu::item:selected {{ background: #2a3246; }}
"""

_icon_cache: dict[tuple[str, int], QIcon] = {}


def state_color(state: str) -> str:
    return STATES.get(state, (MUTED, ""))[0]


def state_label(state: str) -> str:
    return STATES.get(state, (MUTED, state))[1]


def make_pixmap(color: str, size: int = 64) -> QPixmap:
    """Круглый значок с буквой A цвета состояния."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(size * 0.04, size * 0.04, size * 0.92, size * 0.92))
    p.setPen(QColor("white"))
    font = QFont("Segoe UI", -1, QFont.Bold)
    font.setPixelSize(int(size * 0.58))
    p.setFont(font)
    p.drawText(QRectF(0, 0, size, size * 0.98), Qt.AlignCenter, "A")
    p.end()
    return pm


def state_icon(state: str) -> QIcon:
    color = state_color(state)
    key = (color, 0)
    if key not in _icon_cache:
        icon = QIcon()
        for s in (16, 24, 32, 48, 64, 128, 256):
            icon.addPixmap(make_pixmap(color, s))
        _icon_cache[key] = icon
    return _icon_cache[key]
