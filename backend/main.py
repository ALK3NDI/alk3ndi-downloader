
import ipaddress
import logging
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading

from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
import yt_dlp.version

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask


# Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

logger = logging.getLogger("alk3ndi")

logger.info("ALK3NDI Downloader starting")
logger.info("YT-DLP VERSION: %s", yt_dlp.version.__version__)


# FastAPI
app = FastAPI(
    title="ALK3NDI Downloader API",
    version="1.2.0"
)

origins = [
    x.strip()
    for x in os.getenv("CORS_ORIGINS", "*").split(",")
    if x.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"]
)


# Limits
MAX_DURATION = int(os.getenv("MAX_DURATION_SECONDS", "3600"))
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "500"))
MAX_GIF_DURATION = int(os.getenv("MAX_GIF_DURATION_SECONDS", "20"))

GIF_LOCK = threading.Lock()


# Request models
class VideoRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class DownloadRequest(VideoRequest):
    quality: str = Field(default="best", max_length=40)
    format: str = Field(
        default="mp4",
        pattern="^(mp4|original)$"
    )


class GifDownloadRequest(VideoRequest):
    format: str = Field(
        default="gif",
        pattern="^(gif|mp4)$"
    )


# URL validation
def validate_public_url(raw: str) -> str:
    try:
        parsed = urlparse(raw)

        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Invalid URL scheme or hostname")

        if parsed.username or parsed.password:
            raise ValueError("Credentials in URL are not allowed")

        host = parsed.hostname.rstrip(".").lower()

        if (
            host in {"localhost", "localhost.localdomain"}
            or host.endswith((".localhost", ".local", ".internal"))
        ):
            raise ValueError("Local addresses are not allowed")

        addresses = socket.getaddrinfo(
            host,
            None,
            type=socket.SOCK_STREAM
        )

        if not addresses:
            raise ValueError("No DNS addresses found")

        for item in addresses:
            ip = ipaddress.ip_address(item[4][0])

            if not ip.is_global:
                raise ValueError("Non-public IP address")

        return raw

    except Exception as e:
        logger.warning("URL validation failed: %s", e)

        raise HTTPException(
            status_code=400,
            detail="Please provide a valid public http/https URL."
        )


# yt-dlp options
def ydl_options():
    return {
        "quiet": False,
        "verbose": True,
        "no_warnings": False,

        "noplaylist": True,
        "skip_download": True,

        "socket_timeout": 20,
        "retries": 2,
        "extractor_retries": 2,

        "ignoreerrors": False,
        "cachedir": False,
        "restrictfilenames": True,

        "nocheckcertificate": False,
        "geo_bypass": False,

        # Let the installed yt-dlp release choose its maintained YouTube
        # player clients. Hard-coding older clients (mweb/tv/web_safari)
        # can trigger current YouTube 403/429 failures.
        "extractor_args": {
            "youtube": {
                "pot_trace": ["true"]
            }
        },
    }


# Safe filename
def safe_filename(title: str) -> str:
    title = re.sub(
        r"[^\w .-]",
        "",
        title,
        flags=re.UNICODE
    ).strip(" .")

    return title[:100] or "alk3ndi-media"


# Duration validation
def check_duration(data):
    duration = data.get("duration")

    if duration and duration > MAX_DURATION:
        raise HTTPException(
            status_code=413,
            detail=f"Video exceeds the {MAX_DURATION // 60}-minute limit."
        )

    if data.get("is_live") or data.get("live_status") in (
        "is_live",
        "is_upcoming"
    ):
        raise HTTPException(
            status_code=400,
            detail="Live streams are not supported."
        )


def check_gif_duration(data):
    check_duration(data)

    duration = data.get("duration")

    if duration and duration > MAX_GIF_DURATION:
        raise HTTPException(
            status_code=413,
            detail=f"GIF conversion is limited to {MAX_GIF_DURATION} seconds."
        )


# Find downloaded file
def find_downloaded_file(temp_dir):
    files = [
        p for p in Path(temp_dir).iterdir()
        if p.is_file()
        and not p.name.endswith((".part", ".ytdl"))
    ]

    if not files:
        raise RuntimeError("Download produced no file")

    file_path = max(
        files,
        key=lambda p: p.stat().st_size
    )

    if file_path.stat().st_size > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {MAX_FILE_MB} MB limit."
        )

    return file_path


