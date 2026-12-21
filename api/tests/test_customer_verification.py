"""Mijoz buyurtmalari: Telegram raqamini tasdiqlash (requestContact), spam cheklovi, admin bloklash."""
import time

import pytest
from sqlalchemy import create_engine, inspect, text

from conftest import OWNER, SENT, TOKEN, approve_worker, hdr
from customer_helpers import contact_response, cust_hdr, sign, verified_customer

ORDER = {"phone": "+998900000000", "address": "Toshkent, Chilonzor 5", "note": "", "customer_name": "Ali",
         "items": [{"product_id": 1, "qty": 1}]}


def _order(client, headers=None, **kw):
    body = dict(ORDER)
    body.update(kw)
    return client.post("/api/orders", headers=headers or {}, json=body)


# ------------------------------------------------------------------ initData / me
def test_catalog_is_public_and_has_bot_username(client, demo):
    r = client.get("/api/catalog")
    assert r.status_code == 200
    assert r.json()["customer_bot_username"] == "briket_mijoz_bot"


def test_me_outside_telegram(client, demo):
    r = client.get("/api/mijoz/me")
    assert r.status_code == 200
    assert r.json()["in_telegram"] is False and r.json()["verified"] is False
    bad = client.get("/api/mijoz/me", headers=cust_hdr(800100001, token="1:WRONG"))
    assert bad.status_code == 200 and bad.json()["in_telegram"] is False


def test_me_inside_telegram_unverified_then_verified(client, demo):
    h = cust_hdr(800100002, "Dilnoza")
    me = client.get("/api/mijoz/me", headers=h).json()
    assert me["in_telegram"] is True and me["verified"] is False and me["telegram_id"] == 800100002
    r = client.post("/api/mijoz/verify-contact", headers=h,
                    json={"response": contact_response(800100002, "998 90 555 44 33")})
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["verified"] is True and me["phone"] == "+998905554433" and me["is_blocked"] is False
    assert client.get("/api/mijoz/me", headers=h).json()["phone"] == "+998905554433"


def test_initdata_signed_with_customer_bot_token_accepted(client, demo, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "777777:CUSTOMER-BOT-TEST-TOKEN")
    h = cust_hdr(800100003, token="777777:CUSTOMER-BOT-TEST-TOKEN")
    assert client.get("/api/mijoz/me", headers=h).json()["in_telegram"] is True
    # xodim boti tokeni bilan imzolangan ham qabul qilinadi
    assert client.get("/api/mijoz/me", headers=cust_hdr(800100003)).json()["in_telegram"] is True
    # staff ruxsat qatlami mijoz boti tokenini qabul qilmaydi
    assert client.get("/api/me", headers=h).status_code == 401


def test_expired_initdata_is_not_in_telegram(client, demo):
    from devtools import make_init_data
    old = make_init_data(TOKEN, {"id": 800100004, "first_name": "Eski"}, int(time.time()) - 90000)
    assert client.get("/api/mijoz/me", headers={"X-Telegram-Init-Data": old}).json()["in_telegram"] is False


# ------------------------------------------------------------------ verify-contact
def test_verify_contact_rejects_tampered_signature(client, demo):
    tg_id = 800100005
    resp = contact_response(tg_id)
    tampered = resp.replace("hash=", "hash=0", 1)
    r = client.post("/api/mijoz/verify-contact", headers=cust_hdr(tg_id), json={"response": tampered})
    assert r.status_code == 400
    # imzolangan, lekin keyin o'zgartirilgan kontakt
    forged = contact_response(tg_id, "998901111111")
    forged = forged.replace("1111111", "2222222")
    assert client.post("/api/mijoz/verify-contact", headers=cust_hdr(tg_id),
                       json={"response": forged}).status_code == 400
    assert client.get("/api/mijoz/me", headers=cust_hdr(tg_id)).json()["verified"] is False


def test_verify_contact_rejects_other_users_contact(client, demo):
    resp = contact_response(800100006, contact_user_id=800100007)  # boshqa odamning kontakti
    r = client.post("/api/mijoz/verify-contact", headers=cust_hdr(800100006), json={"response": resp})
    assert r.status_code == 400
    assert "tegishli emas" in r.json()["detail"]
    assert client.get("/api/mijoz/me", headers=cust_hdr(800100006)).json()["verified"] is False


