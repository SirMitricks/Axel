"""Мини-окно: живой элемент реагирует на состояние и речь, булавка, формы."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_speech_envelope_moves_only_while_speaking():
    from gui.mini import SpeechEnvelope
    env = SpeechEnvelope(seed=1)
    levels = [env.step(i * 0.025, True) for i in range(80)]
    assert max(levels) > 0.4 and min(levels[20:]) < max(levels[20:]) - 0.2   # дёргается
    for i in range(80, 160):
        last = env.step(i * 0.025, False)
    assert last < 0.01                                                          # затих


def test_orb_energy_follows_speaking_and_listening(qapp):
    from gui.mini import Orb
    orb = Orb()
    orb.set_state("слушаю")
    for _ in range(60):
        orb.tick(0.025)
    assert orb.calm > 0.9 and orb.energy < 0.05
    orb.set_speaking(True)
    peak = 0.0
    for _ in range(60):
        orb.tick(0.025)
        peak = max(peak, orb.energy)
    assert peak > 0.4


@pytest.mark.parametrize("style", ["liquid", "particles", "ring"])
def test_every_style_paints(qapp, style):
    from gui.mini import MiniWindow
    m = MiniWindow({"style": style})
    m.set_state("слушаю")
    m.set_speaking(True)
    m.orb.tick(0.05)
    assert not m.grab().isNull()


def test_pin_and_settings_are_reported(qapp):
    from gui.mini import MiniWindow
    m = MiniWindow({"pinned": False, "style": "nonsense"})
    assert m.orb.style_name == "liquid"
    assert not m.windowFlags() & Qt.WindowStaysOnTopHint
    got = []
    m.changed.connect(got.append)
    m.toggle_pin()
    assert m.windowFlags() & Qt.WindowStaysOnTopHint
    m.set_style("ring")
    assert got[-1]["pinned"] is True and got[-1]["style"] == "ring"
