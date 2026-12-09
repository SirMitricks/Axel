"""Диски Windows: какие есть и какие из них съёмные (флешки)."""
from __future__ import annotations

import string
import sys
from dataclasses import dataclass
from pathlib import Path

DRIVE_REMOVABLE = 2


@dataclass(frozen=True)
class Drive:
    letter: str
    label: str
    removable: bool

    @property
    def path(self) -> Path:
        return Path(f"{self.letter}:\\")


def list_drives() -> list[Drive]:
    if sys.platform != "win32":
        return []
    import ctypes

    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    drives = []
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i):
            continue
        root = f"{letter}:\\"
        dtype = kernel32.GetDriveTypeW(root)
        buf = ctypes.create_unicode_buffer(261)
        ok = kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0)
        drives.append(Drive(letter, buf.value if ok else "", dtype == DRIVE_REMOVABLE))
    return drives


def removable_drives() -> list[Drive]:
    return [d for d in list_drives() if d.removable]
