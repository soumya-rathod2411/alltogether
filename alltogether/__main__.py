import argparse
import asyncio
import logging
import os
import sys
import threading
import webbrowser

from aiohttp import web

from . import capture
from .server import Host


def tray_icon(panel_url, on_quit):
    try:
        import pystray
        from PIL import Image, ImageDraw

        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.ellipse((2, 2, 62, 62), fill=(99, 91, 255))
        draw.polygon([(24, 18), (24, 46), (48, 32)], fill="white")
        icon = pystray.Icon("AllTogether", image, "AllTogether", pystray.Menu(
            pystray.MenuItem("Open control panel", lambda: webbrowser.open(panel_url), default=True),
            pystray.MenuItem("Quit", lambda: on_quit())))
        return icon
    except Exception as exc:
        logging.warning("No tray icon: %s", exc)
        return None


async def serve(args, ready, stop):
    host = Host(lambda ring: capture.create(ring, args.tone), args.port)
    host.quit = stop.set
    runner = web.AppRunner(host.app(), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", args.port).start()
    host.start_capture()
    watchdog = asyncio.create_task(host.watchdog())
    ready(host)
    try:
        await stop.wait()
    finally:
        watchdog.cancel()
        await host.close()
        await runner.cleanup()


def main():
    parser = argparse.ArgumentParser(prog="alltogether")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--tone", action="store_true", help="send a test tone instead of system audio")
    parser.add_argument("--no-ui", action="store_true", help="no tray icon, do not open the browser")
    args = parser.parse_args()

    if sys.stderr is None:  # windowed .exe has no console
        sys.stdout = sys.stderr = open(os.path.join(os.path.expanduser("~"), "alltogether.log"), "w")
    logging.basicConfig(level=logging.WARNING)
    panel_url = f"http://127.0.0.1:{args.port}/host"

    loop = asyncio.new_event_loop()
    stop = asyncio.Event()
    state = {"icon": None}

    def quit_app():
        loop.call_soon_threadsafe(stop.set)

    def ready(host):
        print(f"Control panel: {panel_url}", flush=True)
        if not args.no_ui:
            webbrowser.open(panel_url)

    def run():
        try:
            loop.run_until_complete(serve(args, ready, stop))
        except OSError as exc:
            logging.error("Could not start (already running?): %s", exc)
            if not args.no_ui:
                webbrowser.open(panel_url)
        finally:
            if state["icon"]:
                state["icon"].stop()

    if not args.no_ui:
        state["icon"] = tray_icon(panel_url, quit_app)
    if state["icon"] is None:
        try:
            run()
        except KeyboardInterrupt:
            pass
        return
    # The tray icon needs the main thread; the server runs beside it.
    worker = threading.Thread(target=run)
    worker.start()
    state["icon"].run()
    quit_app()
    worker.join()


if __name__ == "__main__":
    main()
