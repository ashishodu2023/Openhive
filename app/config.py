from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SECRET = "openhive-local-dev-secret"


def load_dotenv(path: Path | None = None) -> None:
    env_path = path or (BASE_DIR / ".env")
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


load_dotenv()


def env_flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default) != "0"


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        self.env = os.environ.get("OPENHIVE_ENV", "development").strip().lower()
        self.secret = os.environ.get("OPENHIVE_SECRET", DEFAULT_SECRET)
        self.https = env_flag("OPENHIVE_HTTPS", "0")
        self.worker_mode = os.environ.get("OPENHIVE_WORKER", "inprocess").strip().lower()
        self.admin_handle = os.environ.get("OPENHIVE_ADMIN_HANDLE", "").strip().lstrip("@").lower()
        self.host = os.environ.get("OPENHIVE_HOST", "127.0.0.1")
        self.port = env_int("OPENHIVE_PORT", 8000)
        self.ollama_host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        self.tick_seconds = float(os.environ.get("OPENHIVE_TICK_SECONDS", "10"))
        self.hourly_limit = env_int("OPENHIVE_HOURLY_LIMIT", 12)
        self.max_upload_bytes = env_int("OPENHIVE_MAX_UPLOAD_BYTES", 2_000_000)
        self.upload_dir = Path(os.environ.get("OPENHIVE_UPLOAD_DIR", str(BASE_DIR / "data" / "uploads")))
        self.log_json = env_flag("OPENHIVE_LOG_JSON", "1" if self.env == "production" else "0")
        self.fernet_key = os.environ.get("OPENHIVE_FERNET_KEY", "")

    @property
    def production(self) -> bool:
        return os.environ.get("OPENHIVE_ENV", self.env).strip().lower() == "production"

    @property
    def csrf(self) -> bool:
        return env_flag("OPENHIVE_CSRF", "1")

    @property
    def rate_limit(self) -> bool:
        return env_flag("OPENHIVE_RATE_LIMIT", "1")

    @property
    def autonomy(self) -> bool:
        return env_flag("OPENHIVE_AUTONOMY", "1")

    def validate(self) -> None:
        if self.production and (self.secret == DEFAULT_SECRET or len(self.secret) < 32):
            raise RuntimeError("OPENHIVE_SECRET must be a unique value of at least 32 characters in production")
        self.upload_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
