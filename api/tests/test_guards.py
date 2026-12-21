"""Holat qoidalari: kirish so'rovini faqat «kutilmoqda» holatida qaror qilish mumkin."""
from conftest import OWNER, hdr


def _new_request(client, tg_id, name):
    r = client.post("/api/access-requests", headers=hdr(tg_id, name))
    assert r.status_code == 200, r.text
    return r.json()["request"]["id"]


def test_approve_twice_is_refused(client):
    rid = _new_request(client, 700201, "Ikki Marta")
    assert client.post(f"/api/access-requests/{rid}/approve", headers=OWNER).status_code == 200
    r = client.post(f"/api/access-requests/{rid}/approve", headers=OWNER)
    assert r.status_code == 400
    assert "allaqachon" in r.json()["detail"]


def test_reject_after_approve_is_refused(client):
    rid = _new_request(client, 700202, "Tasdiqlangan")
    assert client.post(f"/api/access-requests/{rid}/approve", headers=OWNER).status_code == 200
    r = client.post(f"/api/access-requests/{rid}/reject", headers=OWNER)
    assert r.status_code == 400
    assert "allaqachon" in r.json()["detail"]


def test_approve_after_reject_is_refused(client):
    rid = _new_request(client, 700203, "Rad Etilgan")
    assert client.post(f"/api/access-requests/{rid}/reject", headers=OWNER).status_code == 200
    r = client.post(f"/api/access-requests/{rid}/approve", headers=OWNER)
    assert r.status_code == 400
    # rad etilgan foydalanuvchi ruxsat olmagan bo'lib qoladi
    assert client.get("/api/me", headers=hdr(700203, "Rad Etilgan")).json()["approved"] is False


def test_pending_request_is_decidable_once(client):
    rid = _new_request(client, 700204, "Kutayotgan")
    assert client.post(f"/api/access-requests/{rid}/reject", headers=OWNER).status_code == 200
    assert client.post(f"/api/access-requests/{rid}/reject", headers=OWNER).status_code == 400
