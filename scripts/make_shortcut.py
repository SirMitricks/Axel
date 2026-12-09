"""Создать ярлык Axel на рабочем столе (и в меню «Пуск»).

    .venv\\Scripts\\python scripts\\make_shortcut.py

Ярлык запускает pythonw.exe Axel.pyw из этой папки: окно без консоли,
со своей иконкой (assets/axel.ico рисуется здесь же).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def make_icon() -> Path:
    from PySide6.QtWidgets import QApplication
    from gui import theme
    app = QApplication.instance() or QApplication([])  # noqa: F841 — нужен для QPixmap
    path = ROOT / "assets" / "axel.ico"
    path.parent.mkdir(exist_ok=True)
    pm = theme.make_pixmap("#4f8cff", 256)
    if not pm.save(str(path), "ICO"):
        png = path.with_suffix(".png")
        pm.save(str(png), "PNG")
        return png
    return path


def desktop_dir() -> Path:
    from commands.folders import known_folder
    return known_folder("desktop")


def create(link: Path, icon: Path) -> None:
    pyw = Path(sys.executable).with_name("pythonw.exe")
    target = pyw if pyw.exists() else Path(sys.executable)
    ps = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:AXEL_LNK);"
        "$s.TargetPath = $env:AXEL_TARGET; $s.Arguments = $env:AXEL_ARGS;"
        "$s.WorkingDirectory = $env:AXEL_DIR; $s.IconLocation = $env:AXEL_ICON;"
        "$s.Description = 'Axel — голосовой помощник'; $s.Save()"
    )
    env = dict(os.environ, AXEL_LNK=str(link), AXEL_TARGET=str(target),
               AXEL_ARGS=f'"{ROOT / "Axel.pyw"}"', AXEL_DIR=str(ROOT), AXEL_ICON=str(icon))
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, env=env)


def main() -> int:
    if sys.platform != "win32":
        print("Ярлыки создаются только в Windows")
        return 1
    icon = make_icon()
    desk = desktop_dir() / "Axel.lnk"
    create(desk, icon)
    start = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Axel.lnk"
    create(start, icon)
    print(f"Готово: {desk}\n        {start}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
