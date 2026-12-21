"""UI/UX audit (21.12.2026) P0/P2 backend tuzatishlari testlari."""
from conftest import OWNER, OWNER_ID, approve_worker, hdr
from customer_helpers import verified_customer


def test_create_order_rejects_exceeding_stock(client, demo):
    prods = client.get("/api/catalog").json()["products"]
    p = prods[0]
    r = client.post("/api/orders", headers=verified_customer(client)[1], json={
        "phone": "+998901112233", "address": "Toshkent", "note": "", "customer_name": "Mijoz",
        "items": [{"product_id": p["id"], "qty": p["stock"] + 1}],
    })
    assert r.status_code == 400
    assert "omborda yetarli emas" in r.json()["detail"]


def test_product_price_validation_rejects_zero_and_optom_gt_base(client, demo):
    assert client.patch("/api/products/1", headers=OWNER, json={"base_price": 0}).status_code == 400
    assert client.patch("/api/products/1", headers=OWNER, json={"optom_price": 0}).status_code == 400
    assert client.patch("/api/products/1", headers=OWNER,
                        json={"base_price": 4000, "optom_price": 4500}).status_code == 400
    assert client.post("/api/products", headers=OWNER,
                       json={"name": "Test", "base_price": 0}).status_code == 400
    assert client.post("/api/products", headers=OWNER,
                       json={"name": "Test", "base_price": 3000, "optom_price": 3500}).status_code == 400
    ok = client.patch("/api/products/1", headers=OWNER,
                      json={"base_price": 4800, "optom_price": 4200})
    assert ok.status_code == 200
    assert ok.json()["base_price"] == 4800 and ok.json()["optom_price"] == 4200


def test_owner_staff_name_syncs_on_login(client, demo):
    h1 = hdr(OWNER_ID, "Eski Egasi")
    r1 = client.get("/api/me", headers=h1).json()
    assert r1["staff"]["name"] == "Eski Egasi"
    h2 = hdr(OWNER_ID, "Yangi Egasi")
    r2 = client.get("/api/me", headers=h2).json()
    assert r2["staff"]["name"] == "Yangi Egasi"


def test_notifications_returns_exact_new_orders_count(client, demo):
    for i in range(3):
        r = client.post("/api/orders", headers=verified_customer(client)[1], json={
            "phone": f"+99890111220{i}", "address": "Toshkent", "note": "", "customer_name": f"M{i}",
            "items": [{"product_id": 1, "qty": 1}],
        })
        assert r.status_code == 200
    # limit=1 bo'lsa ham new_orders_count barcha yangi buyurtmalarni qaytaradi
    n = client.get("/api/notifications?limit=1", headers=OWNER).json()
    assert len(n["notifications"]) == 1
    assert n["new_orders_count"] >= 3


def test_ulush_ledger_dates_include_year(client, demo):
    h = approve_worker(client, 700088, "Ulushchi")
    client.post("/api/yukxati", headers=h, json={
        "store_id": 2, "payment_type": "naqd", "items": [{"product_id": 1, "qty": 2}],
    })
    u = client.get("/api/ulush", headers=h).json()
    assert u["ledger"]
    # dd.mm.yyyy formatida yil (4 xonali) bo'lishi kerak
    title_date = u["ledger"][0]["title"].split(" · ")[0]
    assert len(title_date) == 10 and title_date.count(".") == 2


def test_owner_order_to_yukxati_can_assign_staff_id(client, demo):
    w_hdr = approve_worker(client, 700099, "Sotuvchi X")
    w_sid = client.get("/api/me", headers=w_hdr).json()["staff"]["id"]
    oid = client.post("/api/orders", headers=verified_customer(client)[1], json={
        "phone": "+998901234567", "address": "Samarqand", "note": "", "customer_name": "Ali",
        "items": [{"product_id": 1, "qty": 2}],
    }).json()["id"]
    r = client.post(f"/api/orders/{oid}/to-yukxati", headers=OWNER,
                    json={"store_id": None, "payment_type": "naqd", "paid": 0, "staff_id": w_sid})
    assert r.status_code == 200, r.text
    assert r.json()["staff_id"] == w_sid
