from __future__ import annotations

import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _load_dotenv_if_present() -> None:
    """
    의존성 없이 .env를 아주 단순하게 로드한다.
    - KEY=VALUE 형태만 지원
    - 따옴표/이스케이프/멀티라인 등은 지원하지 않음
    """
    env_path = Path(".env")
    if not env_path.exists():
        return

    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception:
        # .env 파싱 실패는 치명적이지 않게 무시 (로그는 main에서)
        return


def get_discord_token() -> str:
    _load_dotenv_if_present()
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "DISCORD_TOKEN이 설정되어 있지 않습니다. "
            "프로젝트 루트에 .env 파일을 만들고 DISCORD_TOKEN=... 을 설정하거나 "
            "환경변수 DISCORD_TOKEN을 설정해 주세요."
        )
    return token


def runtime_dir() -> Path:
    """
    실행 기준 디렉터리.
    - 개발 시: 이 파일이 있는 폴더
    - PyInstaller onedir 실행 시: 내부 리소스(_internal)를 가리키는 _MEIPASS
    """
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", None)
        if base:
            return Path(base).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def ffmpeg_executable_path() -> str:
    return str((runtime_dir() / "ffmpeg.exe").resolve())


def setup_logging() -> logging.Logger:
    log_dir = runtime_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "bot.log"

    handlers: list[logging.Handler] = [
        RotatingFileHandler(
            log_file,
            maxBytes=2_000_000,
            backupCount=3,
            encoding="utf-8",
        )
    ]
    if not getattr(sys, "frozen", False):
        handlers.append(logging.StreamHandler())

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        handlers=handlers,
    )

    return logging.getLogger("god_music_bot")


