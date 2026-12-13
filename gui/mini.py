"""Мини-окошко Axel: живой объёмный элемент, который можно закрепить поверх всех окон.

Спокойно «дышит», пока Axel ждёт, ровно пульсирует, когда слушает, и дёргается
в ритме речи, когда Axel говорит. Три формы на выбор (gui.mini.style в config.json):
  liquid    — жидкая глянцевая сфера (по умолчанию, выбрала Nita),
  particles — сфера из светящихся частиц,
  ring      — наклонённое кольцо-эквалайзер.

Настоящей громкости голоса окно не знает (звук играет движок синтеза), поэтому
ритм речи — свой: слоги по 5–7 в секунду с паузами, как у живой речи.
"""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QMenu, QToolButton, QWidget

from gui import theme

STYLES = {"liquid": "Жидкая сфера", "particles": "Сфера из частиц", "ring": "Кольцо-эквалайзер"}
DEFAULT_STYLE = "liquid"
FPS = 40


class SpeechEnvelope:
    """Громкость «речи» 0…1: слоги с паузами между словами. Без звука — только ритм."""

    def __init__(self, seed: int | None = None):
        self.rnd = random.Random(seed)
        self.level = 0.0
        self._target = 0.0
        self._next = 0.0

    def step(self, now: float, speaking: bool) -> float:
        if not speaking:
            self._target = 0.0
        elif now >= self._next:
            if self.rnd.random() < 0.18:           # пауза между словами
                self._target = self.rnd.uniform(0.05, 0.2)
                self._next = now + self.rnd.uniform(0.12, 0.25)
            else:                                   # слог
                self._target = self.rnd.uniform(0.45, 1.0)
                self._next = now + self.rnd.uniform(0.09, 0.18)
        k = 0.45 if self._target > self.level else 0.25   # быстрая атака, мягкий спад
        self.level += (self._target - self.level) * k
        return self.level


