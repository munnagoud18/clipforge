import json
import subprocess
from urllib.parse import urlparse

import yt_dlp

from app.core.config import get_settings
from app.core.security import ALLOWED_VIDEO_EXTENSIONS, UnsafeURLError, validate_external_media_url


class MediaInputError(Exception):
    """User-friendly media validation or extraction error."""


def _translate_ytdlp_error(msg: str) -> str:
    low = msg.lower()
    if "private video" in low or "this video is private" in low:
        return "This video is private and cannot be accessed."
    if "sign in to confirm your age" in low or "age-restricted" in low or "confirm your age" in low:
        return "This video is age-restricted and cannot be processed automatically."
    if "not available in your country" in low or "geo" in low or "blocked it in your country" in low:
        return "This video is geo-blocked or unavailable in the processing server's region."
    if "is live" in low or "live event will begin" in low:
        return "Live streams cannot be clipped until the broadcast has ended."
    if "video unavailable" in low or "removed" in low:
        return "This video is unavailable or has been removed."
    if "429" in low or "too many requests" in low:
        return "The source platform temporarily rate-limited downloads. Please try again shortly."
    if "getaddrinfo failed" in low or "failed to resolve" in low:
        return "Temporary DNS error reaching the video CDN. Please click Retry Pipeline."
    return f"Could not inspect video URL: {msg[:240]}"


def _probe_direct_url(url: str) -> dict:
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        raise MediaInputError("Could not read media metadata from direct URL.")
    data = json.loads(res.stdout or "{}")
    fmt = data.get("format", {})
    duration = float(fmt.get("duration") or 0.0)
    parsed = urlparse(url)
    title = parsed.path.rsplit("/", 1)[-1] or "Direct Video"
    return {
        "url": url,
        "title": title,
        "duration": duration,
        "thumbnail": None,
        "channel": parsed.hostname,
        "extractor": "direct",
        "is_direct_file": True,
    }


def fetch_video_metadata(raw_url: str) -> dict:
    settings = get_settings()
    try:
        clean_url = validate_external_media_url(raw_url)
    except UnsafeURLError as exc:
        raise MediaInputError(str(exc)) from exc

    parsed = urlparse(clean_url)
    lower_path = parsed.path.lower()
    looks_direct = any(lower_path.endswith(ext) for ext in ALLOWED_VIDEO_EXTENSIONS)

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "source_address": "0.0.0.0",
        "js_runtimes": {"node": {}},
        "remote_components": ["ejs:github"],
    }

    info = None
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=False)
    except Exception as exc:
        if looks_direct:
            info = _probe_direct_url(clean_url)
        else:
            raise MediaInputError(_translate_ytdlp_error(str(exc))) from exc

    if info is None:
        raise MediaInputError("No video metadata could be extracted from this URL.")

    if info.get("is_live"):
        raise MediaInputError("Live streams are not supported until the broadcast finishes.")

    duration = float(info.get("duration") or 0.0)
    if duration > settings.max_source_duration_seconds:
        max_hours = settings.max_source_duration_seconds / 3600
        raise MediaInputError(
            f"Video is too long ({int(duration // 60)} min). Maximum allowed length is {max_hours:.1f} hours."
        )

    if "is_direct_file" in info:
        return info

    return {
        "url": clean_url,
        "title": info.get("title") or "Untitled Video",
        "duration": duration,
        "thumbnail": info.get("thumbnail"),
        "channel": info.get("uploader") or info.get("channel") or parsed.hostname,
        "extractor": info.get("extractor_key") or info.get("extractor") or "yt-dlp",
        "is_direct_file": looks_direct,
    }