def test_verify_contact_requires_telegram(client, demo):
    r = client.post("/api/mijoz/verify-contact", json={"response": contact_response(800100008)})
    assert r.status_code == 401


def test_verify_contact_rejects_wrong_token_and_expired(client, demo):
    tg_id = 800100009
    wrong = contact_response(tg_id, token="42:OTHER")
    assert client.post("/api/mijoz/verify-contact", headers=cust_hdr(tg_id),
                       json={"response": wrong}).status_code == 400
    old = contact_response(tg_id, auth_date=int(time.time()) - 90000)
    assert client.post("/api/mijoz/verify-contact", headers=cust_hdr(tg_id),
                       json={"response": old}).status_code == 400


def test_verify_contact_unit_normalize_and_mismatch():
    from telegram_auth import InitDataError, normalize_phone, verify_contact_response
    assert normalize_phone("998 90 123-45-67") == "+998901234567"
    assert normalize_phone("+998901234567") == "+998901234567"
    c = verify_contact_response(contact_response(55, "901234567"), 55)
    assert c["phone"] == "+901234567" and c["user_id"] == 55
    with pytest.raises(InitDataError) as e:
        verify_contact_response(contact_response(55, contact_user_id=56), 55)
    assert e.value.reason == "user_mismatch"


def test_dev_without_tokens_allows_unsigned_but_production_does_not(monkeypatch):
    import telegram_auth
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN_STAFF", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    unsigned = "auth_date=%d&user=%%7B%%22id%%22%%3A77%%7D" % int(time.time())
    monkeypatch.setenv("APP_ENV", "development")
    assert telegram_auth.verify_customer_init_data(unsigned)["id"] == 77
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(telegram_auth.InitDataError):
        telegram_auth.verify_customer_init_data(unsigned)


# ------------------------------------------------------------------ buyurtma himoyasi
def test_order_without_initdata_401(client, demo):
    r = _order(client)
    assert r.status_code == 401
    assert r.json()["detail"] == "Buyurtma berish uchun Telegram bot orqali kiring"
    assert _order(client, headers=cust_hdr(800100010, token="9:FAKE")).status_code == 401


def test_order_unverified_telegram_user_403(client, demo):
    r = _order(client, headers=cust_hdr(800100011))
    assert r.status_code == 403
    assert r.json()["detail"] == "Avval Telegram raqamingizni tasdiqlang"


def test_order_uses_server_verified_phone(client, demo):
    tg_id, h = verified_customer(client, phone="998907654321")
    r = _order(client, headers=h, phone="+998900000001")
    assert r.status_code == 200, r.text
    assert r.json()["phone"] == "+998907654321"
    listed = client.get("/api/orders", headers=OWNER).json()["orders"]
    mine = next(o for o in listed if o["id"] == r.json()["id"])
    assert mine["customer_telegram_id"] == tg_id
    assert mine["customer_is_blocked"] is False and mine["customer_verified"] is True
    assert mine["phone"] == "+998907654321"


def test_my_orders_by_telegram_id_on_other_device(client, demo):
    _, h = verified_customer(client)
    oid = _order(client, headers=h).json()["id"]
    # tokenlarsiz, faqat Telegram initData bilan
    r = client.post("/api/orders/my", headers=h, json={"tokens": []})
    assert [o["id"] for o in r.json()["orders"]] == [oid]
    assert client.post("/api/orders/my", json={"tokens": []}).json()["orders"] == []
    _, other = verified_customer(client)
    assert client.post("/api/orders/my", headers=other, json={"tokens": []}).json()["orders"] == []
    # boshqa qurilmadan o'z buyurtmasini bekor qilish
    assert client.post(f"/api/orders/{oid}/cancel", headers=other).status_code == 403
    assert client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 200


def test_rate_limit_third_order_within_5_minutes_429(client, demo):
    _, h = verified_customer(client)
    assert _order(client, headers=h).status_code == 200
    assert _order(client, headers=h).status_code == 200
    r = _order(client, headers=h)
    assert r.status_code == 429
    assert "5 daqiqadan" in r.json()["detail"]
    # boshqa mijozga ta'sir qilmaydi
    _, h2 = verified_customer(client)
    assert _order(client, headers=h2).status_code == 200


