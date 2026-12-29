"""Mute the laptop speakers (Windows)."""
import sys


class Muter:
    def __init__(self):
        self.original = None     # mute state before we first touched it

    def _endpoint(self):
        import comtypes
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        comtypes.CoInitialize()
        device = AudioUtilities.GetSpeakers()
        if hasattr(device, "EndpointVolume"):       # newer pycaw
            return device.EndpointVolume
        interface = device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
        return interface.QueryInterface(IAudioEndpointVolume)

    @property
    def available(self):
        return sys.platform == "win32"

    def is_muted(self):
        return bool(self._endpoint().GetMute()) if self.available else False

    def set(self, muted):
        if not self.available:
            return False
        endpoint = self._endpoint()
        if self.original is None:
            self.original = bool(endpoint.GetMute())
        endpoint.SetMute(int(muted), None)
        return muted

    def restore(self):
        if self.original is not None:
            self.set(self.original)
