"""Элементы окна в стиле HUD: фон с сеткой, панели и кнопки с рубленым углом, кольцо состояния."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QPushButton, QWidget

from gui import theme


def chamfer(r: QRectF, c: float) -> QPolygonF:
    """Прямоугольник со срезанными левым верхним и правым нижним углами."""
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    return QPolygonF([QPointF(x + c, y), QPointF(x + w, y), QPointF(x + w, y + h - c),
                      QPointF(x + w - c, y + h), QPointF(x, y + h), QPointF(x, y + c)])


class GridRoot(QWidget):
    """Фон главного окна: тёмный графит и тонкая сетка."""

    STEP = 20

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.BG))
        p.setPen(QPen(QColor(theme.GRID), 1))
        for x in range(0, self.width(), self.STEP):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), self.STEP):
            p.drawLine(0, y, self.width(), y)
        p.end()


class AccentLine(QWidget):
    """Линия под шапкой: короткий ярко-красный отрезок и бордовая линия дальше."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        y = self.height() - 1.5
        p.setPen(QPen(QColor(theme.BORDEAUX), 1))
        p.drawLine(QPointF(0, y), QPointF(self.width(), y))
        p.setPen(QPen(QColor(theme.BRIGHT_RED), 2))
        p.drawLine(QPointF(0, y), QPointF(min(110, self.width()), y))
        p.end()


class HudFrame(QFrame):
    """Панель с рубленым углом и тонкой бордовой рамкой; содержимое рисуется поверх."""

    def __init__(self, parent=None, cut: float = 14, border: str | None = None):
        super().__init__(parent)
        self.cut = cut
        self.border = border or theme.BORDEAUX
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        border = QColor(theme.BRIGHT_RED) if self.property("focused") else QColor(self.border)
        p.setPen(QPen(border, 1))
        bg = QColor(theme.PANEL_BG)
        bg.setAlpha(235)
        p.setBrush(bg)
        p.drawPolygon(chamfer(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.cut))
        p.end()


class HudButton(QPushButton):
    """Кнопка с рубленым углом. primary — красная заливка, checked — бордовая."""

    def __init__(self, text: str, primary: bool = False, parent=None):
        super().__init__(text, parent)
        self.primary = primary
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(38)
        self._hover = False

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt)
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 40, 38)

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
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        if not enabled:
            fill, border, fg = QColor("#12171A"), QColor("#2E3438"), QColor("#6B6670")
        elif self.primary:
            fill = QColor(theme.BRIGHT_RED if self._hover or self.isDown() else theme.RED)
            border, fg = QColor(theme.BRIGHT_RED), QColor("white")
        elif self.isChecked():
            fill, border, fg = QColor(theme.WINE), QColor(theme.BRIGHT_RED), QColor("#FFB3AE")
        else:
            fill = QColor(theme.WINE if self._hover or self.isDown() else theme.PANEL_BG)
            border = QColor(theme.RED if self._hover else theme.BORDEAUX)
            fg = QColor(theme.TEXT)
        p.setBrush(fill)
        p.setPen(QPen(border, 1))
        p.drawPolygon(chamfer(r, 10))
        f = QFont(self.font())
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1)
        p.setFont(f)
        p.setPen(fg)
        p.drawText(r, Qt.AlignCenter, self.text())
        p.end()


class StatusRing(QWidget):
    """Кольцо из делений и волна голоса в центре. Деления и волна живут по состоянию Axel."""

    TICKS = 60
    BARS = 17

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "запуск"
        self.t = 0.0
        self.level = 0.15        # высота волны, плавно идёт к цели состояния
        self.setMinimumHeight(200)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)

    def set_state(self, state: str) -> None:
        self.state = state
        self.update()

    def showEvent(self, _e) -> None:  # noqa: N802 (Qt)
        self._timer.start(40)

    def hideEvent(self, _e) -> None:  # noqa: N802 (Qt)
        self._timer.stop()     # окно в трее не тратит процессор

    def _target(self) -> tuple[float, float]:
        """(высота волны, скорость) для состояния."""
        return {
            "слушаю": (0.85, 2.2), "выполняю": (0.6, 3.5), "ожидание": (0.22, 0.8),
            "пауза": (0.05, 0.2), "без голоса": (0.05, 0.2), "микрофон занят": (0.1, 0.4),
        }.get(self.state, (0.15, 0.6))

    def tick(self, dt: float = 0.04) -> None:
        level, speed = self._target()
        self.level += (level - self.level) * 0.12
        self.t += dt * speed
        self.update()

    def _accent(self) -> QColor:
        if self.state == "микрофон занят":
            return QColor("#E8A33D")
        if self.state in ("пауза", "без голоса", "запуск"):
            return QColor("#8E8792")
        return QColor(theme.BRIGHT_RED)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = min(self.width(), self.height()) / 2 - 8
        accent = self._accent()
        dim = QColor(theme.SLATE)
        # горящая дуга делений: в ожидании медленно ходит по кругу, когда слушаю — горит почти вся
        lit = {"слушаю": 52, "выполняю": 30, "ожидание": 14}.get(self.state, 0)
        start = int(self.t * 6) % self.TICKS
        pulse = 0.65 + 0.35 * math.sin(self.t * 3)
        for i in range(self.TICKS):
            a = 2 * math.pi * i / self.TICKS - math.pi / 2
            major = i % 5 == 0
            r1, r2 = r - (14 if major else 9), r
            on = (i - start) % self.TICKS < lit
            col = QColor(accent) if on else QColor(dim)
            if on and self.state == "слушаю":
                col.setAlphaF(pulse)
            p.setPen(QPen(col, 2 if major else 1.6))
            p.drawLine(QPointF(c.x() + r1 * math.cos(a), c.y() + r1 * math.sin(a)),
                       QPointF(c.x() + r2 * math.cos(a), c.y() + r2 * math.sin(a)))
        # внутреннее тонкое кольцо
        p.setPen(QPen(QColor(theme.BORDEAUX), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.72, r * 0.72)
        # волна голоса
        w, h = r * 1.0, r * 0.62
        pen = QPen(accent, max(2.0, r * 0.035))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        n = self.BARS
        for i in range(n):
            k = 1 - abs(i - (n - 1) / 2) / ((n - 1) / 2)
            wob = 0.55 + 0.45 * math.sin(self.t * 4 + i * 1.3) * math.sin(self.t * 2.3 + i * 0.7)
            a = h * max(0.06, self.level * (0.2 + 0.8 * k) * abs(wob))
            x = c.x() - w / 2 + i * w / (n - 1)
            p.drawLine(QPointF(x, c.y() - a / 2), QPointF(x, c.y() + a / 2))
        p.end()
