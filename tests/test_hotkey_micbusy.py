import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.hotkey import parse_hotkey  # noqa: E402
from core import micbusy  # noqa: E402


def test_parse_hotkey():
    assert parse_hotkey("ctrl+alt+a") == (0x3, ord("A"))
    assert parse_hotkey("Ctrl + Shift + F12") == (0x6, 0x7B)
    with pytest.raises(ValueError):
        parse_hotkey("ctrl+alt")


def test_own_executable_excluded_format():
    own = micbusy.own_executables()
    assert all("\\" not in p and p == p.lower() for p in own)


@pytest.mark.skipif(sys.platform != "win32", reason="только Windows")
def test_apps_using_mic_runs():
    assert isinstance(micbusy.apps_using_mic(), list)


def test_non_windows_returns_empty(monkeypatch):
    monkeypatch.setattr(micbusy.sys, "platform", "linux")
    assert micbusy.apps_using_mic() == []
