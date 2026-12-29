# AllTogether

Watch a movie together on one laptop screen, each person hearing it on their own phone and earbuds.
The laptop captures its system audio and streams it over the local network (WebRTC, Opus).
Listeners only need a browser: scan the QR code and tap **Listen**.

**Status: early version.** Streaming is tested with simulated browsers on Linux using a test tone.
Windows and macOS audio capture, muting, the tray icon and real phones have not been tested yet.

## Web version (no install, untested on real devices)

`docs/` is a static site: `index.html` is the home page and `app.html` is the app. The computer hosts in Chrome or Edge, phones join by QR code.

**Publish on Vercel:** push this repo to GitHub, then in Vercel choose Add New > Project, import it,
set **Root Directory** to `docs`, Framework Preset **Other**, leave the build command empty and Deploy.

**Or GitHub Pages:** Settings > Pages > Deploy from a branch > `main`, folder `/docs`.

1. On the laptop, open your site, press **Open the app**, then **Host**, choose **Entire screen** and turn on **Share system audio**.
   (If your browser does not offer system audio, share the tab playing the movie with **Share tab audio**.)
2. Phones join the same network, scan the QR code and tap **Listen**.
3. Check whether the laptop speakers went silent. If not, note that muting the laptop may also mute the stream.

It needs internet: the page comes from GitHub and PeerJS's free public server introduces the devices.
Audio goes directly between laptop and phones, with no relay. Some hotspots block that; use the desktop app then.
Anyone with the link can join while you are sharing. Tablets and phones cannot host from a browser.

## Run it (Windows)

1. Install [Python 3.12](https://www.python.org/downloads/windows/).
2. Double-click `run.bat`. The first run downloads the libraries and needs internet.
3. When Windows Firewall asks, allow access on **both private and public** networks
   (phone hotspots are often treated as public).
4. The control panel opens in your browser. The app stays in the system tray; quit it from there.

A ready-made `AllTogether.exe` can be built by GitHub Actions: push a tag such as `v0.1.0`
and it appears under Releases.

## Run it (MacBook, untested)

1. Install Python 3.12 and [BlackHole 2ch](https://existential.audio/blackhole/).
2. In System Settings > Sound > Output, choose **BlackHole 2ch**. The speakers are now silent.
3. In Terminal, in this folder: `bash run.command`
4. Allow Terminal to use the **Microphone** when asked. macOS treats BlackHole as a microphone;
   without this the app captures silence. Allow incoming connections if the firewall asks.
5. Afterwards, switch the sound output back to your speakers.

On a Mac, skip the **Mute laptop speakers** step below; BlackHole already does it.

## Movie night

1. Each person connects their earbuds to their own phone.
2. Laptop and phones join the same hotspot or Wi-Fi. Any phone can provide the hotspot.
   Use 5 GHz if available.
3. Scan the QR code, enter a name, tap **Listen**.
4. Press **Mute laptop speakers** on the control panel and check the green bar still moves.
5. Do the sync test, then play the movie.

Streaming sites such as Hotstar use the hotspot's mobile data. The audio between laptop and phones does not.

## Lip sync

Phones and Bluetooth add delay, so sound arrives *after* the picture. The phone slider can only add
more delay (to bring faster earbuds level with the slowest). The picture itself has to be delayed.

1. Set every phone's delay to 0 and start the sync test.
2. The person hearing the beep latest raises **Picture delay** until flash and beep match.
3. Everyone else raises their phone delay until they match.
4. **VLC:** Tools > Track Synchronization > Audio track synchronization. Enter the picture delay as a
   **negative** number of seconds (250 ms is `-0.250`), which makes VLC send audio early.
   VLC resets this for each new video.
5. **Hotstar and other sites in a browser:** there is no such setting, so the lag remains.
   This is an open problem.

## Known limits

* **iPhone screen lock:** Safari may stop the audio. If so, set Auto-Lock to the longest option and use
  **Black screen**.
* **No sound after muting:** some sound drivers mute the captured audio too. Unmute, and instead choose an
  output with nothing audible connected (for example an empty headphone jack), then press **Restart audio**.
* **Changed output device** (plugged in a TV or headphones): press **Restart audio**.
* **Phone cannot open the page:** try another address in the list, check the firewall, or try another
  phone's hotspot. Some networks block devices from reaching each other.
* Hosting works on Windows and macOS. Linux, Android tablets and iPads cannot host yet.

## Privacy

The QR code holds a random key that changes on every start; without it nobody can join. The control panel
is reachable only from the laptop. Audio is encrypted by WebRTC, but the web page and key travel over
plain HTTP, so use a network you trust.

## How it works

* **Capture:** WASAPI loopback, resampled to 48 kHz stereo into a shared buffer.
* **Jitter:** 40 ms buffer on the laptop against uneven capture; the browser's own adaptive buffer
  handles Wi-Fi.
* **Per-phone delay:** each listener reads the shared buffer that far behind, 0 to 1000 ms.
* **Screen off:** the stream plays through a plain `<audio>` element with Media Session metadata.
  Wake Lock needs HTTPS, so it is not used.

## Test without Windows

    pip install -r requirements.txt pytest playwright && playwright install chromium
    python -m alltogether --tone
    python -m pytest tests/test_audio.py tests/test_capture.py
    python tests/e2e.py
    npm install peerjs@1.5.5 peer qrcode-generator@2.0.4 && python tests/web_e2e.py
