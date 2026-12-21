"""Tuzatilgan kamchiliklar uchun qo'shimcha testlar:
- PATCH /api/settings/card faqat egasi uchun va NameError yo'q;
- Xodim boshqa xodimning do'koniga to'lov yozolmaydi; umumiy do'konda to'lovlar izolyatsiyasi;
- Kengaytirilgan ERP migratsiyasi: products, yuk_allowed_users, yuk_access_requests, yuk_commission_withdrawals.
"""
import pathlib
import sys
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, func, select

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migration"))

import migrate_erp_to_yuk as mig  # noqa: E402
import models as m  # noqa: E402
from conftest import DEMO_A, DEMO_B, OWNER, hdr


# ------------------------------------------------------------------ 1. To'lov kartasi ruxsati
def test_settings_card_requires_owner_and_persists(client, demo):
    payload = {"card_type": "Uzcard", "card_number": "8600 1111 2222 3333", "card_holder": "EGASI NOMI"}
    assert client.patch("/api/settings/card", json=payload).status_code == 401
    assert client.patch("/api/settings/card", headers=hdr(DEMO_A), json=payload).status_code == 403

    r = client.patch("/api/settings/card", headers=OWNER, json=payload)
    assert r.status_code == 200, r.text
    assert r.json()["card_number"] == "8600 1111 2222 3333"
    pub = client.get("/api/settings/public").json()
    assert pub["card_number"] == "8600 1111 2222 3333"
    assert pub["card_holder"] == "EGASI NOMI"


# ------------------------------------------------------------------ 2. Xodimlararo to'lov izolyatsiyasi
def test_worker_cannot_record_payment_on_other_workers_store(client, demo):
    # DEMO_B faqat 2-do'konda (Chorsu) yuk xatiga ega; 1-do'kon faqat DEMO_A niki.
    r = client.post("/api/payments", headers=hdr(DEMO_B), json={"store_id": 1, "amount": 10_000, "method": "naqd"})
    assert r.status_code == 403


def test_shared_store_payments_stay_isolated_per_worker(client, demo):
    a, b = hdr(DEMO_A), hdr(DEMO_B)
    # 2-do'konda (Chorsu) ikkala xodimda ham yuk xati bor.
    # DEMO_B uchun 2-do'konda qarzli yangi yuk xati yaratamiz.
    r_yx = client.post("/api/yukxati", headers=b, json={
        "store_id": 2, "items": [{"product_id": 1, "qty": 10}], "paid": 0,
    })
    assert r_yx.status_code == 200, r_yx.text
    b_yx_total = r_yx.json()["total"]

    a_before = client.get("/api/stores/2", headers=a).json()["debt"]
    b_before = client.get("/api/stores/2", headers=b).json()["debt"]
    assert b_before >= b_yx_total

    # DEMO_B o'z qarzidan oshiq (masalan DEMO_A qarzini qo'shib) to'lov yozolmaydi
    r_over = client.post("/api/payments", headers=b, json={"store_id": 2, "amount": b_before + 1000})
    assert r_over.status_code == 400

    # DEMO_B o'z qarzining bir qismini to'laydi — DEMO_A qarzi o'zgarmasligi kerak
    r_pay = client.post("/api/payments", headers=b, json={"store_id": 2, "amount": b_yx_total})
    assert r_pay.status_code == 200, r_pay.text

    a_after = client.get("/api/stores/2", headers=a).json()["debt"]
    b_after = client.get("/api/stores/2", headers=b).json()["debt"]
    assert a_after == a_before
    assert b_after == b_before - b_yx_total


