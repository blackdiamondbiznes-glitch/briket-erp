"""Mijozlar katalogi (matnlar + chegirma qoidasi), buyurtma xaritasi va do'kon qo'shish/tahrirlash testlari."""
from conftest import OWNER, SENT, approve_worker
from customer_helpers import verified_customer


def _order(client, **kw):
    payload = {"phone": "+998901112233", "address": "Toshkent, Chilonzor 1", "note": "", "customer_name": "Mijoz",
               "items": [{"product_id": 1, "qty": 2}]}
    payload.update(kw)
    _, h = verified_customer(client)
    return client.post("/api/orders", headers=h, json=payload)


# ------------------------------------------------------------------ katalog matnlari va narx qoidasi
def test_catalog_shows_normal_price_and_bulk_text_by_default(client, demo):
    """Oddiy narx doim ko'rinadi; chegirma o'chiq (standart) bo'lsa katta hajm uchun «Narx kelishiladi»."""
    cat = client.get("/api/catalog").json()
    p = cat["products"][0]
    assert p["base_price"] == 4500            # oddiy narx doim qaytadi
    assert "optom_price" not in p             # eski optom narxi mijozga chiqmaydi
    assert cat["catalog"]["enabled"] is False
    assert p["id"] == 1 and p["stock"] > 0 and p["image"]  # qolgan maydonlar joyida
    assert all("base_price" in x and x["base_price"] > 0 for x in cat["products"])
    pub = client.get("/api/settings/public").json()
    assert pub["catalog_price_text"] == "Narx kelishiladi"
    assert pub["discount_enabled"] == "0" and pub["discount_min_qty"] == "100"


def test_discount_off_never_silently_drops_price(client, demo):
    r = _order(client, items=[{"product_id": 1, "qty": 120}])
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 120 * 4500   # eski optom narxi (3900) qo'llanmaydi
    items = r.json().get("items") or []
    assert all(it["price"] == 4500 for it in items)
    # chegirma o'chiq bo'lsa ham katalogda oddiy narx ko'rinadi
    assert client.get("/api/catalog").json()["products"][0]["base_price"] == 4500


def test_discount_percent_applies_from_min_qty_to_summed_qty(client, demo):
    assert client.patch("/api/settings", headers=OWNER, json={
        "discount_enabled": "1", "discount_min_qty": 50, "discount_type": "percent",
        "discount_value": 10}).status_code == 200
    cat = client.get("/api/catalog").json()
    assert cat["catalog"]["enabled"] is True and cat["catalog"]["min_qty"] == 50
    assert cat["products"][0]["base_price"] == 4500 and "optom_price" not in cat["products"][0]
    # 30 + 30 = 60 dona (ikki qatorda) → chegirma butun miqdorga
    r = _order(client, items=[{"product_id": 1, "qty": 30}, {"product_id": 1, "qty": 30}])
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 60 * 4050
    r2 = _order(client, items=[{"product_id": 1, "qty": 49}])
    assert r2.status_code == 200 and r2.json()["total"] == 49 * 4500


def test_discount_amount_and_settings_validation(client, demo):
    assert client.patch("/api/settings", headers=OWNER, json={"discount_type": "bogus"}).status_code == 400
    assert client.patch("/api/settings", headers=OWNER, json={"discount_min_qty": 0}).status_code == 400
    assert client.patch("/api/settings", headers=OWNER, json={"discount_value": -5}).status_code == 400
    ok = client.patch("/api/settings", headers=OWNER, json={
        "discount_enabled": True, "discount_min_qty": 10, "discount_type": "amount", "discount_value": 500})
    assert ok.status_code == 200, ok.text
    pub = client.get("/api/settings/public").json()
    assert pub["discount_enabled"] == "1" and pub["discount_type"] == "amount" and pub["discount_value"] == "500"
    r = _order(client, items=[{"product_id": 1, "qty": 10}])
    assert r.json()["total"] == 10 * 4000


def test_catalog_texts_are_editable_and_public(client, demo):
    r = client.patch("/api/settings", headers=OWNER, json={
        "catalog_title": "BD Katalog", "catalog_intro": "Yangi briketlar keldi",
        "catalog_price_text": "Narxni so'rang", "catalog_discount_text": "10 donadan chegirma",
        "catalog_footer_text": "Yetkazib berish bepul"})
    assert r.status_code == 200, r.text
    pub = client.get("/api/settings/public").json()
    assert pub["catalog_title"] == "BD Katalog" and pub["catalog_intro"] == "Yangi briketlar keldi"
    assert pub["catalog_price_text"] == "Narxni so'rang"
    assert pub["catalog_discount_text"] == "10 donadan chegirma"
    assert pub["catalog_footer_text"] == "Yetkazib berish bepul"
    # bo'sh matn → standart «Narx kelishiladi»
    client.patch("/api/settings", headers=OWNER, json={"catalog_price_text": ""})
    assert client.get("/api/settings/public").json()["catalog_price_text"] == "Narx kelishiladi"


def test_worker_cannot_change_catalog_settings(client, demo):
    h = approve_worker(client, 700120, "Sozlama")
    assert client.patch("/api/settings", headers=h, json={"catalog_title": "X"}).status_code == 403


