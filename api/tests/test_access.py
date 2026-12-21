"""Kirish, ruxsat so'rovi, egasi tasdiqlashi, rad etish, bekor qilish va server tomonidagi himoya."""
import re
import time

import pytest

from conftest import DEMO_A, OWNER, OWNER_ID, SENT, approve_worker, hdr, staff_id_of
from devtools import make_init_data


def test_missing_initdata_is_401(client):
    r = client.get("/api/me")
    assert r.status_code == 401
    assert r.json()["detail"]["reason"] == "missing"


def test_forged_initdata_is_401(client):
    forged = make_init_data("999999:WRONG-TOKEN", {"id": 555, "first_name": "Soxta"})
    r = client.get("/api/me", headers={"X-Telegram-Init-Data": forged})
    assert r.status_code == 401
    assert r.json()["detail"]["reason"] == "hash_mismatch"


def test_tampered_user_field_is_401(client):
    good = hdr(555, "Asl")["X-Telegram-Init-Data"]
    tampered = good.replace("%22id%22%3A555", "%22id%22%3A100000001")
    assert tampered != good, "test setup: replacement did not apply"
    r = client.get("/api/me", headers={"X-Telegram-Init-Data": tampered})
    assert r.status_code == 401


def test_stale_initdata_is_401(client):
    old = hdr(555, "Eskirgan", auth_date=int(time.time()) - 90_000)
    r = client.get("/api/me", headers=old)
    assert r.status_code == 401
    assert r.json()["detail"]["reason"] == "expired"


def test_owner_enters_automatically(client):
    me = client.get("/api/me", headers=OWNER).json()
    assert me["approved"] is True
    assert me["is_owner"] is True
    assert me["role"] == "Egasi"


def test_unapproved_user_gets_no_data(client):
    h = hdr(700001, "Yangi")
    me = client.get("/api/me", headers=h).json()
    assert me["state"] == "none" and me["approved"] is False
    r = client.get("/api/yukxati", headers=h)
    assert r.status_code == 403
    assert r.json()["detail"]["reason"] == "none"


