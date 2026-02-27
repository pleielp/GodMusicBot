from __future__ import annotations

import asyncio
import logging
from time import time

import discord
import yt_dlp as youtube_dl

from config import ffmpeg_executable_path

logger = logging.getLogger(__name__)


# Suppress noise about console usage from errors
youtube_dl.utils.bug_reports_message = lambda *args, **kwargs: ""

YTDL_FORMAT_OPTIONS = {
    "format": "bestaudio/best",
    "outtmpl": "%(extractor)s-%(id)s-%(title)s.%(ext)s",
    "restrictfilenames": True,
    "noplaylist": True,
    "nocheckcertificate": True,
    "ignoreerrors": False,
    "logtostderr": False,
    "quiet": True,
    "no_warnings": True,
    "default_search": "auto",
    "source_address": "0.0.0.0",
    "skip-download": True,
}

FFMPEG_OPTIONS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -analyzeduration 0 -probesize 32",
    "options": "-vn",
}

ytdl = youtube_dl.YoutubeDL(YTDL_FORMAT_OPTIONS)


class YTDLSource(discord.PCMVolumeTransformer):
    def __init__(self, source, *, data, volume: float = 0.5):
        super().__init__(source, volume)
        self.data = data
        self.title = data.get("title")
        self.url = data.get("url")

    @classmethod
    async def get_filename(cls, url: str, *, loop=None, stream: bool = False):
        loop = loop or asyncio.get_running_loop()
        logger.info("get_filename 요청 - url=%s", url)

        started_at = time()
        try:
            data = await loop.run_in_executor(
                None, lambda: ytdl.extract_info(url, download=False)
            )
        except Exception as e:
            logger.error("yt-dlp 추출 중 오류 발생: %s", e)
            raise

        logger.info("yt-dlp extract_info 소요시간=%.3fs", time() - started_at)

        if not data:
            raise ValueError(f"'{url}'에서 데이터를 가져오지 못했습니다.")

        if "entries" in data:
            data = data["entries"][0]

        filename = data["url"] if stream else ytdl.prepare_filename(data)
        return filename, data

    @classmethod
    async def from_filename(cls, filename: str, data):
        return cls(
            discord.FFmpegPCMAudio(
                filename,
                executable=ffmpeg_executable_path(),
                **FFMPEG_OPTIONS,
            ),
            data=data,
        )

    @classmethod
    async def from_url(cls, url: str, *, loop=None, stream: bool = False):
        loop = loop or asyncio.get_running_loop()
        try:
            data = await loop.run_in_executor(
                None, lambda: ytdl.extract_info(url, download=False)
            )
        except Exception as e:
            logger.error("yt-dlp 추출 중 오류 발생: %s", e)
            raise

        if not data:
            raise ValueError(f"'{url}'에서 데이터를 가져오지 못했습니다.")

        if "entries" in data:
            data = data["entries"][0]

        filename = data["url"] if stream else ytdl.prepare_filename(data)
        return cls(
            discord.FFmpegPCMAudio(
                filename,
                executable=ffmpeg_executable_path(),
                **FFMPEG_OPTIONS,
            ),
            data=data,
        )