def test_rate_limit_five_active_orders_per_day_429(client, demo):
    from datetime import timedelta
    from database import SessionLocal
    import models as m
    tg_id, h = verified_customer(client)
    ids = []
    for i in range(5):
        if i and i % 2 == 0:
            _backdate(ids, minutes=10)
        r = _order(client, headers=h)
        assert r.status_code == 200, r.text
        ids.append(r.json()["id"])
    _backdate(ids, minutes=10)
    r = _order(client, headers=h)
    assert r.status_code == 429
    assert "ko'rib chiqilmagan" in r.json()["detail"]


def _backdate(ids, minutes):
    from datetime import timedelta
    from database import SessionLocal
    import models as m
    from config import utc_now
    with SessionLocal() as s:
        for oid in ids:
            s.get(m.Order, oid).created_at = utc_now() - timedelta(minutes=minutes)
        s.commit()


# ------------------------------------------------------------------ admin bloklash
def test_admin_block_prevents_order_and_unblock_restores(client, demo):
    tg_id, h = verified_customer(client)
    assert _order(client, headers=h).status_code == 200
    lst = client.get("/api/admin/customers", headers=OWNER).json()
    me = next(c for c in lst["customers"] if c["telegram_id"] == tg_id)
    assert me["orders_count"] == 1 and me["is_blocked"] is False and me["phone"].startswith("+998")
    b = client.post(f"/api/admin/customers/{tg_id}/block", headers=OWNER, json={"reason": "soxta"})
    assert b.status_code == 200 and b.json()["is_blocked"] is True and b.json()["blocked_reason"] == "soxta"
    r = _order(client, headers=h)
    assert r.status_code == 403 and r.json()["detail"] == "Sizning hisobingiz buyurtma berish uchun cheklangan"
    assert client.get("/api/mijoz/me", headers=h).json()["is_blocked"] is True
    listed = client.get("/api/orders", headers=OWNER).json()["orders"]
    assert next(o for o in listed if o["customer_telegram_id"] == tg_id)["customer_is_blocked"] is True
    u = client.post(f"/api/admin/customers/{tg_id}/unblock", headers=OWNER)
    assert u.status_code == 200 and u.json()["is_blocked"] is False
    assert _order(client, headers=h).status_code == 200


def test_admin_customers_only_owner(client, demo):
    tg_id, _ = verified_customer(client)
    assert client.get("/api/admin/customers").status_code == 401
    w = approve_worker(client, 700091, "Xodim")
    assert client.get("/api/admin/customers", headers=w).status_code == 403
    assert client.post(f"/api/admin/customers/{tg_id}/block", headers=w, json={}).status_code == 403
    assert client.post("/api/admin/customers/1/block", headers=OWNER, json={}).status_code == 404
    found = client.get(f"/api/admin/customers?q={tg_id}", headers=OWNER).json()["customers"]
    assert [c["telegram_id"] for c in found] == [tg_id]


def test_blocked_customer_stays_blocked_after_reverify(client, demo):
    tg_id, h = verified_customer(client)
    client.post(f"/api/admin/customers/{tg_id}/block", headers=OWNER, json={})
    r = client.post("/api/mijoz/verify-contact", headers=h, json={"response": contact_response(tg_id)})
    assert r.status_code == 200 and r.json()["is_blocked"] is True


# ------------------------------------------------------------------ webhook
def _sent_customer():
    return [p for mth, p in SENT if mth == "sendMessage"]


def test_webhook_start_sends_contact_button(client, demo, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "777777:CUSTOMER-BOT-TEST-TOKEN")
    r = client.post("/api/telegram/mijoz-webhook", json={
        "update_id": 1,
        "message": {"message_id": 1, "chat": {"id": 800200001, "type": "private"},
                    "from": {"id": 800200001, "first_name": "Vali"}, "text": "/start"}})
    assert r.status_code == 200
    msgs = _sent_customer()
    kb = msgs[0]["reply_markup"]["keyboard"][0][0]
    assert kb["text"] == "📱 Raqamni tasdiqlash" and kb["request_contact"] is True
    assert msgs[0]["reply_markup"]["one_time_keyboard"] is True
    assert msgs[1]["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"] == "https://briket.test/mijoz"


