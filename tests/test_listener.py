import threading

from core.listener import Listener


class FakeStream:
    def __init__(self, **kw):
        self.kw = kw
        self.callback = kw["callback"]
        self.started = self.closed = False

    def start(self):
        self.started = True

    def stop(self):
        pass

    def close(self):
        self.closed = True

    def push(self, data: bytes):
        self.callback(data, len(data) // 2, None, None)


def make():
    streams = []

    def factory(**kw):
        s = FakeStream(**kw)
        streams.append(s)
        return s

    lst = Listener(sample_rate=16000, device="USB", blocksize=4000,
                   stream_factory=factory, poll_interval=0.01)
    return lst, streams


def test_stream_params():
    lst, streams = make()
    with lst:
        kw = streams[0].kw
        assert kw["samplerate"] == 16000 and kw["channels"] == 1
        assert kw["dtype"] == "int16" and kw["device"] == "USB"
        assert streams[0].started
    assert streams[0].closed


def test_chunks_in_order_and_timeout():
    lst, streams = make()
    with lst:
        for b in (b"a", b"b", b"c"):
            streams[0].push(b)
        assert list(lst.chunks(timeout=0.05)) == [b"a", b"b", b"c"]


def test_pause_drops_and_resume_clears():
    lst, streams = make()
    with lst:
        s = streams[0]
        s.push(b"before")
        lst.pause()
        assert lst.paused
        s.push(b"during")
        lst.resume()
        s.push(b"after")
        assert list(lst.chunks(timeout=0.05)) == [b"after"]


def test_clear():
    lst, streams = make()
    with lst:
        streams[0].push(b"x")
        lst.clear()
        assert list(lst.chunks(timeout=0.05)) == []


def test_stop_ends_generator():
    lst, streams = make()
    lst.start()
    got = []
    t = threading.Thread(target=lambda: got.extend(lst.chunks()))
    t.start()
    streams[0].push(b"x")
    lst.stop()
    t.join(timeout=2)
    assert not t.is_alive()


DEVICES = [
    {"name": "Переназначение звуковых устр. - Input", "max_input_channels": 2, "hostapi": 0},
    {"name": "Микрофон (2- FaceCam 1000X)", "max_input_channels": 1, "hostapi": 0},
    {"name": "Микрофон (USB Audio Device)", "max_input_channels": 1, "hostapi": 0},
    {"name": "Динамики (USB Audio Device)", "max_input_channels": 0, "hostapi": 0},
    {"name": "Микрофон (USB Audio Device)", "max_input_channels": 1, "hostapi": 1},
    {"name": "Микрофон (USB Audio Device)", "max_input_channels": 1, "hostapi": 2},
]
HOSTAPIS = [{"name": "MME"}, {"name": "Windows DirectSound"}, {"name": "Windows WASAPI"}]


def test_resolve_device_prefers_mme():
    from core.listener import resolve_device

    assert resolve_device("USB Audio", DEVICES, HOSTAPIS) == 2
    assert resolve_device("facecam", DEVICES, HOSTAPIS) == 1


def test_resolve_device_prefers_driver_order_not_list_order():
    from core.listener import resolve_device

    hostapis = [{"name": "Windows WASAPI"}, {"name": "Windows DirectSound"}, {"name": "MME"}]
    assert resolve_device("USB Audio", DEVICES, hostapis) == 5  # MME в этом списке под №2


def test_resolve_device_passthrough_and_missing():
    from core.listener import resolve_device

    assert resolve_device(None, DEVICES, HOSTAPIS) is None
    assert resolve_device(3, DEVICES, HOSTAPIS) == 3
    assert resolve_device("Динамики", DEVICES, HOSTAPIS) is None  # не микрофон
    assert resolve_device("нет такого", DEVICES, HOSTAPIS) is None
