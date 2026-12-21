"""Uch narx qatlami: (1) katalog narxi — faqat admin; (2) xodimning o'z sotish narxi;
(3) reklama katalogi — o'z narxi yoki admin narxi belgisi bilan."""
from conftest import DEMO_A, DEMO_B, OWNER, approve_worker, hdr


def test_worker_cannot_change_catalog_price_or_stock(client, demo):
    h = approve_worker(client, 700030, "Narx")
    assert client.patch("/api/products/1", headers=h, json={"base_price": 1}).status_code == 403
    assert client.patch("/api/products/1", headers=h, json={"stock": 1}).status_code == 403
    assert client.post("/api/products", headers=h, json={"name": "Yangi", "base_price": 1}).status_code == 403
    p1 = client.get("/api/products", headers=OWNER).json()["products"][0]
    assert p1["base_price"] == 4500 and p1["stock"] == 240


def test_own_price_is_private_and_used_for_new_sales(client, demo):
    a, b = hdr(DEMO_A), hdr(DEMO_B)
    r = client.put("/api/me/prices", headers=a, json={"items": [{"product_id": 1, "base_price": 4200}]})
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["products"] if x["product_id"] == 1)
    assert row["base_price"] == 4200 and row["base_source"] == "own" and row["admin_base_price"] == 4500
    rowb = next(x for x in client.get("/api/me/prices", headers=b).json()["products"] if x["product_id"] == 1)
    assert rowb["base_price"] == 4500 and rowb["base_source"] == "admin"
    ya = client.post("/api/yukxati", headers=a, json={
        "store_id": 2, "payment_type": "naqd", "items": [{"product_id": 1, "qty": 1}]}).json()
    assert ya["items"][0]["price"] == 4200
    yb = client.post("/api/yukxati", headers=b, json={
        "store_id": 2, "payment_type": "naqd", "items": [{"product_id": 1, "qty": 1}]}).json()
    assert yb["items"][0]["price"] == 4500


def test_reklama_own_price_then_admin_marker(client, demo):
    a = hdr(DEMO_A)
    client.put("/api/me/prices", headers=a, json={"items": [{"product_id": 1, "base_price": 4200}]})
    rep = client.get("/api/reklama", headers=a).json()
    p1 = next(p for p in rep["products"] if p["id"] == 1)
    assert p1["base_price"] == 4200 and p1["base_source"] == "own"
    assert "Asosiy narx: 4 200 so'm\n" in p1["ad_text"]  # o'z narxi: belgi yo'q
    p2 = next(p for p in rep["products"] if p["id"] == 2)
    assert p2["base_source"] == "admin" and p2["base_price"] == 6500
    assert "Asosiy narx: 6 500 so'm (admin narxi)" in p2["ad_text"]  # admin narxi: belgi majburiy
    assert "(admin narxi)" not in p1["ad_text"].split("Optom")[0]


def test_clearing_own_price_restores_admin_price(client, demo):
    a = hdr(DEMO_A)
    client.put("/api/me/prices", headers=a, json={"items": [{"product_id": 1, "base_price": 4200}]})
    r = client.put("/api/me/prices", headers=a,
                   json={"items": [{"product_id": 1, "base_price": None, "optom_price": None}]})
    row = next(x for x in r.json()["products"] if x["product_id"] == 1)
    assert row["base_source"] == "admin" and row["base_price"] == 4500


def test_invalid_own_price_rejected(client, demo):
    a = hdr(DEMO_A)
    assert client.put("/api/me/prices", headers=a,
                      json={"items": [{"product_id": 1, "base_price": -5}]}).status_code == 400
    assert client.put("/api/me/prices", headers=a,
                      json={"items": [{"product_id": 1, "base_price": 0}]}).status_code == 400


def test_optom_threshold_uses_own_optom(client, demo):
    a = hdr(DEMO_A)
    client.put("/api/me/prices", headers=a, json={"items": [{"product_id": 1, "optom_price": 3500}]})
    y = client.post("/api/yukxati", headers=a, json={
        "store_id": 2, "payment_type": "naqd", "items": [{"product_id": 1, "qty": 100}]}).json()
    assert y["items"][0]["price"] == 3500


def test_insufficient_stock_rejects_whole_waybill(client, demo):
    a = hdr(DEMO_A)
    r = client.post("/api/yukxati", headers=a, json={
        "store_id": 2, "payment_type": "naqd",
        "items": [{"product_id": 1, "qty": 100}, {"product_id": 3, "qty": 999}]})
    assert r.status_code == 400
    p1 = client.get("/api/products", headers=OWNER).json()["products"][0]
    assert p1["stock"] == 240  # birinchi mahsulot ham kamaymadi
