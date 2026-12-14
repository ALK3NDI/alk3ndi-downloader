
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
