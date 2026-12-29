"""Web version: one host page and 4 member pages, with screen capture replaced by two tones.

Needs: npm install peerjs@1.5.5 peer qrcode-generator@2.0.4   (set NODE_DIR to that folder)
"""
import asyncio
import json
import os
import subprocess
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
MODULES = Path(os.environ.get("NODE_DIR", ROOT)) / "node_modules"
LIBS = {"peerjs.min.js": "peerjs/dist/peerjs.min.js", "qrcode.js": "qrcode-generator/dist/qrcode.js"}

FAKE = """
window.PEER_OPTIONS = {host:'127.0.0.1', port:9123, path:'/', secure:false, config:{iceServers:[]}};
if (navigator.mediaDevices) navigator.mediaDevices.getDisplayMedia = async () => {
  const ctx = new AudioContext(), out = ctx.createMediaStreamDestination(), merge = ctx.createChannelMerger(2);
  [440, 880].forEach((hz, i) => { const o = ctx.createOscillator(); o.frequency.value = hz; o.connect(merge, 0, i); o.start(); });
  merge.connect(out); await ctx.resume(); return out.stream;
};
"""

PROBE = """async () => {
  const ctx = new AudioContext(); await ctx.resume();
  const split = ctx.createChannelSplitter(2);
  ctx.createMediaStreamSource(document.getElementById('audio').srcObject).connect(split);
  const nodes = [0, 1].map(i => { const a = ctx.createAnalyser(); a.fftSize = 8192; split.connect(a, i); return a; });
  await new Promise(r => setTimeout(r, 1000));
  return nodes.map(a => { const f = new Float32Array(a.frequencyBinCount); a.getFloatFrequencyData(f);
    return Math.round(f.indexOf(Math.max(...f)) * ctx.sampleRate / a.fftSize); });
}"""


async def serve_lib(route):
    name = route.request.url.rsplit("/", 1)[1]
    await route.fulfill(body=(MODULES / LIBS[name]).read_text(), content_type="application/javascript")


async def main():
    signal = subprocess.Popen(["node", "-e",
        f"require('{MODULES}/peer').PeerServer({{host:'127.0.0.1',port:9123,path:'/'}})"])
    web = subprocess.Popen(["python3", "-m", "http.server", "9124", "-d", str(ROOT / "docs"), "--bind", "127.0.0.1"],
                           stderr=subprocess.DEVNULL)
    try:
        await asyncio.sleep(1.5)
        async with async_playwright() as p:
            browser = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required",
                                                    "--disable-features=WebRtcHideLocalIpsWithMdns"])
            errors = []

            async def page_for(url):
                context = await browser.new_context()
                await context.add_init_script(FAKE)
                await context.route("https://cdn.jsdelivr.net/**", serve_lib)
                page = await context.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                await page.goto(url)
                return page

            host = await page_for("http://127.0.0.1:9124/app.html")
            await host.click("#beHost")
            await host.wait_for_selector("#qr svg", timeout=15000)
            url = await host.text_content("#url")
            members = []
            for i in range(4):
                page = await page_for(url)
                await page.fill("#name", f"Phone {i + 1}")
                await page.click("#join")
                members.append(page)
            for i, page in enumerate(members):
                await page.wait_for_function("document.getElementById('state').textContent === 'Listening'", timeout=20000)
                heard = await page.evaluate(PROBE)
                print(f"phone {i + 1} hears {heard}")
                assert abs(heard[0] - 440) < 15 and abs(heard[1] - 880) < 15
            await members[0].fill("#delay", "400")
            await asyncio.sleep(1)
            listed = await host.text_content("#members")
            assert "Phone 1: delay 400 ms" in listed, listed
            assert await host.text_content("#count") == "4"
            print("delay reaches the host")
            await members[1].close()
            await host.wait_for_function("document.getElementById('count').textContent === '3'", timeout=40000)
            print("closed phone is removed")
            await host.screenshot(path="/tmp/web_host.png", full_page=True)
            await host.click("#stop")
            assert not errors, errors
            await browser.close()
        print("ALL PASSED")
    finally:
        signal.terminate()
        web.terminate()


asyncio.run(main())
