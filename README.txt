SHOTGRAB
Paste a video link, get every shot as a looping preview, keep what you want as a GIF, MP4 loop or still.

FIRST RUN
1. Move this folder somewhere permanent (Applications or Documents).
2. Right-click Shotgrab.command > Open > Open. (Only needed the first time, because the file did not come from the App Store.)
3. If Homebrew is missing it will send you to brew.sh. Otherwise it installs ffmpeg and yt-dlp by itself, then opens Shotgrab in your browser.
After that, a normal double-click works. Keep the Terminal window open while you use it; close it to quit.

USING IT
- Paste a YouTube / Instagram / TikTok / Vimeo link, or drop any video file on the page.
- Nothing is ever signed in. Instagram is fetched anonymously, the same way a logged-out visitor sees it, so your account is never touched. If Instagram blocks a request, wait a few minutes and try again, or save the reel another way and drop the file in.
- Shots slider: more = cuts on subtler changes. Min merges flash cuts. Split at breaks long takes into chunks.
- Click shots to select, then Export selected. Hover a shot for one-off GIF / MP4 / Still.
- Trim: I / O set in and out, Space loops it, arrows step one frame (Shift = one second).
- Everything saves to Downloads/Shotgrab/<video title>/. "Show in Finder" then drag into Milanote.

TIPS
- For Milanote, MP4 loops are usually sharper and much smaller than GIFs. GIF at 480 or 640 wide, 12 to 15 fps is the sweet spot for size.
- If a link suddenly stops working, quit and reopen Shotgrab; it updates the downloader weekly. Or run: brew upgrade yt-dlp
- Working files are cleared automatically after 3 days (~/Library/Caches/Shotgrab).
