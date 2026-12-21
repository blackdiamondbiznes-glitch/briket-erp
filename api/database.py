"""Black Diamond — baza ulanishi.

Lokal/test: SQLite fayl. Production: DATABASE_URL (PostgreSQL) majburiy — config.database_url().
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

import config


def normalize_db_url(url: str) -> str:
    """postgres:// yoki postgresql:// URL ni psycopg (v3) drayveriga moslaydi."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def make_engine(url: str):
    url = normalize_db_url(url)
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 30}
    return create_engine(url, connect_args=connect_args, future=True, pool_pre_ping=True)


engine = make_engine(config.database_url())
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
