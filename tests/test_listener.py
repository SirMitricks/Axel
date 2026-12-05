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
