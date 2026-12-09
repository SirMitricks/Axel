"""Запуск Axel с окном, без консоли: двойной щелчок или ярлык на рабочем столе.

pythonw.exe Axel.pyw             — окно
pythonw.exe Axel.pyw --minimized — сразу в трей (так запускает автозагрузка)
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

# У pythonw нет консоли: вывод print() и ошибки пишем в файл, чтобы их было видно.
os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
if sys.stdout is None or sys.stderr is None:
    _out = open(os.path.join(ROOT, "logs", "axel-console.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _out
    sys.stderr = sys.stderr or _out

import main  # noqa: E402
from core.config import load_config  # noqa: E402
from gui.app import run_gui  # noqa: E402

if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main._setup_console()
    hidden = True if "--minimized" in sys.argv else None
    sys.exit(run_gui(load_config(), start_hidden=hidden))