class Orb(QWidget):
    """Сам живой элемент. Состояние: ожидание / слушаю / выполняю / пауза / …; поверх — speaking."""

    def __init__(self, style: str = DEFAULT_STYLE, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.style_name = style if style in STYLES else DEFAULT_STYLE
        self.state = "запуск"
        self.speaking = False
        self.t = 0.0
        self.energy = 0.0        # сглаженная «громкость» 0…1
        self.calm = 0.0          # сила спокойной пульсации (слушаю)
        self.dim = 1.0           # 1 — полная яркость, меньше — пауза/без голоса
        self.env = SpeechEnvelope()
        self._last = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._points = self._sphere_points(380)

    # ------------------------------------------------------------ состояние

    def start(self) -> None:
        self._last = time.monotonic()
        self._timer.start(int(1000 / FPS))

    def stop(self) -> None:
        self._timer.stop()

    def set_state(self, state: str) -> None:
        self.state = state

    def set_speaking(self, on: bool) -> None:
        self.speaking = on

    def set_style(self, style: str) -> None:
        if style in STYLES:
            self.style_name = style
            self.update()

    def tick(self, dt: float | None = None) -> None:
        now = time.monotonic()
        if dt is None:
            dt = min(0.1, now - self._last)
        self._last = now
        listening = self.state == "слушаю"
        busy = self.state == "выполняю"
        speed = 1.0 + 1.6 * self.energy + (0.6 if busy else 0) + (0.3 if listening else 0)
        self.t += dt * speed
        self.energy = self.env.step(self.t, self.speaking)
        target_calm = 1.0 if listening else (0.5 if busy else 0.0)
        self.calm += (target_calm - self.calm) * 0.08
        target_dim = 0.45 if self.state in ("пауза", "без голоса", "микрофон занят") else 1.0
        self.dim += (target_dim - self.dim) * 0.08
        self.update()

    # ------------------------------------------------------------ рисование

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = min(self.width(), self.height()) * 0.30
        breathe = 0.025 * math.sin(self.t * 1.6)                   # ожидание: еле заметно дышит
        pulse = 0.06 * self.calm * (0.5 + 0.5 * math.sin(self.t * 4.2))   # слушаю: ровный пульс
        r *= 1 + breathe + pulse + 0.10 * self.energy
        p.setOpacity(self.dim)
        getattr(self, f"_paint_{self.style_name}")(p, c, r)
        p.end()

    def _colors(self):
        if self.state == "микрофон занят":
            return QColor("#E8A33D"), QColor("#8A5A12"), QColor("#FFD08A")
        if self.state in ("пауза", "без голоса"):
            return QColor("#8E8792"), QColor(theme.SLATE), QColor("#C9C3CB")
        return QColor(theme.BRIGHT_RED), QColor(theme.BORDEAUX), QColor(theme.ACCENT_TEXT)

    @staticmethod
    def _glow(p: QPainter, c: QPointF, r: float, color: QColor, alpha: int) -> None:
        g = QRadialGradient(c, r)
        a = QColor(color)
        a.setAlpha(max(0, min(255, alpha)))
        z = QColor(color)
        z.setAlpha(0)
        g.setColorAt(0, a)
        g.setColorAt(1, z)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r, r)

    @staticmethod
    def _sphere_points(n: int) -> list[tuple[float, float, float]]:
        """Точки равномерно по сфере (спираль Фибоначчи)."""
        golden = math.pi * (3 - math.sqrt(5))
        pts = []
        for i in range(n):
            y = 1 - 2 * (i + 0.5) / n
            rr = math.sqrt(1 - y * y)
            pts.append((rr * math.cos(golden * i), y, rr * math.sin(golden * i)))
        return pts

    def _paint_particles(self, p: QPainter, c: QPointF, r: float) -> None:
        hot, deep, light = self._colors()
        self._glow(p, c, r * 1.75, hot, int(45 + 40 * self.calm + 90 * self.energy))
        rot = self.t * 0.5
        cr, sr = math.cos(rot), math.sin(rot)
        tilt = 0.35
        ct, st = math.cos(tilt), math.sin(tilt)
        e, t = self.energy, self.t
        out = []
        for i, (x, y, z) in enumerate(self._points):
            x, z = x * cr - z * sr, x * sr + z * cr
            y, z = y * ct - z * st, y * st + z * ct
            th = i * 2.39996
            bump = 1 + e * 0.24 * max(0.0, math.sin(5 * y + t * 9) * math.sin(4 * th + t * 6)) \
                + 0.04 * self.calm * math.sin(t * 4.2 + y * 3)
            out.append((z, x * bump, y * bump))
        out.sort()
        p.setPen(Qt.NoPen)
        for z, x, y in out:
            k = (z + 1) / 2
            col = QColor(light) if k > 0.72 else (QColor(hot) if k > 0.4 else QColor(deep))
            col.setAlphaF(0.22 + 0.78 * k)
            p.setBrush(col)
            s = r * (0.012 + 0.032 * k)
            p.drawEllipse(QPointF(c.x() + x * r, c.y() + y * r), s, s)

    def _paint_liquid(self, p: QPainter, c: QPointF, r: float) -> None:
        hot, deep, light = self._colors()
        self._glow(p, c, r * 1.85, hot, int(60 + 50 * self.calm + 90 * self.energy))
        e, t = 0.15 * self.calm + self.energy, self.t
        path = QPainterPath()
        n = 120
        for i in range(n + 1):
            a = 2 * math.pi * i / n
            d = e * (0.07 * math.sin(3 * a + t * 5) + 0.05 * math.sin(5 * a - t * 7)
                     + 0.03 * math.sin(8 * a + t * 11))
            pt = QPointF(c.x() + r * (1 + d) * math.cos(a), c.y() + r * (1 + d) * math.sin(a))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        g = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.4), r * 1.5)
        g.setColorAt(0, light)
        g.setColorAt(0.35, hot)
        g.setColorAt(0.7, deep)
        g.setColorAt(1, QColor("#1a0707"))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(path)
        # отражённый свет снизу справа и бегущий блик внутри — объём и «жизнь» шара
        rim = QRadialGradient(QPointF(c.x() + r * 0.55, c.y() + r * 0.6), r * 0.7)
        glow_col = QColor(light)
        glow_col.setAlpha(int(70 + 60 * self.calm + 80 * self.energy))
        rim.setColorAt(0, glow_col)
        rim.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(rim)
        p.drawPath(path)
        a = t * 0.9
        sc = QPointF(c.x() + r * 0.45 * math.cos(a), c.y() + r * 0.25 * math.sin(a) + r * 0.15)
        swirl = QRadialGradient(sc, r * 0.4)
        sw = QColor(light)
        sw.setAlpha(int(40 + 70 * self.calm + 90 * self.energy))
        swirl.setColorAt(0, sw)
        swirl.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(swirl)
        p.drawPath(path)
        hc = QPointF(c.x() - r * 0.32, c.y() - r * 0.42)
        h = QRadialGradient(hc, r * 0.45)
        h.setColorAt(0, QColor(255, 255, 255, 190))
        h.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(h)
        p.drawEllipse(hc, r * 0.45, r * 0.3)

    def _paint_ring(self, p: QPainter, c: QPointF, r: float) -> None:
        hot, deep, light = self._colors()
        self._glow(p, c, r * 1.6, hot, int(50 + 40 * self.calm + 80 * self.energy))
        n, tilt, t, e = 48, 0.38, self.t, self.energy
        bars = []
        for i in range(n):
            a = 2 * math.pi * i / n + t * 0.6
            calm_h = 0.10 + 0.05 * math.sin(t * 2 + i * 0.4) + 0.05 * self.calm * math.sin(t * 4.2)
            loud = 0.55 * abs(math.sin(i * 1.7 + t * 9)) * (0.6 + 0.4 * math.sin(i * 0.9 - t * 5))
            h = r * (calm_h + e * loud)
            bars.append((math.sin(a), c.x() + r * math.cos(a), c.y() + r * math.sin(a) * tilt, h))
        bars.sort()
        for depth, x, y, h in bars:
            k = 0.45 + 0.55 * (depth + 1) / 2
            col = QColor(hot) if depth > 0 else QColor(deep)
            col.setAlphaF(0.4 + 0.6 * k)
            pen = QPen(col, r * (0.035 + 0.05 * k))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(x, y), QPointF(x, y - h))
        core = QPointF(c.x(), c.y() - r * 0.15)
        self._glow(p, core, r * (0.35 + 0.1 * e), light, 200)