def test_webhook_contact_saves_verified_customer(client, demo):
    tg_id = 800200002
    r = client.post("/api/telegram/mijoz-webhook", json={
        "update_id": 2,
        "message": {"message_id": 2, "chat": {"id": tg_id, "type": "private"},
                    "from": {"id": tg_id, "first_name": "Vali", "username": "vali"},
                    "contact": {"phone_number": "998933332211", "first_name": "Vali", "user_id": tg_id}}})
    assert r.status_code == 200
    me = client.get("/api/mijoz/me", headers=cust_hdr(tg_id)).json()
    assert me["verified"] is True and me["phone"] == "+998933332211"
    assert _order(client, headers=cust_hdr(tg_id)).json()["phone"] == "+998933332211"


def test_webhook_foreign_contact_not_saved(client, demo):
    tg_id = 800200003
    client.post("/api/telegram/mijoz-webhook", json={
        "message": {"chat": {"id": tg_id, "type": "private"}, "from": {"id": tg_id, "first_name": "X"},
                    "contact": {"phone_number": "998933332211", "user_id": 12345}}})
    assert client.get("/api/mijoz/me", headers=cust_hdr(tg_id)).json()["verified"] is False
    client.post("/api/telegram/mijoz-webhook", json={
        "message": {"chat": {"id": tg_id, "type": "private"}, "from": {"id": tg_id, "first_name": "X"},
                    "contact": {"phone_number": "998933332211"}}})
    assert client.get("/api/mijoz/me", headers=cust_hdr(tg_id)).json()["verified"] is False


def test_webhook_secret_enforced(client, demo, monkeypatch):
    monkeypatch.setenv("TELEGRAM_MIJOZ_WEBHOOK_SECRET", "s3cret")
    body = {"message": {"chat": {"id": 1, "type": "private"}, "from": {"id": 1}, "text": "/start"}}
    assert client.post("/api/telegram/mijoz-webhook", json=body).status_code == 403
    assert client.post("/api/telegram/mijoz-webhook", json=body,
                       headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"}).status_code == 200


# ------------------------------------------------------------------ sxema migratsiyasi
def test_customer_schema_migration_on_old_db(tmp_path):
    from schema_fix import ensure_customer_schema, ensure_order_columns
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, code INTEGER, customer_name VARCHAR(120), "
                       "phone VARCHAR(40), address VARCHAR(300), note TEXT, total INTEGER, status VARCHAR(30), "
                       "created_at DATETIME, access_token_hash VARCHAR(64))"))
        c.execute(text("INSERT INTO orders (id, code, phone) VALUES (1, 1024, '+998')"))
    ensure_order_columns(eng)
    done = ensure_customer_schema(eng)
    assert "customers" in done and "orders.customer_telegram_id" in done
    insp = inspect(eng)
    cols = {c["name"] for c in insp.get_columns("customers")}
    assert {"telegram_id", "phone", "full_name", "username", "is_blocked", "blocked_reason", "blocked_at",
            "verified_at", "created_at", "updated_at"} <= cols
    assert "customer_telegram_id" in {c["name"] for c in insp.get_columns("orders")}
    assert "ix_orders_customer_telegram_id" in {i["name"] for i in insp.get_indexes("orders")}
    assert ensure_customer_schema(eng) == []
    with eng.begin() as c:
        assert c.execute(text("SELECT phone FROM orders WHERE id=1")).scalar() == "+998"
        c.execute(text("INSERT INTO customers (telegram_id, phone, verified_at) "
                       "VALUES (5000000001, '+998901234567', '2026-12-21')"))
        assert c.execute(text("SELECT is_blocked FROM customers")).scalar() in (0, False)


def test_customer_table_ddl_compiles_for_postgresql():
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable
    import models as m
    ddl = str(CreateTable(m.Customer.__table__).compile(dialect=postgresql.dialect()))
    assert "telegram_id BIGINT" in ddl and "BOOLEAN" in ddl and "PRIMARY KEY (telegram_id)" in ddl
