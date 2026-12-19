import os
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
    if os.path.exists(WRITABLE_COOKIE_PATH):
        return WRITABLE_COOKIE_PATH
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

@app.route("/")
def home():
    has_cookies = os.path.exists(SECRET_COOKIE_PATH) or os.path.exists(WRITABLE_COOKIE_PATH)
    return jsonify({
        "status": "running",
        "message": "YT Downloader API is live",
        "cookies_loaded": has_cookies,
    })

@app.route("/info", methods=["POST"])
def get_info():
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()

    if not is_valid_youtube_url(url):
        return jsonify({"error": "Sahi YouTube video ya Shorts link dalein."}), 400

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }
    cookie_file = get_cookie_file()
    if cookie_file:
        ydl_opts["cookiefile"] = cookie_file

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
    url = request.form.get("url", "").strip()
    quality = request.form.get("quality", "720p")

    if not is_valid_youtube_url(url):
        return "Invalid YouTube URL", 400

    format_map = {
        "best": "best[ext=mp4]/best",
        "720p": "best[height<=720][ext=mp4]/best[ext=mp4]/best",
        "360p": "best[height<=360][ext=mp4]/best[ext=mp4]/best",
        "audio": "bestaudio[ext=m4a]/bestaudio",
    }

    tmpdir = tempfile.mkdtemp(prefix="ytdl_")
    ydl_opts = {
        "format": format_map.get(quality, format_map["720p"]),
        "outtmpl": os.path.join(tmpdir, "%(title).80s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
    }
    cookie_file = get_cookie_file()
    if cookie_file:
        ydl_opts["cookiefile"] = cookie_file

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