# ------------------------------------------------------------------ 3. Kengaytirilgan ERP migratsiyasi
def test_extended_erp_migration_products_users_requests_ulush(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_full_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_full_tmp.db'}"

    s_eng = create_engine(src)
    with s_eng.begin() as c:
        c.exec_driver_sql(
            "CREATE TABLE products (id INTEGER PRIMARY KEY, sku TEXT, weight_kg NUMERIC, price NUMERIC, "
            "cost_price NUMERIC, description TEXT, is_active BOOLEAN)"
        )
        c.exec_driver_sql(
            "CREATE TABLE yuk_allowed_users (telegram_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, "
            "username TEXT, full_name TEXT)"
        )
        c.exec_driver_sql(
            "CREATE TABLE yuk_access_requests (telegram_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, "
            "username TEXT, full_name TEXT, status TEXT, notified_at TIMESTAMP)"
        )
        c.exec_driver_sql(
            "CREATE TABLE yuk_commission_withdrawals (id INTEGER PRIMARY KEY, amount INTEGER, note TEXT, "
            "taken_on DATE, created_at TIMESTAMP, created_by_telegram_id TEXT)"
        )
        c.exec_driver_sql(
            "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, address TEXT, is_active BOOLEAN)"
        )
        c.exec_driver_sql(
            "CREATE TABLE waybills (id INTEGER PRIMARY KEY, waybill_code TEXT, customer_id INTEGER, "
            "total_amount NUMERIC, paid_amount NUMERIC, debt_amount NUMERIC, due_date DATE, "
            "created_at TIMESTAMP, note TEXT, created_by_telegram_id TEXT)"
        )
        c.exec_driver_sql(
            "CREATE TABLE waybill_items (id INTEGER PRIMARY KEY, waybill_id INTEGER, product_id INTEGER, "
            "product_name TEXT, quantity NUMERIC, price NUMERIC, subtotal NUMERIC)"
        )
        c.exec_driver_sql(
            "CREATE TABLE agent_debt_payments (id INTEGER PRIMARY KEY, customer_id INTEGER, "
            "amount NUMERIC, notes TEXT, applied_to_waybills BOOLEAN, created_at TIMESTAMP)"
        )
        c.exec_driver_sql(
            "INSERT INTO products VALUES (10, 'Klassik 1 kg', 1.0, 4500, 3000, 'Briket', 1)"
        )
        c.exec_driver_sql(
            "INSERT INTO yuk_allowed_users VALUES ('555001', 'Ali', 'Valiyev', 'aliv', 'Ali Valiyev')"
        )
        c.exec_driver_sql(
            "INSERT INTO yuk_allowed_users VALUES ('bad_id', 'Xato', '', '', 'Xato')"
        )
        c.exec_driver_sql(
            "INSERT INTO yuk_access_requests VALUES ('555002', 'Vali', '', 'vali', 'Vali', 'pending', NULL)"
        )
        c.exec_driver_sql(
            "INSERT INTO customers VALUES (1, 'Sinov Market', '+998901112233', 'Toshkent', 1)"
        )
        c.exec_driver_sql(
            "INSERT INTO waybills VALUES (1, 'YX-0200', 1, 90000, 40000, 50000, '2026-12-30', "
            "'2026-12-18 10:00:00', 'izoh', '555001')"
        )
        c.exec_driver_sql(
            "INSERT INTO waybill_items VALUES (1, 1, 10, 'Klassik 1 kg', 20, 4500, 90000)"
        )
        c.exec_driver_sql(
            "INSERT INTO agent_debt_payments VALUES (1, 1, 40000, 'naqd', 1, '2026-12-18 12:00:00')"
        )
        c.exec_driver_sql(
            "INSERT INTO yuk_commission_withdrawals VALUES (1, 5000, 'avans', '2026-12-19', "
            "'2026-12-19 10:00:00', '555001')"
        )
    s_eng.dispose()

    t_eng = create_engine(tgt)
    m.Base.metadata.create_all(t_eng)
    t_eng.dispose()

    # Dry-run writes nothing
    dry = mig.run(src, tgt, apply=False, include_extended=True)
    assert dry["rolled_back"] is True
    assert dry["inserted"]["products"] == 1
    assert dry["inserted"]["users"] == 1
    assert dry["inserted"]["access_requests"] == 1
    assert dry["inserted"]["ulush_withdrawals"] == 1

    # Apply
    rep = mig.run(src, tgt, apply=True, include_extended=True)
    assert rep["rolled_back"] is False
    assert rep["inserted"]["products"] == 1
    assert rep["inserted"]["users"] == 1
    assert rep["inserted"]["access_requests"] == 1
    assert rep["inserted"]["ulush_withdrawals"] == 1
    assert rep["issues"]["product_not_linked"] == 0
    assert len(rep["issues"]["invalid_telegram_id"]) == 1

    # Verify waybill linked to migrated staff/user
    t_eng = create_engine(tgt)
    with t_eng.connect() as c:
        yx = c.execute(select(m.YukXati.__table__)).mappings().one()
        assert yx["staff_id"] is not None and yx["created_by_user_id"] is not None
        assert c.execute(select(func.count()).select_from(m.UlushWithdrawal.__table__)).scalar() == 1
    t_eng.dispose()

    # Rerun creates 0 duplicates
    rep2 = mig.run(src, tgt, apply=True, include_extended=True)
    assert all(v == 0 for v in rep2["inserted"].values())