# ------------------------------------------------------------------ buyurtma xaritasi
def test_order_map_from_lat_lon_saved_and_sent_to_telegram(client, demo, monkeypatch):
    monkeypatch.setenv("TELEGRAM_STAFF_CHAT_ID", "-100901")
    r = _order(client, lat=41.311081, lon=69.240562)
    assert r.status_code == 200, r.text
    o = r.json()
    assert "openstreetmap.org" in o["map_url"] and o["lat"] == 41.311081 and o["lon"] == 69.240562
    msgs = [p for m, p in SENT if m == "sendMessage" and p.get("chat_id") == "-100901"]
    assert msgs and "Xarita:" in msgs[-1]["text"] and "openstreetmap.org" in msgs[-1]["text"]
    listed = client.get("/api/orders", headers=OWNER).json()["orders"]
    assert next(x for x in listed if x["id"] == o["id"])["map_url"] == o["map_url"]


def test_order_manual_map_url_kept_and_bad_scheme_dropped(client, demo):
    good = _order(client, map_url="https://yandex.uz/maps/?pt=69.24,41.31")
    assert good.status_code == 200 and good.json()["map_url"] == "https://yandex.uz/maps/?pt=69.24,41.31"
    bad = _order(client, map_url="javascript:alert(1)")
    assert bad.status_code == 200 and bad.json()["map_url"] == ""


def test_yuk_xati_from_order_keeps_map_link(client, demo):
    h = approve_worker(client, 700121, "Yetkazuvchi")
    o = _order(client, lat=41.3, lon=69.2).json()
    r = client.post(f"/api/orders/{o['id']}/to-yukxati", headers=h,
                    json={"store_id": None, "payment_type": "naqd", "paid": 0})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["map_url"] == o["map_url"]
    assert "openstreetmap.org" in body["doc_text"]
    # ro'yxatda ham (nakladnoy ko'rinishi uchun) map_url qaytadi
    rows = client.get("/api/yukxati", headers=h).json()["yukxati"]
    assert next(y for y in rows if y["id"] == body["id"])["map_url"] == o["map_url"]


# ------------------------------------------------------------------ do'kon qo'shish / tahrirlash
def test_staff_creates_and_edits_store(client, demo):
    h = approve_worker(client, 700122, "Sotuvchi")
    r = client.post("/api/stores", headers=h, json={
        "name": "Yangi Market", "phone": "+998901234567", "address": "Chilonzor 5"})
    assert r.status_code == 200, r.text
    st = r.json()["store"]
    assert st["name"] == "Yangi Market" and st["phone"] == "+998901234567" and st["id"] > 0
    # savdo formasi ro'yxatida darhol ko'rinadi
    directory = client.get("/api/stores/directory", headers=h).json()["stores"]
    assert any(s["name"] == "Yangi Market" for s in directory)
    # nom takrorlanmaydi (katta-kichik harf farqi hisobga olinmaydi)
    assert client.post("/api/stores", headers=h, json={"name": "yangi market"}).status_code == 400
    assert client.post("/api/stores", headers=h, json={"name": "   "}).status_code == 400
    # hali sotilmagan do'konni xodim tahrirlay oladi
    r2 = client.patch(f"/api/stores/{st['id']}", headers=h, json={
        "phone": "+998999999999", "address": "Yunusobod 1"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["store"]["phone"] == "+998999999999" and r2.json()["store"]["address"] == "Yunusobod 1"


def test_staff_cannot_edit_other_staff_store_but_owner_can(client, demo):
    a = approve_worker(client, 700123, "Xodim A")
    b = approve_worker(client, 700124, "Xodim B")
    yx = client.post("/api/yukxati", headers=a, json={
        "store_id": 2, "payment_type": "naqd", "items": [{"product_id": 1, "qty": 1}]})
    assert yx.status_code == 200, yx.text
    sid = yx.json()["store_id"]
    assert client.patch(f"/api/stores/{sid}", headers=b, json={"phone": "+998900000000"}).status_code == 403
    assert client.patch(f"/api/stores/{sid}", headers=a, json={"address": "Yangi manzil"}).status_code == 200
    ok = client.patch(f"/api/stores/{sid}", headers=OWNER, json={
        "phone": "+998900000000", "name": "Iste'molchi bozori"})
    assert ok.status_code == 200 and ok.json()["store"]["name"] == "Iste'molchi bozori"
    assert client.patch("/api/stores/999999", headers=OWNER, json={"phone": "1"}).status_code == 404


# ------------------------------------------------------------------ eski bazaga ustun qo'shish
def test_ensure_order_columns_adds_missing_columns(tmp_path):
    from sqlalchemy import create_engine, inspect, text
    from schema_fix import ensure_order_columns
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, code INTEGER, customer_name VARCHAR(120), "
                       "phone VARCHAR(40), address VARCHAR(300), note TEXT, total INTEGER, status VARCHAR(30), "
                       "created_at DATETIME, access_token_hash VARCHAR(64))"))
    assert set(ensure_order_columns(eng)) == {"map_url", "lat", "lon"}
    have = {c["name"] for c in inspect(eng).get_columns("orders")}
    assert {"map_url", "lat", "lon"} <= have
    assert ensure_order_columns(eng) == []   # takror chaqirilsa hech narsa qilmaydi
