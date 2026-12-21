"""Himoya: SPA yo'l traversal, CORS allowlist, productionda PostgreSQL, seed, vaqt zonasi,
maxfiy ismlar, raqamlarning parallelda takrorlanmasligi, bitta buyurtma → bitta yuk xati (DB)."""
import threading
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import config
import models as m
from conftest import hdr
from database import SessionLocal
from numbering import allocate_number
from seed import seed_demo

WEB_DIST = Path(__file__).resolve().parent.parent.parent / "web" / "dist"


def test_spa_never_serves_source_files(client):
    assert WEB_DIST.exists(), "web/dist yo'q — `npm run build` kerak"
    for path in ["/..%2F..%2Fapi%2Fmain.py", "/..%2F..%2Fapi%2Fdatabase.py",
                 "/%2e%2e/%2e%2e/api/config.py", "/../../api/config.py"]:
        r = client.get(path)
        assert "FastAPI(" not in r.text and "def database_url" not in r.text, path


def test_cors_is_explicit_allowlist(client):
    evil = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert evil.headers.get("access-control-allow-origin") is None
    ok = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert ok.headers.get("access-control-allow-origin") != "*"


def test_production_needs_postgres_and_refuses_sqlite(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        config.database_url()
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/x.db")
    with pytest.raises(RuntimeError):
        config.database_url()
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pw@db.example/briket")
    assert config.database_url().startswith("postgresql+psycopg://")


def test_production_schema_and_seed_are_not_automatic(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("AUTO_CREATE_SCHEMA", raising=False)
    assert config.auto_create_schema() is False
    with SessionLocal() as s:
        with pytest.raises(RuntimeError):
            seed_demo(s)


def test_startup_does_not_seed(client):
    with SessionLocal() as s:
        assert s.scalar(select(m.Product.id).limit(1)) is None


def test_sample_names_are_not_users(client, demo):
    banned = {"Bekzod Karimov", "Jasur To'xtayev", "Dilshod Rahimov"}
    with SessionLocal() as s:
        names = set(s.scalars(select(m.Staff.name)).all()) | set(s.scalars(select(m.AppUser.full_name)).all())
    assert not (names & banned)


def test_timestamps_are_tashkent(client):
    r = client.post("/api/access-requests", headers=hdr(700100, "Vaqt")).json()
    assert r["request"]["created_at"].endswith("+05:00")


def test_source_order_is_unique_in_database(client, demo):
    with SessionLocal() as s:
        order = s.scalar(select(m.Order).limit(1))
        s.add_all([
            m.YukXati(number=900, store_id=1, customer_name="A", source_order_id=order.id, total=0, paid=0),
            m.YukXati(number=901, store_id=1, customer_name="B", source_order_id=order.id, total=0, paid=0),
        ])
        with pytest.raises(IntegrityError):
            s.commit()


def test_numbers_are_unique_under_concurrency(db_reset):
    results, errors = [], []

    def work():
        try:
            with SessionLocal() as s:
                results.append(allocate_number(s, "race_seq", floor=0))
                s.commit()
        except Exception as e:  # noqa: BLE001 — testda har qanday xato yig'iladi
            errors.append(repr(e))

    threads = [threading.Thread(target=work) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors[:3]
    assert sorted(results) == list(range(1, 13))
