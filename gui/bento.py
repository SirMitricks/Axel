"""Элементы окна в стиле «Бенто»: плитки со скруглением, главная красная плитка с голосом,
круглая кнопка микрофона, волна голоса и полоски нагрузки."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from gui import theme

RADIUS = 24


def rounded(rect: QRectF, r: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, r, r)
    return path


class Tile(QFrame):
    """Тёмная плитка: заголовок слева сверху, справа — необязательный значок или кнопка."""

    def __init__(self, title: str = "", icon: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("tile")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 16, 20, 18)
        self.body.setSpacing(10)
        self.head = QHBoxLayout()
        self.head.setSpacing(8)
        self.title = QLabel(title)
        self.title.setObjectName("tileTitle")
        self.head.addWidget(self.title, 1)
        if icon:
            mark = QLabel()
            mark.setPixmap(theme.icon_pixmap(icon, theme.MUTED, 18, self.devicePixelRatioF()))
            self.head.addWidget(mark)
        if title or icon:
            self.body.addLayout(self.head)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.TILE_BORDER), 1))
        p.setBrush(QColor(theme.TILE))
        p.drawPath(rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS))
        p.end()


class HeroTile(QFrame):
    """Главная плитка: красный градиент. Когда Axel слушает — ярче."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("hero")
        self.listening = False

    def set_listening(self, on: bool) -> None:
        if on != self.listening:
            self.listening = on
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor("#F2322A" if self.listening else theme.RED))
        g.setColorAt(0.55, QColor(theme.BORDEAUX))
        g.setColorAt(1.0, QColor(theme.WINE))
        border = QColor(255, 255, 255, 40 if self.listening else 30)
        p.setPen(QPen(border, 1))
        p.setBrush(g)
        p.drawPath(rounded(r, RADIUS))
        p.end()


class StatusChip(QFrame):
    """Тёмная «таблетка» с точкой и подписью состояния на красной плитке."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 5, 12, 5)
        lay.setSpacing(7)
        self.dot = QLabel()
        self.dot.setFixedSize(7, 7)
        self.label = QLabel()
        self.label.setStyleSheet("color: #FFE3E0; font-size: 12px; font-weight: 500; background: transparent;")
        lay.addWidget(self.dot)
        lay.addWidget(self.label)
        self.set_dot("#FFB3AD")

    def set_dot(self, color: str) -> None:
        self.dot.setStyleSheet(f"background: {color}; border-radius: 3px;")

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 56))
        r = QRectF(self.rect())
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.end()


class MicButton(QPushButton):
    """Круглая белая кнопка с красным микрофоном («Слушать»)."""

    SIZE = 56

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self._hover = False
        self.active = False

    def set_active(self, on: bool) -> None:
        self.active = on
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt)
        return QSize(self.SIZE, self.SIZE)

    def enterEvent(self, e) -> None:  # noqa: N802 (Qt)
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802 (Qt)
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if not self.isEnabled():
            fill, fg = QColor(255, 255, 255, 70), "#7D1416"
        elif self.active:
            fill, fg = QColor(255, 255, 255, 46), "#FFFFFF"
        else:
            fill = QColor("#FFE9E7" if self._hover or self.isDown() else "#FFFFFF")
            fg = theme.RED
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawEllipse(r)
        if self.active:   # белое кольцо вокруг: «слушаю»
            p.setPen(QPen(QColor(255, 255, 255, 150), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(1, 1, -1, -1))
        if self.active:   # слушаю: квадрат «стоп» — повторный щелчок перестаёт слушать
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(r.center().x() - 8, r.center().y() - 8, 16, 16), 4, 4)
        else:
            icon = 22
            pm = theme.icon_pixmap("mic", fg, icon, self.devicePixelRatioF())
            p.drawPixmap(QPointF(r.center().x() - icon / 2, r.center().y() - icon / 2), pm)
        p.end()


class Wave(QWidget):
    """Белая волна голоса на красной плитке. Живёт, пока Axel слушает или выполняет команду."""

    BARS = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "ожидание"
        self.t = 0.0
        self.level = 0.1
        self.setFixedHeight(60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)

    def set_state(self, state: str) -> None:
        self.state = state
        if self.isVisible() and state in ("слушаю", "выполняю"):
            self._timer.start(40)
        elif state not in ("слушаю", "выполняю"):
            self._timer.stop()
        self.update()

    def showEvent(self, _e) -> None:  # noqa: N802 (Qt)
        if self.state in ("слушаю", "выполняю"):
            self._timer.start(40)

    def hideEvent(self, _e) -> None:  # noqa: N802 (Qt)
        self._timer.stop()     # окно в трее не тратит процессор

    def tick(self, dt: float = 0.04) -> None:
        target, speed = {"слушаю": (0.95, 2.4), "выполняю": (0.45, 3.5)}.get(self.state, (0.08, 0.5))
        self.level += (target - self.level) * 0.12
        self.t += dt * speed
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n, gap, w = self.BARS, 4.0, 5.0
        h = self.height()
        cy = h / 2
        for i in range(n):
            # к правому краю волна затухает в точки, как в макете
            fade = 1.0 if i < n * 0.7 else max(0.0, (n - i) / (n * 0.3))
            wob = 0.5 + 0.5 * math.sin(self.t * 4 + i * 1.3) * math.sin(self.t * 2.1 + i * 0.6)
            a = max(w, h * self.level * fade * (0.25 + 0.75 * abs(wob)))
            col = QColor(255, 255, 255, 242 if a > w + 1 else 90)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            x = i * (w + gap)
            p.drawRoundedRect(QRectF(x, cy - a / 2, w, a), w / 2, w / 2)
        p.end()


class Meter(QWidget):
    """Полоска нагрузки: тёмная дорожка и бордово-красная заливка."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = 0.0
        self.setFixedHeight(6)

    def set_value(self, pct: float) -> None:
        self.value = max(0.0, min(100.0, pct))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawRoundedRect(r, 3, 3)
        if self.value > 0:
            fill = QRectF(r.x(), r.y(), max(r.height(), r.width() * self.value / 100), r.height())
            g = QLinearGradient(fill.topLeft(), fill.topRight())
            g.setColorAt(0, QColor(theme.BORDEAUX))
            g.setColorAt(1, QColor(theme.BRIGHT_RED))
            p.setBrush(g)
            p.drawRoundedRect(fill, 3, 3)
        p.end()


class Pill(QFrame):
    """Скруглённое поле ввода команды в шапке."""

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        focused = self.property("focused")
        p.setPen(QPen(QColor(theme.BORDEAUX) if focused else QColor(255, 255, 255, 20), 1))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.end()


def letter_badge(letter: str, ratio: float = 1.0):
    """Квадратик с буквой программы для плитки «Быстрый запуск»."""
    from PySide6.QtGui import QPixmap

    s = 26
    pm = QPixmap(round(s * ratio), round(s * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    c = QColor(theme.BRIGHT_RED)
    c.setAlpha(41)
    p.setBrush(c)
    p.drawRoundedRect(QRectF(0, 0, s, s), 8, 8)
    p.setPen(QColor(theme.ACCENT_TEXT))
    p.setFont(theme.font(theme.HEAD, 11, 600))
    p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, letter[:1].upper())
    p.end()
    return pm


def ring_bullet(ratio: float = 1.0):
    """Пустой кружок перед заметкой."""
    from PySide6.QtGui import QPixmap

    s = 16
    pm = QPixmap(round(s * ratio), round(s * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#5E5759"), 1.5))
    p.drawEllipse(QRectF(1.5, 1.5, s - 3, s - 3))
    p.end()
    return pm
