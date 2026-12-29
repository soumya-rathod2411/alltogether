"""Shared audio buffer and the per-member WebRTC track that reads from it."""
import asyncio
import fractions
import threading
import time

import numpy as np
from aiortc.mediastreams import MediaStreamError, MediaStreamTrack
from av import AudioFrame

RATE = 48000
FRAME = 960                  # 20 ms
BASE = RATE * 40 // 1000     # safety buffer against uneven capture
DRIFT = RATE * 80 // 1000    # resync when a reader strays further than this
MAX_DELAY_MS = 1000


class RingBuffer:
    """Stereo int16 at 48 kHz. Written by the capture thread, read by all members."""

    def __init__(self, seconds=4):
        self.data = np.zeros((RATE * seconds, 2), dtype=np.int16)
        self.head = 0            # total samples ever written
        self.level = 0.0         # recent peak, 0..1, for the host's meter
        self.last_write = time.monotonic()
        self.lock = threading.Lock()

    def write(self, samples):
        """samples: int16 array of shape (n, 2)."""
        if not len(samples):
            return
        size = len(self.data)
        samples = samples[-size:]
        with self.lock:
            start = self.head % size
            first = min(len(samples), size - start)
            self.data[start:start + first] = samples[:first]
            self.data[:len(samples) - first] = samples[first:]
            self.head += len(samples)
            self.level = float(np.abs(samples.astype(np.int32)).max()) / 32768
            self.last_write = time.monotonic()

    def read(self, pos, n):
        size = len(self.data)
        with self.lock:
            return self.data[np.arange(pos, pos + n) % size].copy()


class MemberTrack(MediaStreamTrack):
    kind = "audio"

    def __init__(self, ring, delay_ms=0):
        super().__init__()
        self.contentHint = "music"   # Opus music mode rather than speech mode
        self.ring = ring
        self.pos = None
        self.pts = 0
        self.start = None
        self.set_delay(delay_ms)

    def set_delay(self, ms):
        self.delay_ms = max(0, min(MAX_DELAY_MS, int(ms)))
        self.pos = None              # jump to the new position on the next frame

    def next_block(self):
        head = self.ring.head
        target = head - BASE - self.delay_ms * RATE // 1000 - FRAME
        if self.pos is None or abs(self.pos - target) > DRIFT:
            self.pos = target
        if self.pos < 0 or self.pos + FRAME > head:
            if self.pos < 0:
                self.pos += FRAME
            return np.zeros((FRAME, 2), dtype=np.int16)
        block = self.ring.read(self.pos, FRAME)
        self.pos += FRAME
        return block

    async def recv(self):
        if self.readyState != "live":
            raise MediaStreamError
        if self.start is None:
            self.start = time.monotonic()
        else:
            self.pts += FRAME
            wait = self.start + self.pts / RATE - time.monotonic()
            if wait < -0.5:          # laptop slept or stalled: do not burst
                self.start -= wait
            await asyncio.sleep(max(0, wait))
        frame = AudioFrame.from_ndarray(
            self.next_block().reshape(1, -1), format="s16", layout="stereo")
        frame.sample_rate = RATE
        frame.pts = self.pts
        frame.time_base = fractions.Fraction(1, RATE)
        return frame
