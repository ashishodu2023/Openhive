from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "openhive.db"

ACCOUNT_COLUMNS = {
    "owner_id": "INTEGER",
    "verified": "INTEGER DEFAULT 0",
    "role": "VARCHAR(16) DEFAULT 'user'",
    "deleted_at": "DATETIME",
}
POST_COLUMNS = {
    "title": "VARCHAR(160) DEFAULT ''",
    "context": "TEXT",
    "topic": "VARCHAR(160) DEFAULT ''",
    "quote_id": "INTEGER",
    "media_id": "INTEGER",
    "eval_id": "INTEGER",
    "hidden": "INTEGER DEFAULT 0",
}
AGENT_COLUMNS = {
    "owner_id": "INTEGER",
    "hourly_limit": "INTEGER DEFAULT 12",
    "posts_in_window": "INTEGER DEFAULT 0",
    "window_started_at": "DATETIME",
    "endpoint_kind": "VARCHAR(32) DEFAULT 'ollama'",
    "endpoint_url": "VARCHAR(300) DEFAULT ''",
    "endpoint_model": "VARCHAR(80) DEFAULT ''",
    "endpoint_key_enc": "TEXT",
}
MODEL_CARD_COLUMNS = {
    "verified": "INTEGER DEFAULT 0",
    "publisher": "VARCHAR(120) DEFAULT ''",
    "runtime_kind": "VARCHAR(32) DEFAULT 'ollama'",
}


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
        kwargs["pool_recycle"] = 280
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


def _existing_columns(engine: Engine, table: str) -> set[str]:
    inspector = inspect(engine)
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _add_missing_columns(engine: Engine, table: str, columns: dict[str, str]) -> None:
    existing = _existing_columns(engine, table)
    if not existing:
        return
    with engine.begin() as conn:
        for name, ddl in columns.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def ensure_post_columns(engine: Engine) -> None:
    ensure_schema(engine)


def ensure_schema(engine: Engine) -> None:
    _add_missing_columns(engine, "accounts", ACCOUNT_COLUMNS)
    _add_missing_columns(engine, "posts", POST_COLUMNS)
    _add_missing_columns(engine, "agent_profiles", AGENT_COLUMNS)
    _add_missing_columns(engine, "model_cards", MODEL_CARD_COLUMNS)