# FFmpeg helper
def run_ffmpeg(command):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg is not installed on the server.")

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=180
    )

    if result.returncode != 0:
        logger.error("FFmpeg error: %s", result.stderr[-3000:])
        raise RuntimeError("Media conversion failed.")

    return result


# Health endpoint
@app.get("/api/health")
def health():
    return {
        "ok": True,
        "service": "ALK3NDI Downloader API",
        "yt_dlp_version": yt_dlp.version.__version__
    }


# Video information endpoint
@app.post("/api/info")
def info(req: VideoRequest):
    url = validate_public_url(req.url)

    try:
        logger.info("Starting video information extraction")

        with yt_dlp.YoutubeDL(ydl_options()) as ydl:
            data = ydl.extract_info(
                url,
                download=False
            )

        if not data:
            raise ValueError("No video information returned")

        check_duration(data)

        formats = data.get("formats") or []

        heights = sorted(
            {
                f.get("height")
                for f in formats
                if f.get("height")
            },
            reverse=True
        )

        qualities = [
            {
                "label": f"{h}p",
                "value": str(h)
            }
            for h in heights[:8]
        ]

        qualities.insert(
            0,
            {
                "label": "Best available",
                "value": "best"
            }
        )

        logger.info(
            "Video information extracted successfully: %s",
            data.get("extractor_key") or data.get("extractor")
        )

        return {
            "title": data.get("title"),
            "thumbnail": data.get("thumbnail"),
            "duration": data.get("duration"),
            "extractor": (
                data.get("extractor_key")
                or data.get("extractor")
            ),
            "qualities": qualities
        }

    except HTTPException:
        raise

    except Exception as e:
        logger.exception(
            "YT-DLP INFO ERROR: %s: %s",
            type(e).__name__,
            e
        )

        raise HTTPException(
            status_code=422,
            detail="Could not extract this video. Check server logs."
        )


# Video download endpoint
@app.post("/api/download")
def download(req: DownloadRequest):
    url = validate_public_url(req.url)

    temp_dir = tempfile.mkdtemp(prefix="alk3ndi_")

    quality = (
        req.quality
        if req.quality == "best" or req.quality.isdigit()
        else "best"
    )

    try:
        logger.info("Starting video download request")

        with yt_dlp.YoutubeDL(ydl_options()) as ydl:
            preview = ydl.extract_info(
                url,
                download=False
            )

        if not preview:
            raise ValueError("No video information returned")

        check_duration(preview)

        if req.format == "mp4":
            if quality.isdigit():
                fmt = (
                    f"bestvideo[height<={quality}]"
                    f"+bestaudio/"
                    f"best[height<={quality}]/best"
                )
            else:
                fmt = "bestvideo+bestaudio/best"

            merge = "mp4"

        else:
            if quality.isdigit():
                fmt = f"best[height<={quality}]/best"
            else:
                fmt = "best"

            merge = None

        opts = ydl_options() | {
            "skip_download": False,
            "format": fmt,
            "outtmpl": str(
                Path(temp_dir) / "%(title).100B.%(ext)s"
            ),
            "max_filesize": MAX_FILE_MB * 1024 * 1024,
        }

        if merge:
            opts["merge_output_format"] = merge

        with yt_dlp.YoutubeDL(opts) as ydl:
            info_data = ydl.extract_info(
                url,
                download=True
            )

        file_path = find_downloaded_file(temp_dir)

        title = safe_filename(
            (info_data or {}).get("title", "alk3ndi-video")
        )

        suffix = file_path.suffix or (
            ".mp4" if req.format == "mp4" else ".bin"
        )

        logger.info("Video download completed: %s", title)

        return FileResponse(
            path=file_path,
            filename=title + suffix,
            media_type="application/octet-stream",
            background=BackgroundTask(
                lambda: shutil.rmtree(temp_dir, ignore_errors=True)
            )
        )

    except HTTPException:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    except Exception as e:
        logger.exception(
            "YT-DLP DOWNLOAD ERROR: %s: %s",
            type(e).__name__,
            e
        )

        shutil.rmtree(temp_dir, ignore_errors=True)

        raise HTTPException(
            status_code=422,
            detail="Download failed. Check server logs."
        )


