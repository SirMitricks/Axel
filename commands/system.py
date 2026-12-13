"""Управление системой Windows: блокировка, сон, выключение и перезагрузка
(с подтверждением), «свернуть все окна», скриншот, корзина, загрузка ПК.

Действия, после которых Axel не успеет договорить (сон, блокировка),
выполняются с задержкой в пару секунд, после ответа.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from commands import numwords
from commands.extras import parse_duration
from commands.phrases import say
from core.context import CONTEXT

VK_LWIN, VK_D, VK_SNAPSHOT = 0x5B, 0x44, 0x2C
KEYEVENTF_KEYUP = 0x2
DELAY = 2.5  # секунд до сна/блокировки: чтобы ответ успел прозвучать


def _require_windows() -> None:
    if sys.platform != "win32":
        raise OSError("эта команда работает только в Windows")


def _later(fn, delay: float = DELAY) -> None:
    t = threading.Timer(delay, fn)
    t.daemon = True
    t.start()


def _keys(*vks: int) -> None:
    """Нажать сочетание: все клавиши вниз, потом вверх в обратном порядке."""
    _require_windows()
    import ctypes
    user32 = ctypes.windll.user32
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def _run(cmd: list[str]) -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(cmd, capture_output=True, creationflags=flags)


# ---------------------------------------------------------------- команды

def lock(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    _require_windows()
    import ctypes
    _later(lambda: ctypes.windll.user32.LockWorkStation())
    return say("sys_lock", lang)


def sleep(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    _require_windows()
    import ctypes

    def go() -> None:
        # SetSuspendState(hibernate=False, force=True, wakeup_events_disabled=False)
        ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
    _later(go, DELAY + 1)
    return say("sys_sleep", lang)


def _delay_seconds(text: str) -> int:
    words = text.split()
    if "через" in words or "in" in words:
        idx = words.index("через") if "через" in words else words.index("in")
        secs = parse_duration(" ".join(words[idx:]))
        if secs:
            return secs
    return 15  # чтобы успеть сказать «отмени выключение»


def _human_delay(secs: int, lang: str) -> tuple[str, str]:
    from commands.extras import _human
    return _human(secs, lang, accusative=True)


def power(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    """«выключи компьютер», «перезагрузи компьютер через 10 минут» — сначала вопрос."""
    _require_windows()
    restart = any(w.startswith(("перезагру", "перезапус", "ребут", "restart", "reboot")) for w in text.split())
    secs = _delay_seconds(text)
    flag = "/r" if restart else "/s"

    def yes() -> str:
        _run(["shutdown", flag, "/t", str(secs)])
        return say("sys_restart_ok" if restart else "sys_shutdown_ok", lang)

    CONTEXT.ask(yes, lambda: say("op_cancelled", lang), lang)
    shown, spoken = _human_delay(secs, lang)
    tmpl = say("sys_restart_confirm" if restart else "sys_shutdown_confirm", lang, w="{w}")
    return tmpl.replace("{w}", shown), tmpl.replace("{w}", spoken)


def cancel_power(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    _require_windows()
    _run(["shutdown", "/a"])
    return say("sys_power_cancelled", lang)


def minimize_all(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    _keys(VK_LWIN, VK_D)
    return say("sys_minimize", lang)


def screenshots_folder() -> Path:
    from commands.folders import known_folder
    return known_folder("pictures") / "Screenshots"


def screenshot(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    """Win+PrtSc: Windows сама сохраняет снимок в «Изображения\\Снимки экрана»."""
    _keys(VK_LWIN, VK_SNAPSHOT)
    CONTEXT.remember("screenshot", folder=screenshots_folder())
    return say("sys_screenshot", lang)


def empty_bin(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    _require_windows()

    def yes() -> str:
        import ctypes
        # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
        # 0 — готово; 0x8000FFFF и подобное бывает, если корзина уже пуста
        return say("sys_bin_cleared" if res in (0, -2147418113) else "error_short", lang)

    CONTEXT.ask(yes, lambda: say("op_cancelled", lang), lang)
    return say("sys_bin_confirm", lang)


def open_bin(text: str, lang: str = "ru", alt_texts: list[str] | None = None) -> str:
    _require_windows()
    os.startfile("shell:RecycleBinFolder")  # type: ignore[attr-defined]
    return say("sys_bin_open", lang)


def _memory() -> tuple[float, float] | None:
    """(занято ГБ, всего ГБ)."""
    try:
        import psutil
        vm = psutil.virtual_memory()
        return (vm.total - vm.available) / 2 ** 30, vm.total / 2 ** 30
    except ImportError:
        pass
    if sys.platform != "win32":
        return None
    import ctypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(st)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return (st.ullTotalPhys - st.ullAvailPhys) / 2 ** 30, st.ullTotalPhys / 2 ** 30


def _cpu() -> int | None:
    try:
        import psutil
        return round(psutil.cpu_percent(interval=0.4))
    except ImportError:
        return None


def _pct_word(n: int, lang: str) -> str:
    from commands.info import plural
    return "percent" if lang == "en" else plural(n, "процент", "процента", "процентов")


def status(text: str, lang: str = "ru", alt_texts: list[str] | None = None):
    cpu, mem = _cpu(), _memory()
    if cpu is None and mem is None:
        return say("sys_status_unknown", lang)
    en = lang == "en"
    shown, spoken = [], []
    if cpu is not None:
        shown.append(f"{'CPU' if en else 'процессор'} {cpu}%")
        spoken.append(f"{'processor' if en else 'процессор'} "
                      f"{numwords.en_cardinal(cpu) if en else numwords.ru_cardinal(cpu)} "
                      f"{_pct_word(cpu, lang)}")
    if mem is not None:
        used, total = mem
        pct = round(used / total * 100)
        shown.append(f"{'memory' if en else 'память'} {used:.1f} / {total:.1f} ГБ ({pct}%)".replace(
            "ГБ", "GB" if en else "ГБ"))
        spoken.append(f"{'memory' if en else 'память'} "
                      f"{numwords.en_cardinal(pct) if en else numwords.ru_cardinal(pct)} "
                      f"{_pct_word(pct, lang)}")
    head = say("sys_status", lang)
    tail = ""
    if (cpu or 0) >= 85 or (mem and mem[0] / mem[1] >= 0.9):
        tail = ". " + say("sys_status_heavy", lang)
    return head + " " + ", ".join(shown) + tail, head + " " + ", ".join(spoken) + tail
