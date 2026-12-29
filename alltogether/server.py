import asyncio
import io
import re
import secrets
import time
from pathlib import Path

import qrcode
import qrcode.image.svg
from aiohttp import web
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

from . import __version__
from .audio import MemberTrack, RingBuffer
from .mute import Muter
from .net import local_addresses

WEB = Path(__file__).parent / "web"
MAX_MEMBERS = 12


def stereo_sdp(sdp):
    """Ask for stereo Opus; without this browsers may decode in mono."""
    match = re.search(r"a=rtpmap:(\d+) opus/48000", sdp, re.I)
    if not match:
        return sdp
    pt = match.group(1)
    fmtp = re.search(rf"a=fmtp:{pt} [^\r\n]*", sdp)
    if fmtp:
        if "stereo=1" in fmtp.group(0):
            return sdp
        return sdp.replace(fmtp.group(0), fmtp.group(0) + ";stereo=1;sprop-stereo=1")
    return sdp.replace(match.group(0) + "/2", match.group(0) + f"/2\r\na=fmtp:{pt} stereo=1;sprop-stereo=1")


class Host:
    def __init__(self, capture_factory, port):
        self.ring = RingBuffer()
        self.capture = capture_factory(self.ring)
        self.port = port
        self.token = secrets.token_urlsafe(9)
        self.members = {}
        self.muter = Muter()
        self.error = ""
        self.quit = None        # set by the launcher

    def start_capture(self):
        try:
            self.capture.stop()
            self.capture.start()
            self.ring.last_write = time.monotonic()
            self.error = ""
        except Exception as exc:  # shown on the control panel
            self.error = f"Audio capture failed: {exc}"

    async def watchdog(self):
        """Restart capture when audio stops arriving (e.g. the output device changed)."""
        while True:
            await asyncio.sleep(3)
            if time.monotonic() - self.ring.last_write > 3:
                self.start_capture()

    async def drop(self, member_id):
        member = self.members.pop(member_id, None)
        if member:
            member["track"].stop()
            await member["pc"].close()

    async def close(self):
        for member_id in list(self.members):
            await self.drop(member_id)
        self.capture.stop()
        self.muter.restore()

    # ---- members -------------------------------------------------------

    def check_token(self, data):
        if not secrets.compare_digest(str(data.get("token", "")).encode(), self.token.encode()):
            raise web.HTTPForbidden(text="Scan the QR code on the host again.")

    async def offer(self, request):
        data = await request.json()
        self.check_token(data)
        if len(self.members) >= MAX_MEMBERS:
            raise web.HTTPServiceUnavailable(text="The room is full.")
        # No STUN/TURN servers: everything stays on the local network.
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        member_id = secrets.token_hex(6)
        track = MemberTrack(self.ring, data.get("delay", 0))
        self.members[member_id] = {"pc": pc, "track": track, "name": str(data.get("name", "Phone"))[:30]}

        @pc.on("connectionstatechange")
        async def changed():
            if pc.connectionState in ("failed", "closed"):
                await self.drop(member_id)

        try:
            await pc.setRemoteDescription(RTCSessionDescription(data["sdp"], "offer"))
            pc.addTrack(track)
            await pc.setLocalDescription(await pc.createAnswer())
        except Exception:
            await self.drop(member_id)
            raise web.HTTPBadRequest(text="Could not set up audio.")
        return web.json_response({"id": member_id, "sdp": stereo_sdp(pc.localDescription.sdp)})

    async def member_update(self, request):
        data = await request.json()
        self.check_token(data)
        member = self.members.get(data.get("id"))
        if not member:
            raise web.HTTPNotFound()
        if data.get("leave"):
            await self.drop(data["id"])
        elif "delay" in data:
            member["track"].set_delay(data["delay"])
        return web.json_response({"ok": True})

    # ---- host control panel (this computer only) ----------------------

    def check_local(self, request, change=False):
        name = request.host.rsplit(":", 1)[0]
        if request.remote not in ("127.0.0.1", "::1") or name not in ("127.0.0.1", "localhost"):
            raise web.HTTPForbidden()
        if change and request.headers.get("X-Host") != "1":
            raise web.HTTPForbidden()

    async def panel(self, request):
        self.check_local(request)
        return web.FileResponse(WEB / "host.html")

    async def status(self, request):
        self.check_local(request)
        try:
            muted = self.muter.is_muted()
        except Exception:
            muted = False
        return web.json_response({
            "version": __version__, "error": self.error, "source": self.capture.name,
            "level": self.ring.level, "muted": muted, "canMute": self.muter.available,
            "links": [f"http://{ip}:{self.port}/?k={self.token}" for ip in local_addresses()],
            "members": [{"name": m["name"], "delay": m["track"].delay_ms,
                         "state": m["pc"].connectionState} for m in self.members.values()],
        })

    async def qr(self, request):
        self.check_local(request)
        image = qrcode.make(request.query.get("u", ""), image_factory=qrcode.image.svg.SvgPathFillImage)
        buffer = io.BytesIO()
        image.save(buffer)
        return web.Response(body=buffer.getvalue(), content_type="image/svg+xml")

    async def control(self, request):
        self.check_local(request, change=True)
        action = (await request.json()).get("action")
        if action in ("mute", "unmute"):
            try:
                self.muter.set(action == "mute")
            except Exception as exc:
                self.error = f"Mute failed: {exc}"
        elif action == "restart":
            self.start_capture()
        elif action == "quit" and self.quit:
            asyncio.get_running_loop().call_later(0.3, self.quit)
        return web.json_response({"ok": True})

    async def index(self, request):
        return web.FileResponse(WEB / "member.html")

    def app(self):
        app = web.Application(client_max_size=64 * 1024)
        app.add_routes([
            web.get("/", self.index),
            web.post("/api/offer", self.offer),
            web.post("/api/member", self.member_update),
            web.get("/host", self.panel),
            web.get("/api/status", self.status),
            web.get("/api/qr", self.qr),
            web.post("/api/control", self.control),
        ])
        return app
