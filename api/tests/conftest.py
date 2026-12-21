"""Test muhiti.

- Har sessiya uchun alohida vaqtinchalik SQLite fayl. Asosiy data.db ga hech qachon tegilmaydi.
- Telegram tarmog'iga chiqilmaydi: tg._post yozib olinadi (SENT ro'yxati).
- Bot tokeni — faqat test uchun soxta qiymat (kodda yoki muhitda haqiqiy token yo'q).
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API_DIR))

_TMP = tempfile.mkdtemp(prefix="bd_test_")
# PostgreSQL bilan test: TEST_DATABASE_URL (faqat test bazasi; nomida 'test' bo'lishi shart).
# Bo'sh bo'lsa — vaqtinchalik SQLite. Jonli baza bu yerda hech qachon ishlatilmaydi.
_TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
if _TEST_URL and "test" not in _TEST_URL.rsplit("/", 1)[-1]:
    raise RuntimeError("TEST_DATABASE_URL nomida 'test' bo'lgan test bazasi bo'lishi kerak")
os.environ["DATABASE_URL"] = _TEST_URL or f"sqlite:///{_TMP}/test.db"
os.environ["APP_ENV"] = "development"
os.environ["TELEGRAM_BOT_TOKEN_STAFF"] = "123456:TEST-ONLY-NOT-A-REAL-TOKEN"
os.environ["ADMIN_TELEGRAM_IDS"] = "100000001"
os.environ["PUBLIC_BASE_URL"] = "https://briket.test"
os.environ["AUTO_CREATE_SCHEMA"] = "0"
os.environ["TELEGRAM_INITDATA_MAX_AGE"] = "86400"
os.environ.pop("TELEGRAM_STAFF_CHAT_ID", None)

import tg  # noqa: E402
from database import Base, SessionLocal, engine  # noqa: E402
from devtools import make_init_data  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from seed import seed_demo  # noqa: E402
import main  # noqa: E402

TOKEN = os.environ["TELEGRAM_BOT_TOKEN_STAFF"]
OWNER_ID = 100000001
DEMO_A, DEMO_B, DEMO_C = 900000001, 900000002, 900000003   # demo xodimlar (seed.py)
SENT: list[tuple[str, dict]] = []


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    SENT.clear()

    def fake_post(token, method, payload):
        SENT.append((method, payload))
        return True

    monkeypatch.setattr(tg, "_post", fake_post)
    yield


@pytest.fixture()
def db_reset():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture()
def client(db_reset):
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def demo(client):
    with SessionLocal() as s:
        assert seed_demo(s) is True


def hdr(tg_id: int, name: str = "Test Foydalanuvchi", username: str | None = None, auth_date=None) -> dict:
    user = {"id": tg_id, "first_name": name, "username": username if username is not None else f"user{tg_id}"}
    return {"X-Telegram-Init-Data": make_init_data(TOKEN, user, auth_date)}


OWNER = hdr(OWNER_ID, "Egasi", "egasi")


def approve_worker(client, tg_id: int, name: str = "Xodim") -> dict:
    """Xodim so'rov yuboradi, egasi tasdiqlaydi. Xodimning headerlarini qaytaradi."""
    r = client.post("/api/access-requests", headers=hdr(tg_id, name))
    assert r.status_code == 200, r.text
    rid = r.json()["request"]["id"]
    r2 = client.post(f"/api/access-requests/{rid}/approve", headers=OWNER)
    assert r2.status_code == 200, r2.text
    return hdr(tg_id, name)


def staff_id_of(client, headers) -> int:
    return client.get("/api/me", headers=headers).json()["staff"]["id"]
