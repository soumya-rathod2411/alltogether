import sys
import types

import numpy as np

from alltogether.audio import RingBuffer
from alltogether.capture import MacCapture


def test_mac_capture_picks_blackhole(monkeypatch):
    class Stream:
        def __init__(self, **kw):
            self.kw = kw

        def start(self):
            self.kw["callback"](np.full((480, 2), 1000, dtype=np.int16), 480, None, None)

        def close(self):
            pass

    fake = types.SimpleNamespace(
        _terminate=lambda: None, _initialize=lambda: None, InputStream=Stream,
        query_devices=lambda: [{"name": "Microphone", "max_input_channels": 1},
                               {"name": "BlackHole 2ch", "max_input_channels": 2}])
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    ring = RingBuffer()
    capture = MacCapture(ring)
    capture.start()
    assert capture.name == "BlackHole 2ch" and capture.stream.kw["device"] == 1
    assert ring.head == 480
    capture.stop()