class MiniWindow(QWidget):
    """Маленькое окно без рамки: перетаскивается мышью, булавка закрепляет поверх всех окон."""

    show_main = Signal()
    changed = Signal(dict)       # {"pinned", "x", "y", "style"} — сохранить в config.json

    SIZE = 170

    def __init__(self, opts: dict | None = None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint)
        opts = opts or {}
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Axel")
        self.setWindowIcon(theme.state_icon("ожидание"))
        self.resize(self.SIZE, self.SIZE)
        self.orb = Orb(opts.get("style", DEFAULT_STYLE), self)
        self.orb.setGeometry(0, 0, self.SIZE, self.SIZE)
        self.orb.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._drag: QPoint | None = None
        self.pinned = False

        self.pin_btn = self._button("📌", "Закрепить поверх всех окон", self.toggle_pin)
        self.pin_btn.setCheckable(True)
        self.close_btn = self._button("✕", "Скрыть мини-окно", self.hide_mini)
        self.pin_btn.move(self.SIZE - 58, 6)
        self.close_btn.move(self.SIZE - 30, 6)
        self._set_buttons_visible(False)

        if "x" in opts and "y" in opts:
            self.move(int(opts["x"]), int(opts["y"]))
        self.set_pinned(bool(opts.get("pinned", True)), notify=False)

    def _button(self, text: str, tip: str, slot) -> QToolButton:
        b = QToolButton(self)
        b.setText(text)
        b.setToolTip(tip)
        b.setFixedSize(24, 24)
        b.setStyleSheet(
            f"QToolButton {{ background: rgba(40,47,50,210); color: {theme.TEXT}; border: 1px solid {theme.SLATE};"
            f" border-radius: 12px; font-size: 9pt; }}"
            f"QToolButton:hover {{ background: {theme.WINE}; border-color: {theme.RED}; }}"
            f"QToolButton:checked {{ background: {theme.RED}; border-color: {theme.BRIGHT_RED}; }}")
        b.clicked.connect(slot)
        return b

    def _set_buttons_visible(self, on: bool) -> None:
        self.pin_btn.setVisible(on)
        self.close_btn.setVisible(on)

    # ------------------------------------------------------------ состояние

    def set_state(self, state: str) -> None:
        self.orb.set_state(state)
        self.setToolTip(f"Axel — {theme.state_label(state)}")

    def set_speaking(self, on: bool) -> None:
        self.orb.set_speaking(on)

    def toggle_pin(self) -> None:
        self.set_pinned(not self.pinned)

    def set_pinned(self, on: bool, notify: bool = True) -> None:
        self.pinned = on
        self.pin_btn.setChecked(on)
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        if visible:
            self.show()   # после смены флагов окно надо показать заново
        if notify:
            self._notify()

    def set_style(self, style: str) -> None:
        self.orb.set_style(style)
        self._notify()

    def hide_mini(self) -> None:
        self.hide()
        self._notify()

    def showEvent(self, _event) -> None:  # noqa: N802 (Qt)
        self.orb.start()

    def hideEvent(self, _event) -> None:  # noqa: N802 (Qt)
        self.orb.stop()     # спрятанное окно не тратит процессор на анимацию

    def _notify(self) -> None:
        self.changed.emit({"pinned": self.pinned, "x": self.x(), "y": self.y(), "style": self.orb.style_name})

    # ------------------------------------------------------------ мышь

    def enterEvent(self, _event) -> None:  # noqa: N802 (Qt)
        self._set_buttons_visible(True)

    def leaveEvent(self, _event) -> None:  # noqa: N802 (Qt)
        self._set_buttons_visible(False)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt)
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt)
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt)
        if self._drag is not None:
            self._drag = None
            self._notify()

    def mouseDoubleClickEvent(self, _event) -> None:  # noqa: N802 (Qt)
        self.show_main.emit()

    def contextMenuEvent(self, event) -> None:  # noqa: N802 (Qt)
        menu = QMenu(self)
        pin = QAction("Поверх всех окон", menu, checkable=True, checked=self.pinned)
        pin.triggered.connect(lambda: self.set_pinned(not self.pinned))
        menu.addAction(pin)
        shapes = menu.addMenu("Форма")
        for key, title in STYLES.items():
            a = QAction(title, shapes, checkable=True, checked=self.orb.style_name == key)
            a.triggered.connect(lambda _=False, k=key: self.set_style(k))
            shapes.addAction(a)
        menu.addSeparator()
        menu.addAction("Открыть Axel", self.show_main.emit)
        menu.addAction("Скрыть мини-окно", self.hide_mini)
        menu.exec(event.globalPos())
