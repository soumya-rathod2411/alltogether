"""Start the host with a test tone, join with 5 headless browsers, check audio and delay."""
import asyncio
import json
import subprocess
import sys
import urllib.request

from playwright.async_api import async_playwright

PORT = 8799
BASE = f"http://127.0.0.1:{PORT}"

# Measures the dominant frequency and level on each channel of what the page receives.
PROBE = """async () => {
  const ctx = new AudioContext(); await ctx.resume();
  const split = ctx.createChannelSplitter(2);
  ctx.createMediaStreamSource(document.getElementById('audio').srcObject).connect(split);
  const nodes = [0, 1].map(i => { const a = ctx.createAnalyser(); a.fftSize = 8192; split.connect(a, i); return a; });
  await new Promise(r => setTimeout(r, 1000));
  return nodes.map(a => {
    const f = new Float32Array(a.frequencyBinCount); a.getFloatFrequencyData(f);
    const i = f.indexOf(Math.max(...f));
    return [Math.round(i * ctx.sampleRate / a.fftSize), Math.round(f[i])];
  });
}"""


def status():
    return json.load(urllib.request.urlopen(BASE + "/api/status"))


async def main():
    server = subprocess.Popen([sys.executable, "-m", "alltogether", "--tone", "--no-ui", "--port", str(PORT)],
                              stdout=subprocess.PIPE, text=True)
    try:
        server.stdout.readline()
        token = status()["links"][0].split("k=")[1]
        async with async_playwright() as p:
            browser = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
            pages, errors = [], []
            for i in range(5):
                page = await (await browser.new_context()).new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                await page.goto(f"{BASE}/?k={token}")
                await page.fill("#name", f"Phone {i + 1}")
                await page.click("#join")
                pages.append(page)
            for page in pages:
                await page.wait_for_function("document.getElementById('state').textContent === 'Listening'", timeout=20000)
            await asyncio.sleep(3)
            for i, page in enumerate(pages):
                left, right = await page.evaluate(PROBE)
                print(f"phone {i + 1}: left {left}  right {right}")
                assert abs(left[0] - 440) < 15 and abs(right[0] - 880) < 15, "wrong audio or not stereo"
                print("  ", await page.text_content("#stats"))

            await pages[0].fill("#delay", "400")
            await asyncio.sleep(1)
            delays = sorted(m["delay"] for m in status()["members"])
            assert delays == [0, 0, 0, 0, 400], delays
            print("per-phone delay reaches the host:", delays)

            await pages[1].click("#leave")
            await asyncio.sleep(1)
            assert len(status()["members"]) == 4
            print("leave works")

            bad = await (await browser.new_context()).new_page()
            await bad.goto(f"{BASE}/?k=wrong")
            await bad.click("#join")
            await asyncio.sleep(2)
            assert "Scan the QR" in await bad.text_content("#state")
            print("wrong key rejected")

            panel = await browser.new_page(viewport={"width": 600, "height": 1100})
            panel.on("pageerror", lambda e: errors.append(str(e)))
            await panel.goto(BASE + "/host")
            await panel.click("#test")
            await asyncio.sleep(2.5)
            await panel.screenshot(path="/tmp/host.png")
            await pages[0].set_viewport_size({"width": 390, "height": 760})
            await pages[0].screenshot(path="/tmp/member.png")
            assert not errors, errors
            await browser.close()
        print("ALL PASSED")
    finally:
        server.terminate()


asyncio.run(main())
