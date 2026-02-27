from __future__ import annotations

import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _load_dotenv_if_present() -> None:
    """
    의존성 없이 .env를 단순하게 로드합니다.
    - KEY=VALUE 형태 지원
    - 양쪽의 따옴표 자동 제거 지원
    """
    env_path = Path(".env")
    if not env_path.exists():
        return

    try:
        content = env_path.read_text(encoding="utf-8")
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            
            # 값의 양 끝에 따옴표가 있다면 제거
            if value and value[0] in ('"', "'") and value[-1] == value[0]:
                value = value[1:-1]
                
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception as e:
        print(f"Warning: .env 파일 파싱 실패 ({e})")
        return


def get_discord_token() -> str:
    _load_dotenv_if_present()
    token = os.getenv("DISCORD_TOKEN", "").strip()
    
    if not token:
        raise RuntimeError(
            "DISCORD_TOKEN이 설정되어 있지 않습니다.\n"
            "프로젝트 루트에 .env 파일을 만들고 'DISCORD_TOKEN=당신의_토큰'을 입력하거나, "
            "환경변수에 직접 설정해주세요."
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


