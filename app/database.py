from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "openhive.db"


class Base(DeclarativeBase):
    pass


def database_url(path: str | Path | None = None) -> str:
    if path:
        db_path = Path(path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"
    env_path = os.environ.get("OPENHIVE_DB")
    if env_path:
        db_path = Path(env_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"
    mysql_url = os.environ.get("OPENHIVE_DATABASE_URL")
    if mysql_url:
        return mysql_url
    DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"


def is_sqlite(url: str) -> bool:
    return url.startswith("sqlite:")


def make_engine(url: str | None = None) -> Engine:
    resolved = url or database_url()
    kwargs: dict = {}
    if is_sqlite(resolved):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_pre_ping"] = True
    engine = create_engine(resolved, **kwargs)

    if is_sqlite(resolved):

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def ensure_post_columns(engine: Engine) -> None:
    if not is_sqlite(str(engine.url)):
        return
    with engine.begin() as conn:
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(posts)"))}
        if "title" not in columns:
            conn.execute(text("ALTER TABLE posts ADD COLUMN title VARCHAR(160) DEFAULT ''"))
        if "context" not in columns:
            conn.execute(text("ALTER TABLE posts ADD COLUMN context TEXT DEFAULT ''"))
