# Shotgrab

Paste a video link. Shotgrab cuts it into every shot, plays them all as little loops, and lets you save the ones you like as a **GIF**, an **MP4 loop** or a **still image**.

Works with YouTube, Instagram, TikTok and Vimeo links, or any video file on your Mac.

**Mac only.**

---

## Install (5 minutes, one time)

### 1. Download

**[⬇ Download Shotgrab.zip](https://github.com/rafhin-mir/ShotGrab/releases/latest/download/Shotgrab.zip)**

### 2. Put it in Applications

1. Double-click **Shotgrab.zip** in your Downloads. You now have **Shotgrab.app**.
2. Drag **Shotgrab.app** into your **Applications** folder.

### 3. Open it the first time

Your Mac blocks apps that don't come from the App Store the first time you open them. This is normal. You only do this once.

1. Double-click **Shotgrab** in Applications.
2. A box says Apple could not verify it. Click **Done**.
3. Open **System Settings** → **Privacy & Security**.
4. Scroll down. Next to "Shotgrab was blocked", click **Open Anyway**.
5. Enter your Mac password, then click **Open Anyway** again.

### 4. Let it install its helpers

The first time it opens, Shotgrab checks for two free video tools it needs.

- **If it says "Shotgrab needs Homebrew"**: it opens the website **brew.sh**.
  1. On that page, click the copy button next to the long command under "Install Homebrew".
  2. Open the **Terminal** app (press ⌘ Space, type `Terminal`, press Enter).
  3. Paste (⌘ V) and press Enter. Type your Mac password when asked (you won't see it as you type, that's normal) and press Enter.
  4. Wait until it finishes (a few minutes), then close Terminal and open Shotgrab again.
- **If it says "Shotgrab needs to install ffmpeg yt-dlp"**: click **Install** and wait a few minutes.

After that, Shotgrab opens in your web browser. From now on, just open it like any other app.

> Tip: to keep it handy, right-click its icon in the Dock → **Options** → **Keep in Dock**.

---

## Using it

1. **Paste a link** at the top and click **Grab shots**. Or drag a video file onto the page.
2. Wait a moment. Every shot appears as a looping preview.
3. **Save a shot:** hover over it and click **GIF**, **MP4** or **Still**.
4. **Save many at once:** click shots to select them, choose "as GIFs", "as MP4 loops" or "as stills", then click **Export**.
5. **Fine-tune a shot:** hover and click **Trim**.
   - `I` sets the start, `O` sets the end
   - `Space` plays and pauses
   - `←` `→` move one frame (hold `Shift` to move one second)
   - `Esc` closes

Everything you save goes to **Downloads → Shotgrab**, in a folder named after the video. Click **Open folder** at the bottom of the page to jump there.

**Too many or too few shots?** Move the **Shots** slider at the top: towards *more* finds smaller changes, towards *fewer* only finds big cuts.

**Done?** Right-click Shotgrab in the Dock → **Quit**.

---

## If something goes wrong

| Problem | Fix |
|---|---|
| The page didn't open | Click the Shotgrab icon in the Dock. Or open your browser and go to `http://127.0.0.1:8765` |
| An Instagram link fails | Instagram sometimes blocks downloads for a few minutes. Wait and try again. Private posts won't work. You can also save the video another way and drag the file in. |
| Links that used to work stop working | Quit Shotgrab and open it again. It updates its downloader once a week. |
| "Shotgrab could not start" | Quit it and open it again. If it keeps happening, send the file `Library/Logs/Shotgrab.log` from your home folder to whoever gave you Shotgrab. |

Shotgrab never signs in to any account. Everything happens on your own Mac, and nothing is uploaded anywhere.

---

<details>
<summary>For developers</summary>

- `server.py`: local Python server (ffmpeg shot detection, yt-dlp downloads, exports).
- `index.html`: the whole interface.
- `app/build.sh`: builds `Shotgrab.app`, installs it to `/Applications` and makes `app/Shotgrab.zip` for a GitHub release.
- `Shotgrab.command`: runs it from Terminal instead of the app.

Needs `ffmpeg` and `yt-dlp` (`brew install ffmpeg yt-dlp`). Working files live in `~/Library/Caches/Shotgrab` and are cleared after 3 days.

</details>
