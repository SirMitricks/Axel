"""Запуск Axel с окном, без консоли: двойной щелчок или ярлык на рабочем столе.

pythonw.exe Axel.pyw             — окно
pythonw.exe Axel.pyw --minimized — сразу в трей (так запускает автозагрузка)

Из этого же файла собирается Axel.exe (installer/axel.spec).
"""
import os
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import paths  # noqa: E402

os.chdir(paths.app_dir())
paths.prepare_user_dir()

# У pythonw нет консоли: вывод print() и ошибки пишем в файл, чтобы их было видно.
_logs = paths.user_dir() / "logs"
_logs.mkdir(parents=True, exist_ok=True)
if sys.stdout is None or sys.stderr is None:
    _out = open(_logs / "axel-console.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _out
    sys.stderr = sys.stderr or _out

import main  # noqa: E402
from core.config import load_config  # noqa: E402
from gui.app import run_gui  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":   # проверка сборки, см. core/selftest.py
        from core import selftest
        sys.exit(selftest.run(sys.argv[2]))
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main._setup_console()
    hidden = True if "--minimized" in sys.argv else None
    sys.exit(run_gui(load_config(), start_hidden=hidden))