def test_access_request_flow_and_messages(client):
    h = hdr(700002, "Ali", "ali_test")
    r = client.post("/api/access-requests", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "pending"
    assert body["message"] == "Kirish so'rovi yuborildi. Egasi tasdiqlashini kuting."
    assert client.get("/api/me", headers=h).json()["state"] == "pending"
    again = client.post("/api/access-requests", headers=h).json()
    assert again["created"] is False  # takror so'rov yangi yozuv ochmaydi


def test_owner_receives_telegram_request_with_buttons(client):
    h = hdr(700003, "Vali", "vali_user")
    client.post("/api/access-requests", headers=h)
    msgs = [p for method, p in SENT if method == "sendMessage" and p["chat_id"] == OWNER_ID]
    assert msgs, "egaga xabar yuborilmadi"
    text = msgs[-1]["text"]
    assert "Vali" in text and "@vali_user" in text
    assert re.search(r"\d{2}\.\d{2}\.\d{4}", text), "vaqt sana formatida emas"
    row = msgs[-1]["reply_markup"]["inline_keyboard"][0]
    assert [b["text"] for b in row] == ["✅ Tasdiqlash", "❌ Rad etish"]
    assert all("web_app" in b for b in row)


def test_approve_grants_access(client):
    h = approve_worker(client, 700004, "Olim")
    me = client.get("/api/me", headers=h).json()
    assert me["approved"] is True
    assert me["is_owner"] is False
    assert me["role"] == "Sotuvchi"
    assert me["staff"]["name"] == "Olim"
    assert client.get("/api/yukxati", headers=h).status_code == 200


def test_reject_shows_clear_message(client):
    h = hdr(700005, "Rad")
    rid = client.post("/api/access-requests", headers=h).json()["request"]["id"]
    assert client.post(f"/api/access-requests/{rid}/reject", headers=OWNER).status_code == 200
    me = client.get("/api/me", headers=h).json()
    assert me["state"] == "rejected"
    assert me["message"] == "Sizga ruxsat berilmagan."
    assert client.get("/api/yukxati", headers=h).status_code == 403


def test_rejected_user_may_request_again(client):
    h = hdr(700006, "Qayta")
    rid = client.post("/api/access-requests", headers=h).json()["request"]["id"]
    client.post(f"/api/access-requests/{rid}/reject", headers=OWNER)
    r = client.post("/api/access-requests", headers=h).json()
    assert r["state"] == "pending"
    new_rid = r["request"]["id"]
    assert new_rid != rid
    assert client.post(f"/api/access-requests/{new_rid}/approve", headers=OWNER).status_code == 200


def test_revoke_blocks_and_owner_cannot_be_revoked(client):
    h = approve_worker(client, 700007, "Olib")
    assert client.get("/api/yukxati", headers=h).status_code == 200
    users = client.get("/api/owner/users", headers=OWNER).json()["users"]
    uid = next(u["id"] for u in users if u["telegram_id"] == 700007)
    assert client.post(f"/api/owner/users/{uid}/revoke", headers=OWNER).status_code == 200
    r = client.get("/api/yukxati", headers=h)
    assert r.status_code == 403
    assert r.json()["detail"]["reason"] == "revoked"
    owner_uid = next(u["id"] for u in users if u["telegram_id"] == OWNER_ID)
    assert client.post(f"/api/owner/users/{owner_uid}/revoke", headers=OWNER).status_code == 400


def test_revoked_user_can_request_again(client):
    h = approve_worker(client, 700008, "Qaytadan")
    users = client.get("/api/owner/users", headers=OWNER).json()["users"]
    uid = next(u["id"] for u in users if u["telegram_id"] == 700008)
    client.post(f"/api/owner/users/{uid}/revoke", headers=OWNER)
    assert client.post("/api/access-requests", headers=h).json()["state"] == "pending"


OWNER_ONLY = [
    ("get", "/api/settings", None),
    ("patch", "/api/settings", {"company_name": "X"}),
    ("post", "/api/products", {"name": "X", "base_price": 1}),
    ("patch", "/api/products/1", {"base_price": 1}),
    ("patch", "/api/products/1", {"stock": 99999}),
    ("patch", "/api/products/1", {"is_active": False}),
    ("patch", "/api/staff/1", {"name": "Hacker", "share_pct": 99}),
    ("post", "/api/ulush/withdraw", {"staff_id": 1, "amount": 1}),
    ("post", "/api/expenses", {"amount": 1}),
    ("get", "/api/expenses", None),
    ("get", "/api/orders", None),
    ("get", "/api/owner/overview", None),
    ("get", "/api/owner/users", None),
    ("get", "/api/access-requests", None),
    ("post", "/api/access-requests/1/approve", None),
    ("post", "/api/access-requests/1/reject", None),
    ("post", "/api/owner/users/1/revoke", None),
    ("get", "/api/admin/dashboard", None),
    ("get", "/api/reports/monthly", None),
    ("get", "/api/staff", None),
    ("get", "/api/meta", None),
    ("get", "/api/raw-materials", None),
    ("patch", "/api/raw-materials/1", {"qty": 1}),
    ("get", "/api/batches", None),
    ("patch", "/api/batches/1", {"packed": 1}),
]


@pytest.mark.parametrize("method,path,body", OWNER_ONLY, ids=[f"{m} {p}" for m, p, _ in OWNER_ONLY])
def test_worker_blocked_from_owner_endpoints(client, demo, method, path, body):
    h = approve_worker(client, 700010, "Sotuvchi")
    fn = getattr(client, method)
    r = fn(path, headers=h, json=body) if body is not None else fn(path, headers=h)
    assert r.status_code == 403, (path, r.status_code, r.text[:200])


def test_client_supplied_staff_id_is_ignored(client, demo):
    h = approve_worker(client, 700009, "Ishonchsiz")
    mine = staff_id_of(client, h)
    other = staff_id_of(client, hdr(DEMO_A))
    assert other != mine
    body = {"store_id": 2, "payment_type": "naqd", "staff_id": other,
            "items": [{"product_id": 1, "qty": 1}]}
    r = client.post("/api/yukxati", headers=h, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["staff_id"] == mine