# GIF information endpoint
@app.post("/api/gif/info")
def gif_info(req: VideoRequest):
    url = validate_public_url(req.url)

    try:
        logger.info("Starting GIF/media information extraction")

        with yt_dlp.YoutubeDL(ydl_options()) as ydl:
            data = ydl.extract_info(
                url,
                download=False
            )

        if not data:
            raise ValueError("No media information returned")

        check_gif_duration(data)

        return {
            "title": data.get("title") or "ALK3NDI media",
            "thumbnail": data.get("thumbnail"),
            "duration": data.get("duration"),
            "extractor": (
                data.get("extractor_key")
                or data.get("extractor")
                or "Direct media"
            )
        }

    except HTTPException:
        raise

    except Exception as e:
        logger.exception(
            "GIF INFO ERROR: %s: %s",
            type(e).__name__,
            e
        )

        raise HTTPException(
            status_code=422,
            detail="Could not extract this media. The link may be unsupported or private."
        )


# GIF / MP4 download endpoint
@app.post("/api/gif/download")
def gif_download(req: GifDownloadRequest):
    url = validate_public_url(req.url)

    # Only one GIF conversion at a time on the small Render instance.
    if not GIF_LOCK.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail="Another GIF conversion is running. Please try again shortly."
        )

    temp_dir = tempfile.mkdtemp(prefix="alk3ndi_gif_")

    try:
        logger.info(
            "Starting low-memory GIF/media download. Output format: %s",
            req.format
        )

        with yt_dlp.YoutubeDL(ydl_options()) as ydl:
            preview = ydl.extract_info(url, download=False)

        if not preview:
            raise ValueError("No media information returned")

        check_gif_duration(preview)
        title = safe_filename(preview.get("title", "alk3ndi-media"))

        # Prefer a modest video resolution; audio is unnecessary for GIF.
        opts = ydl_options() | {
            "skip_download": False,
            "format": (
                "bestvideo[height<=480]/"
                "best[height<=480]/"
                "bestvideo/best"
            ),
            "outtmpl": str(Path(temp_dir) / "source.%(ext)s"),
            "max_filesize": MAX_FILE_MB * 1024 * 1024,
            "concurrent_fragment_downloads": 1,
        }

        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)

        source = find_downloaded_file(temp_dir)
        output_path = Path(temp_dir) / f"output.{req.format}"

        common = [
            "ffmpeg", "-y",
            "-threads", "1",
            "-filter_threads", "1",
            "-i", str(source),
            "-t", str(MAX_GIF_DURATION),
            "-an",
        ]

        if req.format == "gif":
            # Two-pass palette generation avoids holding two video
            # filter branches in memory simultaneously.
            palette_path = Path(temp_dir) / "palette.png"

            palette_command = common + [
                "-vf",
                "fps=8,scale=320:-1:flags=fast_bilinear,palettegen=stats_mode=diff",
                "-frames:v", "1",
                "-threads", "1",
                str(palette_path),
            ]
            run_ffmpeg(palette_command)

            gif_command = [
                "ffmpeg", "-y",
                "-threads", "1",
                "-filter_threads", "1",
                "-i", str(source),
                "-i", str(palette_path),
                "-t", str(MAX_GIF_DURATION),
                "-an",
                "-filter_complex",
                (
                    "[0:v]fps=8,scale=320:-1:flags=fast_bilinear[v];"
                    "[v][1:v]paletteuse=dither=bayer:bayer_scale=3"
                ),
                "-loop", "0",
                "-threads", "1",
                str(output_path),
            ]
            run_ffmpeg(gif_command)

        else:
            mp4_command = common + [
                "-vf", "scale=480:-2:flags=fast_bilinear",
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-crf", "28",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-threads", "1",
                str(output_path),
            ]
            run_ffmpeg(mp4_command)

        if not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError("Converted file was not created")

        if output_path.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail=f"Converted file exceeds the {MAX_FILE_MB} MB limit."
            )

        media_type = "image/gif" if req.format == "gif" else "video/mp4"

        logger.info(
            "GIF/media conversion completed successfully: %s",
            output_path.name
        )

        return FileResponse(
            path=output_path,
            filename=f"{title}.{req.format}",
            media_type=media_type,
            background=BackgroundTask(
                lambda: shutil.rmtree(temp_dir, ignore_errors=True)
            )
        )

    except HTTPException:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    except subprocess.TimeoutExpired:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=408,
            detail="Media conversion timed out. Try a shorter clip."
        )

    except Exception as e:
        logger.exception(
            "GIF DOWNLOAD ERROR: %s: %s",
            type(e).__name__,
            e
        )
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=422,
            detail="Could not convert or download this media. Check server logs."
        )

    finally:
        GIF_LOCK.release()
