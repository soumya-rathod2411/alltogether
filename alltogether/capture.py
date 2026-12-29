"""Audio sources. Add macOS / Linux support by writing another class with start() and stop()."""
import sys
import threading
import time

import numpy as np
from av import AudioFrame, AudioResampler

from .audio import RATE

LAYOUTS = {1: "mono", 2: "stereo", 4: "quad", 6: "5.1", 8: "7.1"}


class ToneCapture:
    """Test source: 440 Hz on the left, 880 Hz on the right."""
    name = "Test tone"

    def __init__(self, ring):
        self.ring = ring
        self._stop = threading.Event()

    def start(self):
        self._stop.clear()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        n, block = 0, RATE // 100
        began = time.monotonic()
        while not self._stop.is_set():
            t = np.arange(n, n + block) / RATE
            tone = np.stack([np.sin(2 * np.pi * 440 * t), np.sin(2 * np.pi * 880 * t)], axis=1)
            self.ring.write((tone * 8000).astype(np.int16))
            n += block
            time.sleep(max(0, began + n / RATE - time.monotonic()))

    def stop(self):
        self._stop.set()


class WasapiCapture:
    """Windows system audio through WASAPI loopback (whatever VLC, Chrome etc. play)."""

    def __init__(self, ring):
        self.ring = ring
        self.name = ""
        self.pa = self.stream = self.keepalive = None

    def start(self):
        import pyaudiowpatch as pyaudio

        self.pa = pyaudio.PyAudio()
        device = self.pa.get_default_wasapi_loopback()
        channels = int(device["maxInputChannels"])
        rate = int(device["defaultSampleRate"])
        layout = LAYOUTS.get(channels)
        if layout is None:
            raise RuntimeError(f"Unsupported channel count: {channels}. Set the output to Stereo.")
        self.name = device["name"]
        resampler = AudioResampler(format="s16", layout="stereo", rate=RATE)

        def on_audio(data, frame_count, time_info, status):
            samples = np.frombuffer(data, dtype=np.int16).reshape(1, -1)
            frame = AudioFrame.from_ndarray(samples.copy(), format="s16", layout=layout)
            frame.sample_rate = rate
            for out in resampler.resample(frame):
                self.ring.write(out.to_ndarray().reshape(-1, 2))
            return (None, pyaudio.paContinue)

        # Loopback delivers nothing while the PC is silent, so play silence to keep it flowing.
        speakers = self.pa.get_default_wasapi_device(d_out=True)
        out_channels = int(speakers["maxOutputChannels"])

        def silence(data, frame_count, time_info, status):
            return (bytes(frame_count * out_channels * 2), pyaudio.paContinue)

        self.keepalive = self.pa.open(
            format=pyaudio.paInt16, channels=out_channels,
            rate=int(speakers["defaultSampleRate"]), output=True,
            output_device_index=speakers["index"], stream_callback=silence)
        self.stream = self.pa.open(
            format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
            input_device_index=device["index"], frames_per_buffer=rate // 100,
            stream_callback=on_audio)

    def stop(self):
        for stream in (self.stream, self.keepalive):
            try:
                if stream:
                    stream.stop_stream()
                    stream.close()
            except OSError:
                pass             # device was unplugged
        if self.pa:
            self.pa.terminate()
        self.pa = self.stream = self.keepalive = None


class MacCapture:
    """macOS system audio, routed through the free BlackHole virtual device."""

    def __init__(self, ring):
        self.ring = ring
        self.name = ""
        self.stream = None

    def start(self):
        import sounddevice as sd

        sd._terminate()      # rescan, so a newly installed or replugged device appears
        sd._initialize()
        for index, device in enumerate(sd.query_devices()):
            if "blackhole" in device["name"].lower() and device["max_input_channels"] >= 2:
                break
        else:
            raise RuntimeError("BlackHole not found. Install BlackHole 2ch and select it as the sound output.")
        self.name = device["name"]

        def on_audio(indata, frames, time_info, status):
            self.ring.write(indata.copy())

        self.stream = sd.InputStream(device=index, channels=2, samplerate=RATE, dtype="int16",
                                     blocksize=RATE // 100, callback=on_audio)
        self.stream.start()

    def stop(self):
        if self.stream:
            self.stream.close()
            self.stream = None


def create(ring, tone=False):
    if tone:
        return ToneCapture(ring)
    if sys.platform == "win32":
        return WasapiCapture(ring)
    if sys.platform == "darwin":
        return MacCapture(ring)
    raise SystemExit("Hosting works on Windows and macOS. Use --tone to test elsewhere.")
