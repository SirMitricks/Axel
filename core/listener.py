"""Захват звука с микрофона.

Listener открывает поток sounddevice (16 кГц, моно, int16) и складывает
чанки в очередь, а chunks() отдаёт их по одному. На время голосового ответа
поток ставится на паузу (pause/resume), чтобы Axel не распознавал сам себя.
Слово активации живёт отдельно, в core/wakeword.py.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Any, Callable, Iterator, Optional, Union

log = logging.getLogger(__name__)

Device = Union[int, str, None]


# порядок звуковых драйверов Windows: MME и DirectSound принимают 16 кГц,
# WASAPI в общем режиме работает только на родной частоте устройства
HOSTAPI_PRIORITY = ("MME", "Windows DirectSound", "Windows WASAPI", "Windows WDM-KS")


def resolve_device(device: Device, devices: Optional[list] = None,
                   hostapis: Optional[list] = None) -> Device:
    """Номер микрофона по части названия.

    Windows показывает один и тот же микрофон несколько раз, через разные
    драйверы. Поэтому sounddevice с одним названием отвечает ошибкой
    «несколько устройств». Здесь из подходящих выбирается одно, с драйвером
    по HOSTAPI_PRIORITY. Если ничего не подошло — микрофон по умолчанию (None).
    """
    if not isinstance(device, str) or not device.strip():
        return device
    if devices is None or hostapis is None:
        import sounddevice as sd

        devices, hostapis = list(sd.query_devices()), list(sd.query_hostapis())
    wanted = device.strip().lower()
    matches = [
        (i, d) for i, d in enumerate(devices)
        if d.get("max_input_channels", 0) > 0 and wanted in d["name"].lower()
    ]
    if not matches:
        log.warning("микрофон %r не найден, беру микрофон по умолчанию", device)
        return None

    def rank(item):
        name = hostapis[item[1]["hostapi"]]["name"] if hostapis else ""
        return HOSTAPI_PRIORITY.index(name) if name in HOSTAPI_PRIORITY else len(HOSTAPI_PRIORITY)

    index, info = min(matches, key=rank)
    log.info("микрофон: %s (№%d)", info["name"], index)
    return index


def _sounddevice_stream(**kwargs):
    import sounddevice as sd

    return sd.RawInputStream(**kwargs)


def list_input_devices() -> list[tuple[int, str]]:
    """Список микрофонов: (номер, название)."""
    import sounddevice as sd

    return [
        (i, d["name"])
        for i, d in enumerate(sd.query_devices())
        if d.get("max_input_channels", 0) > 0
    ]


class Listener:
    def __init__(
        self,
        sample_rate: int = 16000,
        device: Device = None,
        blocksize: int = 4000,
        stream_factory: Callable[..., Any] = _sounddevice_stream,
        poll_interval: float = 0.1,
    ):
        self.sample_rate = sample_rate
        self.device = device
        self.blocksize = blocksize
        self._stream_factory = stream_factory
        self._poll = poll_interval
        self._queue: "queue.Queue[bytes]" = queue.Queue()
        self._paused = threading.Event()
        self._stream = None
        self._running = False

    # -- поток ------------------------------------------------------------

    def start(self) -> "Listener":
        if self._stream is not None:
            return self
        device = self.device
        if isinstance(device, str) and self._stream_factory is _sounddevice_stream:
            device = resolve_device(device)
        self._stream = self._stream_factory(
            samplerate=self.sample_rate,
            blocksize=self.blocksize,
            device=device,
            dtype="int16",
            channels=1,
            callback=self._callback,
        )
        self._stream.start()
        self._running = True
        log.info("микрофон открыт (устройство: %s)", self.device or "по умолчанию")
        return self

    def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def __enter__(self) -> "Listener":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    def _callback(self, indata, frames, time_info, status) -> None:
        # вызывается из потока звуковой карты: здесь только быстрые операции
        if status:
            log.debug("аудио: %s", status)
        if not self._paused.is_set():
            self._queue.put(bytes(indata))

    # -- чтение -----------------------------------------------------------

    def chunks(self, timeout: Optional[float] = None) -> Iterator[bytes]:
        """Отдавать чанки по мере поступления.

        Генератор заканчивается после stop() или, если задан timeout,
        когда новых чанков нет timeout секунд (например, всё время пауза).
        """
        last = time.monotonic()
        while self._running:
            try:
                chunk = self._queue.get(timeout=self._poll)
            except queue.Empty:
                if timeout is not None and time.monotonic() - last >= timeout:
                    return
                continue
            last = time.monotonic()
            yield chunk

    # -- пауза ------------------------------------------------------------

    def pause(self) -> None:
        """Перестать принимать звук (чанки выбрасываются)."""
        self._paused.set()

    def resume(self) -> None:
        """Снова принимать звук. Всё, что накопилось до паузы, сбрасывается."""
        self.clear()
        self._paused.clear()

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    def clear(self) -> None:
        """Очистить очередь непрочитанных чанков."""
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                return
