"""Mijoz buyurtmasi: token bilan bog'lash, bekor qilish, «Mijozdan buyurtma» bildirishnomasi,
bitta buyurtma = bitta yuk xati."""
from conftest import OWNER, SENT, approve_worker, hdr
from customer_helpers import verified_customer


def _order(client, phone="+998901112233", qty=2, pid=1, headers=None):
    if headers is None:
        _, headers = verified_customer(client, phone=phone)
    return client.post("/api/orders", headers=headers, json={
        "phone": phone, "address": "Toshkent, test 1", "note": "", "customer_name": "Test mijoz",
        "items": [{"product_id": pid, "qty": qty}],
    })


def test_order_creates_token_notice_and_staff_message(client, demo, monkeypatch):
    monkeypatch.setenv("TELEGRAM_STAFF_CHAT_ID", "-100777")
    r = _order(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"] == 1025 and body["access_token"]
    assert body["status"] == "yangi" and body["total"] == 9000
    staff_msgs = [p for mth, p in SENT if mth == "sendMessage" and p["chat_id"] == "-100777"]
    assert staff_msgs and "Mijozdan buyurtma" in staff_msgs[-1]["text"]
    h = approve_worker(client, 700050, "Bildirish")
    notes = client.get("/api/notifications", headers=h).json()["notifications"]
    mine = [n for n in notes if n["order_id"] == body["id"]]
    assert mine and mine[0]["status"] == "new" and "№ 1025" in mine[0]["title"]


def test_short_phone_in_body_ignored_verified_phone_used(client, demo):
    """Telefon endi so'rov tanasidan olinmaydi — bazadagi tasdiqlangan raqam yoziladi."""
    _, h = verified_customer(client, phone="998901112233")
    r = _order(client, phone="123", headers=h)
    assert r.status_code == 200 and r.json()["phone"] == "+998901112233"


def test_my_orders_bound_to_token_not_phone(client, demo):
    tok = _order(client, phone="+998900000099").json()["access_token"]
    assert len(client.post("/api/orders/my", json={"tokens": [tok]}).json()["orders"]) == 1
    assert client.post("/api/orders/my", json={"tokens": []}).json()["orders"] == []
    assert client.post("/api/orders/my", json={"tokens": ["wrong"]}).json()["orders"] == []
    # Telefon bo'yicha qidiruv endi yo'q
    r = client.get("/api/orders/my?phone=+998900000099")
    assert r.status_code in (404, 405)
    assert "orders" not in r.json()


def test_cancel_needs_order_token_or_approved_staff(client, demo):
    r = _order(client).json()
    oid, tok = r["id"], r["access_token"]
    assert client.post(f"/api/orders/{oid}/cancel").status_code == 403
    assert client.post(f"/api/orders/{oid}/cancel", headers={"X-Order-Token": "bad"}).status_code == 403
    ok = client.post(f"/api/orders/{oid}/cancel", headers={"X-Order-Token": tok})
    assert ok.status_code == 200 and ok.json()["status"] == "bekor"
    assert client.post(f"/api/orders/{oid}/cancel", headers={"X-Order-Token": tok}).status_code == 400


def test_approved_worker_can_cancel_any_order(client, demo):
    h = approve_worker(client, 700040, "Bekor")
    oid = _order(client).json()["id"]
    assert client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 200


def test_order_status_requires_approved_staff(client, demo):
    oid = _order(client).json()["id"]
    assert client.post(f"/api/orders/{oid}/status", json={"status": "qabul_qilindi"}).status_code == 401
    h = approve_worker(client, 700042, "Qabul")
    assert client.post(f"/api/orders/{oid}/status", headers=h,
                       json={"status": "qabul_qilindi"}).json()["status"] == "qabul_qilindi"


def test_one_order_makes_one_waybill(client, demo):
    h = approve_worker(client, 700041, "Yuk")
    oid = _order(client, qty=3).json()["id"]
    body = {"store_id": None, "payment_type": "naqd", "paid": 0}
    r1 = client.post(f"/api/orders/{oid}/to-yukxati", headers=h, json=body)
    assert r1.status_code == 200, r1.text
    r2 = client.post(f"/api/orders/{oid}/to-yukxati", headers=h, json=body)
    assert r2.status_code == 400
    assert client.get("/api/yukxati", headers=OWNER).json()["total"] == 20
    order = client.get("/api/orders", headers=OWNER).json()["orders"]
    assert next(o for o in order if o["id"] == oid)["status"] == "yetkazilmoqda"


def test_cancelled_order_cannot_become_waybill(client, demo):
    h = approve_worker(client, 700043, "Bekor2")
    r = _order(client).json()
    client.post(f"/api/orders/{r['id']}/cancel", headers={"X-Order-Token": r["access_token"]})
    res = client.post(f"/api/orders/{r['id']}/to-yukxati", headers=h,
                      json={"store_id": None, "payment_type": "naqd", "paid": 0})
    assert res.status_code == 400
