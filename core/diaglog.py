"""Диагностический лог Axel: logs/axel-diagnostics.log.

Простой текст, чтобы его можно было открыть, скопировать и отправить для
разбора ошибок. На каждую команду — запись: что услышали распознаватели
(русский, английский, названия), какую команду выбрал Axel, что ответил,
сколько это заняло. Плюс ошибки с трассировкой, активации и смены режима.

Файл ограничен ~1 МБ (плюс два старых: .1, .2), чтобы не разрастался.
Пока setup() не вызван (например, в тестах), ничего не пишется.
"""
from __future__ import annotations

import logging
import logging.handlers
import platform
import sys
from pathlib import Path

from core import paths

LOG_DIR = paths.user_dir() / "logs"
FILE_NAME = "axel-diagnostics.log"
MAX_BYTES = 1_000_000
BACKUPS = 2

log = logging.getLogger("axel.diag")
log.propagate = False
log.setLevel(logging.INFO)
_handler: logging.Handler | None = None


def path() -> Path:
    return LOG_DIR / FILE_NAME


def setup(cfg: dict | None = None, mode: str = "console") -> Path:
    """Включить запись в файл. Повторный вызов ничего не меняет."""
    global _handler
    if _handler is None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _handler = logging.handlers.RotatingFileHandler(
            path(), maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
        _handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
        log.addHandler(_handler)
    stt = ((cfg or {}).get("stt") or {}).get("engine", "?")
    tts = ((cfg or {}).get("tts") or {}).get("engine", "?")
    from core.version import VERSION
    log.info("=== ЗАПУСК Axel %s (%s) | Windows %s | Python %s | распознавание=%s | голос=%s",
             VERSION, mode, platform.release(), sys.version.split()[0], stt, tts)
    return path()


def _q(text: str | None) -> str:
    return '"' + (text or "").replace("\n", " ") + '"'


def command(text: str, alt: dict | None, intent: str, lang: str, reply_text: str,
            seconds: float, source: str = "голос") -> None:
    alt = alt or {}
    extra = "".join(f" {k}={_q(v)}" for k, v in alt.items() if v)
    log.info("КОМАНДА [%s] ru=%s%s\n    → %s (%s) за %.2f с\n    ← %s",
             source, _q(text), extra, intent, lang, seconds, _q(reply_text))


def event(message: str, *args) -> None:
    log.info(message, *args)


def error(message: str, exc: BaseException | None = None) -> None:
    log.error("ОШИБКА %s", message, exc_info=exc)


def tail(lines: int = 300) -> str:
    """Последние строки лога — для кнопки «Скопировать лог»."""
    p = path()
    try:
        data = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(data[-lines:])
