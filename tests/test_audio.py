import numpy as np

from alltogether.audio import BASE, FRAME, RingBuffer, MemberTrack


def ramp(start, n):
    values = (np.arange(start, start + n) % 30000).astype(np.int16)
    return np.stack([values, values], axis=1)


def test_delay_reads_older_audio():
    ring = RingBuffer()
    ring.write(ramp(0, 96000))
    live, late = MemberTrack(ring, 0), MemberTrack(ring, 500)
    assert (int(live.next_block()[0, 0]) - int(late.next_block()[0, 0])) % 30000 == 24000
    assert live.pos == 96000 - BASE


def test_underrun_is_silent_and_wraparound_is_clean():
    ring = RingBuffer(seconds=1)
    for i in range(300):
        ring.write(ramp(i * 480, 480))
    track = MemberTrack(ring)
    block = track.next_block()
    assert np.all(np.diff(block[:, 0].astype(int)) % 30000 == 1)
    for _ in range(3):
        track.next_block()
    assert not track.next_block().any()
