from collections.abc import Generator
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings, normalize_database_url, uses_transaction_pooler


class Base(DeclarativeBase):
    pass


def _engine_kwargs(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}

    kwargs: dict = {"pool_pre_ping": True}
    connect_args: dict = {}

    # Supabase Transaction Pooler (and serverless runtimes) should not keep
    # SQLAlchemy QueuePool connections alive across requests.
    serverless = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
    if serverless or uses_transaction_pooler(url):
        kwargs["poolclass"] = NullPool
        connect_args["prepare_threshold"] = None

    if connect_args:
        kwargs["connect_args"] = connect_args
    return kwargs


settings = get_settings()
_database_url = normalize_database_url(settings.database_url)
engine = create_engine(_database_url, **_engine_kwargs(_database_url))
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_engine(database_url: str | None = None) -> None:
    global engine, SessionLocal
    url = normalize_database_url(database_url or get_settings().database_url)
    engine = create_engine(url, **_engine_kwargs(url))
    SessionLocal.configure(bind=engine)
