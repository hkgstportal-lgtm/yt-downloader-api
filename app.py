import os
import re
import shutil
import tempfile
from urllib.parse import urlparse
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp

app = Flask(__name__)
CORS(app)

ALLOWED_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "music.youtube.com",
}

SECRET_COOKIE_PATH = "/etc/secrets/cookies.txt"
WRITABLE_COOKIE_PATH = "/tmp/cookies.txt"

def get_cookie_file():
    if os.path.exists(SECRET_COOKIE_PATH):
        shutil.copyfile(SECRET_COOKIE_PATH, WRITABLE_COOKIE_PATH)
        return WRITABLE_COOKIE_PATH
    return None

def is_valid_youtube_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in ("http", "https") and parsed.netloc.lower() in ALLOWED_HOSTS
    except Exception:
        return False

def normalize_youtube_url(url: str) -> str:
    url = url.strip()
    shorts_match = re.search(r"youtube\.com/shorts/([A-Za-z0-9_-]{11})", url)
    if shorts_match:
        return f"https://www.youtube.com/watch?v={shorts_match.group(1)}"
    short_link = re.search(r"youtu\.be/([A-Za-z0-9_-]{11})", url)
    if short_link:
        return f"https://www.youtube.com/watch?v={short_link.group(1)}"
    return url

def build_ydl_opts(extra_opts=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "force_ipv4": True,
    }
    cookie_file = get_cookie_file()
    if cookie_file:
        opts["cookiefile"] = cookie_file
    if extra_opts:
        opts.update(extra_opts)
    return opts

@app.route("/")
def home():
    return jsonify({
        "status": "running",
        "message": "YT Downloader API is live",
        "cookies_loaded": os.path.exists(SECRET_COOKIE_PATH),
        "deno_installed": bool(shutil.which("deno")),
        "ffmpeg_installed": bool(shutil.which("ffmpeg")),
        "yt_dlp_version": yt_dlp.version.__version__,
    })

@app.route("/info", methods=["POST"])
def get_info():
    data = request.get_json(silent=True) or {}
    raw_url = data.get("url", "").strip()

    if not is_valid_youtube_url(raw_url):
        return jsonify({"error": "Sahi YouTube video ya Shorts link dalein."}), 400

    url = normalize_youtube_url(raw_url)
    ydl_opts = build_ydl_opts({"skip_download": True})

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return jsonify({
                "title": info.get("title", "YouTube Video"),
                "thumbnail": info.get("thumbnail", ""),
                "uploader": info.get("uploader", "YouTube"),
                "duration": info.get("duration_string", ""),
            })
    except Exception as e:
        return jsonify({"error": f"Video load nahi hua: {str(e)}"}), 500

@app.route("/download", methods=["POST"])
def download_video():
    raw_url = request.form.get("url", "").strip()
    quality = request.form.get("quality", "720p")

    if not is_valid_youtube_url(raw_url):
        return "Invalid YouTube URL", 400

    url = normalize_youtube_url(raw_url)

    format_map = {
        "best": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "720p": "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best",
        "360p": "best[height<=360][ext=mp4]/best[ext=mp4]/best",
        "audio": "bestaudio[ext=m4a]/bestaudio",
    }

    tmpdir = tempfile.mkdtemp(prefix="ytdl_")
    ydl_opts = build_ydl_opts({
        "format": format_map.get(quality, format_map["720p"]),
        "outtmpl": os.path.join(tmpdir, "%(title).80s.%(ext)s"),
        "restrictfilenames": True,
    })

    if quality in ("best", "720p"):
        ydl_opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        files = [os.path.join(tmpdir, f) for f in os.listdir(tmpdir)]
        if not files:
            shutil.rmtree(tmpdir, ignore_errors=True)
            return "Download failed.", 500

        filepath = files[0]
        response = send_file(
            filepath,
            as_attachment=True,
            download_name=os.path.basename(filepath),
        )
        response.call_on_close(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        return response
    except Exception as e:
        shutil.rmtree(tmpdir, ignore_errors=True)
        return f"Download error: {str(e)}", 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
