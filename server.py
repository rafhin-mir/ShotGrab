#!/usr/bin/env python3
"""Shotgrab: paste a video link, get every shot as a looping preview, keep what you want as GIF / MP4 / still.

Runs locally. Needs ffmpeg and yt-dlp on PATH (brew install ffmpeg yt-dlp).
"""
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlparse

APP_DIR = Path(__file__).resolve().parent
WORK_DIR = Path(os.environ.get("SHOTGRAB_WORK", Path.home() / "Library" / "Caches" / "Shotgrab"))
OUT_DIR = Path(os.environ.get("SHOTGRAB_OUT", Path.home() / "Downloads" / "Shotgrab"))
PORT = int(os.environ.get("SHOTGRAB_PORT", "8765"))

WORK_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

JOBS = {}
JOBS_LOCK = threading.Lock()
POOL = ThreadPoolExecutor(max_workers=max(2, min(6, (os.cpu_count() or 4) // 2)))


def which(name):
    p = shutil.which(name)
    if p:
        return p
    for d in ("/opt/homebrew/bin", "/usr/local/bin"):
        c = Path(d) / name
        if c.exists():
            return str(c)
    return None


FFMPEG = which("ffmpeg")
FFPROBE = which("ffprobe")
YTDLP = which("yt-dlp")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def safe_name(s, fallback="video"):
    s = re.sub(r"[^\w\- ]+", "", s or "").strip()
    s = re.sub(r"\s+", " ", s)[:60].strip()
    return s or fallback


def fmt_t(t):
    m, s = divmod(t, 60)
    return f"{int(m):02d}m{s:05.2f}s".replace(".", "-")


def probe(path):
    r = run([FFPROBE, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height,r_frame_rate:format=duration",
             "-of", "json", str(path)])
    d = json.loads(r.stdout or "{}")
    st = (d.get("streams") or [{}])[0]
    num, _, den = (st.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {
        "duration": float(d.get("format", {}).get("duration") or 0),
        "width": st.get("width"), "height": st.get("height"), "fps": round(fps, 3),
    }


# ---------------------------------------------------------------- job pipeline

class Job:
    def __init__(self, source_label):
        self.id = uuid.uuid4().hex[:10]
        self.dir = WORK_DIR / self.id
        (self.dir / "prev").mkdir(parents=True, exist_ok=True)
        self.label = source_label
        self.title = ""
        self.status = "queued"
        self.message = ""
        self.progress = 0.0
        self.error = None
        self.src = None
        self.info = {}
        self.scores = []          # [(time, score)]
        self.segments = []
        self.threshold = 0.30
        self.min_len = 0.6
        self.max_len = 6.0
        self.previews = {}        # key -> "ready" | "pending"
        self.lock = threading.Lock()
        self.version = 0

    def public(self):
        with self.lock:
            segs = [dict(s, ready=self.previews.get(s["key"]) == "ready") for s in self.segments]
            return {
                "id": self.id, "title": self.title, "label": self.label,
                "status": self.status, "message": self.message, "progress": round(self.progress, 3),
                "error": self.error, "info": self.info, "threshold": self.threshold,
                "min_len": self.min_len, "max_len": self.max_len,
                "segments": segs, "version": self.version,
                "source_url": f"/work/{self.id}/{self.src.name}" if self.src else None,
            }

    def set(self, **kw):
        with self.lock:
            for k, v in kw.items():
                setattr(self, k, v)


UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
_IMPERSONATE = None


def can_impersonate():
    """yt-dlp can mimic a real Chrome's network fingerprint if curl_cffi is installed.
    Instagram and others block anonymous requests far less when it does."""
    global _IMPERSONATE
    if _IMPERSONATE is None:
        r = run([YTDLP, "--list-impersonate-targets"])
        _IMPERSONATE = any(l.strip().lower().startswith("chrome") and "unavailable" not in l.lower()
                           for l in (r.stdout + r.stderr).splitlines())
    return _IMPERSONATE


def ytdlp_try(job, url, extra):
    for f in job.dir.glob("source.*"):
        f.unlink()
    # carousel posts hold several videos that would all overwrite source.mp4: take only the one linked (img_index) or the first
    m = re.search(r"[?&]img_index=(\d+)", url)
    # never pass cookies or account credentials: every request is anonymous
    cmd = [YTDLP, "--no-playlist", "--playlist-items", m.group(1) if m else "1", "--force-overwrites",
           "--newline", "--no-part", "--no-cookies-from-browser", "--no-cookies",
           "--retries", "3", "--extractor-retries", "2",
           "-f", "bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
           "--merge-output-format", "mp4",
           "--print-to-file", "title", str(job.dir / "title.txt"),
           "-o", str(job.dir / "source.%(ext)s"), *extra, url]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = []
    for line in p.stdout:
        tail = (tail + [line.rstrip()])[-15:]
        m = re.search(r"\[download\]\s+([\d.]+)%", line)
        if m:
            job.set(progress=float(m.group(1)) / 100)
    p.wait()
    files = [f for f in job.dir.glob("source.*") if f.suffix in (".mp4", ".mkv", ".webm", ".mov")]
    if p.returncode == 0 and files:
        return files[0], None
    return None, ("\n".join(l for l in tail if "ERROR" in l) or "\n".join(tail[-4:])).strip()


def ig_shortcode(url):
    m = re.search(r"instagram\.com/(?:[\w.]+/)?(?:p|reel|reels|tv)/([\w-]+)", url)
    return m.group(1) if m else None


def http_get(url, headers=None, timeout=20):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                                               **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def instagram_embed(job, code):
    """Last anonymous fallback: the public embed page that websites use to show a post.
    Same page any logged-out visitor gets; no account involved."""
    for page in (f"https://www.instagram.com/p/{code}/embed/captioned/", f"https://www.instagram.com/reel/{code}/embed/"):
        try:
            html = http_get(page).decode("utf-8", "replace")
        except Exception:
            continue
        m = re.search(r'\\?"video_url\\?"\s*:\s*\\?"(https?:[^"]+?)\\?"', html)
        if not m:
            continue
        vurl = re.sub(r"\\+u0026", "&", re.sub(r"\\+/", "/", m.group(1))).replace("&amp;", "&")
        try:
            data = http_get(vurl, {"Referer": "https://www.instagram.com/"}, timeout=60)
        except Exception:
            continue
        if len(data) < 10000:
            continue
        out = job.dir / "source.mp4"
        out.write_bytes(data)
        (job.dir / "title.txt").write_text(f"instagram {code}")
        return out
    return None


TRACKING = {"igsh", "igshid", "si", "feature", "fbclid", "ref"}


def url_key(url):
    """Same video shared with different tracking bits (?igsh=, ?si=, utm_...) should hit the cache."""
    u = urlparse(url.strip())
    q = urlencode([(k, v) for k, v in parse_qsl(u.query) if k not in TRACKING and not k.startswith("utm_")])
    return u._replace(netloc=u.netloc.lower(), path=u.path.rstrip("/"), query=q, fragment="").geturl()


def cached_download(job, key):
    """Reuse a video already downloaded from this link (working files are kept 3 days)."""
    for f in WORK_DIR.glob("*/url.txt"):
        src = f.parent / "source.mp4"
        if f.parent != job.dir and src.exists() and f.read_text() == key:
            out = job.dir / "source.mp4"
            try:
                os.link(src, out)
            except OSError:
                shutil.copy2(src, out)
            t = f.parent / "title.txt"
            if t.exists():
                shutil.copy2(t, job.dir / "title.txt")
            return out
    return None


def download(job, url):
    key = url_key(url)
    src = cached_download(job, key)
    if src:
        job.set(message="Using the copy downloaded earlier")
    else:
        src = fetch(job, url)
    (job.dir / "url.txt").write_text(key)  # written only once a complete source.mp4 exists
    t = job.dir / "title.txt"
    title = t.read_text().strip().splitlines()[0] if t.exists() and t.read_text().strip() else ""
    return src, title


def fetch(job, url):
    if not YTDLP:
        raise RuntimeError("yt-dlp not found. Run: brew install yt-dlp")
    job.set(status="downloading", message="Downloading video", progress=0)
    attempts = []
    if can_impersonate():
        attempts.append(["--impersonate", "chrome"])
    attempts.append([])
    err = None
    src = None
    for extra in attempts:
        src, err = ytdlp_try(job, url, extra)
        if src:
            break
    code = ig_shortcode(url)
    if not src and code:
        job.set(message="Trying Instagram's public embed")
        src = instagram_embed(job, code)
    if not src:
        if code:
            raise RuntimeError(
                "Instagram blocked the anonymous download this time. Nothing was signed in; it limits by "
                "internet connection, not account.\n\nTry again in a few minutes, or save the reel another way "
                "and drop the file here.\n\nDetails: " + (err or "")[:300])
        raise RuntimeError(err or "Download failed")
    if src.suffix != ".mp4":
        out = job.dir / "source.mp4"
        run([FFMPEG, "-y", "-v", "error", "-i", str(src), "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "18", "-c:a", "aac", "-movflags", "+faststart", str(out)])
        src = out
    return src


def analyse(job):
    """One pass over the video storing every frame's scene-change score, so the
    sensitivity slider can re-cut instantly without re-reading the video."""
    job.set(status="analysing", message="Finding shots", progress=0)
    dur = job.info.get("duration") or 1
    scores_file = job.dir / "scores.txt"
    cmd = [FFMPEG, "-v", "error", "-nostats", "-progress", "pipe:1", "-i", str(job.src), "-an", "-sn",
           "-vf", f"scale=256:-2,select='gte(scene\\,0)',metadata=print:file={scores_file.name}",
           "-f", "null", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=job.dir)
    for line in p.stdout:
        if line.startswith("out_time_us="):
            try:
                job.set(progress=min(0.99, int(line.split("=")[1]) / 1e6 / dur))
            except ValueError:
                pass
    err = p.stderr.read()
    p.wait()
    if p.returncode != 0:
        raise RuntimeError("Shot detection failed: " + err[-400:])
    scores, t = [], None
    for line in scores_file.read_text().splitlines():
        m = re.search(r"pts_time:([\d.]+)", line)
        if m:
            t = float(m.group(1))
            continue
        m = re.search(r"scene_score=([\d.]+)", line)
        if m and t is not None:
            scores.append((t, float(m.group(1))))
    job.scores = scores


def build_segments(job):
    dur = job.info["duration"]
    th, min_len, max_len = job.threshold, job.min_len, job.max_len
    cuts = [t for t, s in job.scores if s >= th and 0.05 < t < dur - 0.05]
    # collapse flash frames / double triggers
    clean = []
    for c in cuts:
        if not clean or c - clean[-1] >= 0.2:
            clean.append(c)
    bounds = [0.0] + clean + [dur]
    shots = [[bounds[i], bounds[i + 1]] for i in range(len(bounds) - 1)]
    # merge shots shorter than min_len into the following shot
    merged = []
    for s in shots:
        if merged and merged[-1][1] - merged[-1][0] < min_len:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    if len(merged) > 1 and merged[-1][1] - merged[-1][0] < min_len:
        merged[-2][1] = merged.pop()[1]
    # split long takes into max_len chunks so nothing gets buried
    segs = []
    for a, b in merged:
        n = max(1, int(round((b - a) / max_len + 0.49))) if b - a > max_len * 1.25 else 1
        step = (b - a) / n
        for i in range(n):
            segs.append((a + i * step, a + (i + 1) * step, i > 0 or n > 1))
    out = []
    for i, (a, b, split) in enumerate(segs):
        a, b = round(a, 3), round(b, 3)
        out.append({"i": i, "start": a, "end": b, "dur": round(b - a, 2), "split": split,
                    "key": f"{int(a * 1000)}_{int(b * 1000)}"})
    with job.lock:
        job.segments = out
        job.version += 1


def make_preview(job, seg):
    key = seg["key"]
    vid = job.dir / "prev" / f"{key}.mp4"
    jpg = job.dir / "prev" / f"{key}.jpg"
    if not vid.exists():
        tmp = vid.with_suffix(".tmp.mp4")
        run([FFMPEG, "-y", "-v", "error", "-ss", f"{seg['start']:.3f}", "-t", f"{seg['end'] - seg['start']:.3f}",
             "-i", str(job.src), "-an", "-vf", "scale='min(480,iw)':-2,fps=24",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p",
             "-movflags", "+faststart", str(tmp)])
        if tmp.exists():
            tmp.rename(vid)
    if not jpg.exists():
        mid = seg["start"] + (seg["end"] - seg["start"]) * 0.4
        run([FFMPEG, "-y", "-v", "error", "-ss", f"{mid:.3f}", "-i", str(job.src), "-frames:v", "1",
             "-vf", "scale='min(480,iw)':-2", "-q:v", "4", str(jpg)])
    with job.lock:
        job.previews[key] = "ready"


def render_previews(job):
    with job.lock:
        todo = [s for s in job.segments if job.previews.get(s["key"]) != "ready"]
        for s in todo:
            job.previews[s["key"]] = "pending"
    if not todo:
        job.set(status="ready", message="", progress=1)
        return
    job.set(status="rendering", message="Building previews", progress=0)
    done = [0]
    lk = threading.Lock()

    def one(s):
        try:
            make_preview(job, s)
        finally:
            with lk:
                done[0] += 1
                job.set(progress=done[0] / len(todo))

    list(POOL.map(one, todo))
    job.set(status="ready", message="", progress=1)


def pipeline(job, url=None, upload=None):
    try:
        if upload:
            job.src = upload
            job.title = safe_name(Path(job.label).stem)
        else:
            job.src, title = download(job, url)
            job.title = safe_name(title, "video")
        job.info = probe(job.src)
        if job.info["duration"] > 1800:
            job.threshold = 0.4
        analyse(job)
        build_segments(job)
        render_previews(job)
    except Exception as e:  # noqa
        job.set(status="error", error=str(e), message="")


# ---------------------------------------------------------------- exports

def export(job, start, end, kind, width=640, fps=15, quality="high"):
    start, end = float(start), float(end)
    dur = max(0.1, end - start)
    folder = OUT_DIR / safe_name(job.title or job.id)
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{safe_name(job.title, 'clip')[:40]} {fmt_t(start)}"
    if kind == "gif":
        out = folder / f"{base} {int(width)}w.gif"
        dither = "sierra2_4a" if quality == "high" else "bayer:bayer_scale=4"
        vf = (f"fps={int(fps)},scale={int(width)}:-1:flags=lanczos,split[a][b];"
              f"[a]palettegen=max_colors=256:stats_mode=diff[p];[b][p]paletteuse=dither={dither}:diff_mode=rectangle")
        r = run([FFMPEG, "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(job.src),
                 "-vf", vf, "-loop", "0", str(out)])
    elif kind == "mp4":
        out = folder / f"{base}.mp4"
        r = run([FFMPEG, "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(job.src),
                 "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", str(out)])
    elif kind == "still":
        out = folder / f"{base}.png"
        r = run([FFMPEG, "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", str(job.src),
                 "-frames:v", "1", str(out)])
    else:
        raise ValueError("unknown kind")
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(r.stderr[-400:] or "export failed")
    return {"path": str(out), "name": out.name, "size": out.stat().st_size,
            "url": "/out/" + "/".join(out.relative_to(OUT_DIR).parts)}


# ---------------------------------------------------------------- http

class H(BaseHTTPRequestHandler):
    server_version = "Shotgrab/1.0"

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _file(self, path):
        path = Path(path)
        if not path.is_file():
            return self._json({"error": "not found"}, 404)
        size = path.stat().st_size
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        p = unquote(u.path)
        if p in ("/", "/index.html"):
            return self._file(APP_DIR / "index.html")
        if p == "/api/health":
            return self._json({"ffmpeg": bool(FFMPEG), "ytdlp": bool(YTDLP), "out": str(OUT_DIR)})
        m = re.match(r"^/api/job/(\w+)$", p)
        if m:
            job = JOBS.get(m.group(1))
            return self._json(job.public()) if job else self._json({"error": "no job"}, 404)
        m = re.match(r"^/work/(\w+)/(.+)$", p)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._json({"error": "no job"}, 404)
            target = (job.dir / m.group(2)).resolve()
            if job.dir.resolve() not in target.parents:
                return self._json({"error": "bad path"}, 403)
            return self._file(target)
        m = re.match(r"^/out/(.+)$", p)
        if m:
            target = (OUT_DIR / m.group(1)).resolve()
            if OUT_DIR.resolve() not in target.parents:
                return self._json({"error": "bad path"}, 403)
            return self._file(target)
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        p = urlparse(self.path).path
        try:
            if p == "/api/link":
                b = self._body()
                url = (b.get("url") or "").strip()
                if not re.match(r"^https?://", url):
                    return self._json({"error": "Paste a full link starting with http"}, 400)
                # same link again while Shotgrab is open: show the finished result straight away
                for j in list(JOBS.values()):
                    if j.status == "ready" and j.label.startswith("http") and url_key(j.label) == url_key(url):
                        return self._json({"id": j.id})
                job = Job(url)
                JOBS[job.id] = job
                threading.Thread(target=pipeline, args=(job,),
                                 kwargs={"url": url}, daemon=True).start()
                return self._json({"id": job.id})
            if p == "/api/upload":
                name = unquote(self.headers.get("X-Filename") or "upload.mp4")
                n = int(self.headers.get("Content-Length") or 0)
                job = Job(name)
                ext = Path(name).suffix.lower() or ".mp4"
                dest = job.dir / f"source{ext}"
                with open(dest, "wb") as f:
                    left = n
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 20, left))
                        if not chunk:
                            break
                        f.write(chunk)
                        left -= len(chunk)
                if ext != ".mp4":
                    mp4 = job.dir / "source.mp4"
                    run([FFMPEG, "-y", "-v", "error", "-i", str(dest), "-c:v", "libx264", "-preset", "veryfast",
                         "-crf", "18", "-an", "-movflags", "+faststart", str(mp4)])
                    dest = mp4
                JOBS[job.id] = job
                threading.Thread(target=pipeline, args=(job,), kwargs={"upload": dest}, daemon=True).start()
                return self._json({"id": job.id})
            if p == "/api/recut":
                b = self._body()
                job = JOBS[b["id"]]
                if job.status not in ("ready", "rendering"):
                    return self._json({"error": "busy"}, 409)
                job.set(threshold=float(b.get("threshold", job.threshold)),
                        min_len=float(b.get("min_len", job.min_len)),
                        max_len=float(b.get("max_len", job.max_len)))
                build_segments(job)
                threading.Thread(target=render_previews, args=(job,), daemon=True).start()
                return self._json(job.public())
            if p == "/api/export":
                b = self._body()
                job = JOBS[b["id"]]
                res = export(job, b["start"], b["end"], b["kind"], b.get("width", 640), b.get("fps", 15),
                             b.get("quality", "high"))
                return self._json(res)
            if p == "/api/reveal":
                b = self._body()
                target = Path(b.get("path") or OUT_DIR).resolve()
                if target != OUT_DIR.resolve() and OUT_DIR.resolve() not in target.parents:
                    return self._json({"error": "bad path"}, 403)
                if sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", str(target)] if target.is_file() else ["open", str(target)])
                return self._json({"ok": True})
        except KeyError:
            return self._json({"error": "unknown job"}, 404)
        except Exception as e:  # noqa
            return self._json({"error": str(e)}, 500)
        self._json({"error": "not found"}, 404)


def cleanup_old(days=3):
    cutoff = time.time() - days * 86400
    for d in WORK_DIR.iterdir():
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def main():
    if not FFMPEG or not FFPROBE:
        print("ffmpeg is missing. Install it with: brew install ffmpeg")
        sys.exit(1)
    cleanup_old()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Shotgrab running at {url}  (exports go to {OUT_DIR})")
    print("Leave this window open while you use it. Close it to quit.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
