
import ipaddress
import logging
import os
import re
import shutil
import socket
import tempfile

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
    version="1.1.0"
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


# Request models
class VideoRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class DownloadRequest(VideoRequest):
    quality: str = Field(default="best", max_length=40)
    format: str = Field(
        default="mp4",
        pattern="^(mp4|original)$"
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
            detail="Please provide a valid public http/https video URL."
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
        "extractor_args": {
    "youtube": {
        "player_client": ["mweb", "tv", "web_safari"]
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

    return title[:100] or "alk3ndi-video"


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


# Download endpoint
@app.post("/api/download")
def download(req: DownloadRequest):
    url = validate_public_url(req.url)

    temp_dir = tempfile.mkdtemp(
        prefix="alk3ndi_"
    )

    quality = (
        req.quality
        if req.quality == "best" or req.quality.isdigit()
        else "best"
    )

    try:
        logger.info("Starting download request")

        # Check video information before downloading
        with yt_dlp.YoutubeDL(ydl_options()) as ydl:
            preview = ydl.extract_info(
                url,
                download=False
            )

        if not preview:
            raise ValueError("No video information returned")

        check_duration(preview)

        # Format selection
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

        # Download
        with yt_dlp.YoutubeDL(opts) as ydl:
            info_data = ydl.extract_info(
                url,
                download=True
            )

        files = [
            p for p in Path(temp_dir).iterdir()
            if p.is_file()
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

        title = safe_filename(
            (info_data or {}).get("title", "alk3ndi-video")
        )

        suffix = file_path.suffix or (
            ".mp4" if req.format == "mp4" else ".bin"
        )

        logger.info(
            "Download completed successfully: %s",
            title
        )

        return FileResponse(
            path=file_path,
            filename=title + suffix,
            media_type="application/octet-stream",
            background=BackgroundTask(
                lambda: shutil.rmtree(
                    temp_dir,
                    ignore_errors=True
                )
            )
        )

    except HTTPException:
        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )
        raise

    except Exception as e:
        logger.exception(
            "YT-DLP DOWNLOAD ERROR: %s: %s",
            type(e).__name__,
            e
        )

        shutil.rmtree(
            temp_dir,
            ignore_errors=True
        )

        raise HTTPException(
            status_code=422,
            detail="Download failed. Check server logs."
        )
