from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = ROOT / "data" / "backups"


def backup_sqlite(path: Path) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = BACKUP_DIR / f"openhive-{stamp}.db"
    shutil.copy2(path, dest)
    return dest


def backup_mysql(url: str) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = BACKUP_DIR / f"openhive-{stamp}.sql"
    parsed = urlparse(url.replace("mysql+pymysql://", "mysql://", 1))
    env = os.environ.copy()
    if parsed.password:
        env["MYSQL_PWD"] = parsed.password
    command = [
        "mysqldump",
        "-h",
        parsed.hostname or "127.0.0.1",
        "-P",
        str(parsed.port or 3306),
        "-u",
        parsed.username or "openhive",
        parsed.path.lstrip("/").split("?")[0] or "openhive",
    ]
    with dest.open("w", encoding="utf-8") as handle:
        subprocess.run(command, check=True, stdout=handle, env=env)
    return dest


def main() -> None:
    sqlite_path = os.environ.get("OPENHIVE_DB")
    mysql_url = os.environ.get("OPENHIVE_DATABASE_URL")
    if sqlite_path:
        print(backup_sqlite(Path(sqlite_path)))
        return
    if mysql_url:
        print(backup_mysql(mysql_url))
        return
    default_db = ROOT / "data" / "openhive.db"
    if default_db.exists():
        print(backup_sqlite(default_db))
        return
    raise SystemExit("Set OPENHIVE_DB or OPENHIVE_DATABASE_URL before backing up")


if __name__ == "__main__":
    main()
