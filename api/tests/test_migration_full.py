"""Barcha 35 ta haqiqiy Briket ERP jadvali (schema.sql + migrations 004..015) bo'yicha to'liq ko'chirish testlari."""
import json
import pathlib
import re
import sys
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, func, select

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migration"))

import migrate_erp_to_yuk as mig  # noqa: E402
import models as m  # noqa: E402


def _build_full_35_table_erp(url: str) -> None:
    """schema.sql + migrations 004..015 ga mos 35 jadvalli sintetik ERP bazasi."""
    eng = create_engine(url)
    with eng.begin() as c:
        ddl = [
            "CREATE TABLE materials (id INTEGER PRIMARY KEY, name TEXT, unit TEXT, price NUMERIC, initial_stock NUMERIC, is_active BOOLEAN, note TEXT, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE products (id INTEGER PRIMARY KEY, sku TEXT, weight_kg NUMERIC, price NUMERIC, cost_price NUMERIC, description TEXT, image_urls TEXT, is_active BOOLEAN, note TEXT, created_at TIMESTAMP, updated_at TIMESTAMP, yuk_unit_commission INTEGER)",
            "CREATE TABLE recipes (id INTEGER PRIMARY KEY, product_id INTEGER, material_id INTEGER, qty NUMERIC, line_amount NUMERIC)",
            "CREATE TABLE batches (id INTEGER PRIMARY KEY, batch_code TEXT, status TEXT, bags_count NUMERIC, bag_price NUMERIC, bags_cost NUMERIC, estimated_kg NUMERIC, dry_kg NUMERIC, loss_percent NUMERIC, packed_kg NUMERIC, remaining_kg NUMERIC, workers_count INTEGER, press_wage NUMERIC, note TEXT, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE packaging (id INTEGER PRIMARY KEY, batch_id INTEGER, product_id INTEGER, qty NUMERIC, kg NUMERIC, unit_wage NUMERIC, workers_count INTEGER, total_wage NUMERIC, sell_price NUMERIC, note TEXT, packed_at TIMESTAMP, created_at TIMESTAMP)",
            "CREATE TABLE material_movements (id INTEGER PRIMARY KEY, material_id INTEGER, movement_type TEXT, qty NUMERIC, unit_price NUMERIC, total_amount NUMERIC, batch_id INTEGER, note TEXT, moved_at TIMESTAMP, created_at TIMESTAMP)",
            "CREATE TABLE partners (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, address TEXT, type TEXT, parent_id INTEGER, region TEXT, district TEXT, discount_type TEXT, discount_value NUMERIC, credit_limit NUMERIC, telegram_id TEXT, login_pin TEXT, is_active BOOLEAN, note TEXT, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, address TEXT, credit_limit NUMERIC, telegram_id TEXT, note TEXT, is_active BOOLEAN, created_at TIMESTAMP, updated_at TIMESTAMP, agent_id INTEGER, latitude DOUBLE PRECISION, longitude DOUBLE PRECISION, legacy_source TEXT, legacy_id TEXT)",
            "CREATE TABLE agents (id INTEGER PRIMARY KEY, telegram_id BIGINT, telegram_username TEXT, full_name TEXT, email TEXT, role TEXT, access_status TEXT, commission_enabled_on DATE, is_active BOOLEAN, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE agent_access_requests (id INTEGER PRIMARY KEY, telegram_id BIGINT, telegram_username TEXT, full_name TEXT, status TEXT, notify_message_id BIGINT, decided_at TIMESTAMP, decided_by TEXT, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP)",
            "CREATE TABLE orders (id INTEGER PRIMARY KEY, order_code TEXT, partner_id INTEGER, partner_type TEXT, partner_name TEXT, customer_id INTEGER, customer_name TEXT, phone TEXT, dealer_id INTEGER, status TEXT, total_amount NUMERIC, paid_amount NUMERIC, debt_amount NUMERIC, debt_due DATE, source TEXT, note TEXT, admin_note TEXT, ordered_at TIMESTAMP, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, sku TEXT, qty NUMERIC, unit_price NUMERIC, list_price NUMERIC, discount NUMERIC, line_total NUMERIC)",
            "CREATE TABLE shipments (id INTEGER PRIMARY KEY, shipment_code TEXT, from_type TEXT, from_partner_id INTEGER, to_partner_id INTEGER, product_id INTEGER, sku TEXT, qty NUMERIC, unit_price NUMERIC, total_amount NUMERIC, status TEXT, returned_qty NUMERIC, note TEXT, given_at TIMESTAMP, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE reyslar (id INTEGER PRIMARY KEY, reys_code TEXT, status TEXT, note TEXT, idempotency_key TEXT, loaded_at TIMESTAMP, closed_at TIMESTAMP, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "CREATE TABLE reys_items (id INTEGER PRIMARY KEY, reys_id INTEGER, product_id INTEGER, loaded_qty NUMERIC, returned_qty NUMERIC)",
            "CREATE TABLE waybills (id INTEGER PRIMARY KEY, waybill_code TEXT, agent_id INTEGER, customer_id INTEGER, order_id INTEGER, total_amount NUMERIC, paid_amount NUMERIC, debt_amount NUMERIC, commission_amount NUMERIC, due_date DATE, status TEXT, note TEXT, idempotency_key TEXT, stock_posted BOOLEAN, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP, updated_at TIMESTAMP, reys_id INTEGER, sale_date DATE, request_id TEXT, created_by_telegram_id TEXT, created_by_first_name TEXT, created_by_last_name TEXT, created_by_username TEXT)",
            "CREATE TABLE waybill_items (id INTEGER PRIMARY KEY, waybill_id INTEGER, product_id INTEGER, product_name TEXT, quantity NUMERIC, price NUMERIC, subtotal NUMERIC, commission NUMERIC, legacy_source TEXT, legacy_id TEXT)",
            "CREATE TABLE agent_debt_payments (id INTEGER PRIMARY KEY, agent_id INTEGER, customer_id INTEGER, amount NUMERIC, notes TEXT, applied_to_waybills BOOLEAN, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP)",
            "CREATE TABLE agent_debt_allocations (id INTEGER PRIMARY KEY, debt_payment_id INTEGER, waybill_id INTEGER, amount NUMERIC, commission_amount NUMERIC, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP)",
            "CREATE TABLE agent_commission_events (id INTEGER PRIMARY KEY, agent_id INTEGER, customer_id INTEGER, waybill_id INTEGER, debt_payment_id INTEGER, amount NUMERIC, source TEXT, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP)",
            "CREATE TABLE agent_commission_withdrawals (id INTEGER PRIMARY KEY, agent_id INTEGER, amount NUMERIC, notes TEXT, legacy_source TEXT, legacy_id TEXT, created_at TIMESTAMP)",
            "CREATE TABLE payments (id INTEGER PRIMARY KEY, order_id INTEGER, partner_id INTEGER, customer_id INTEGER, amount NUMERIC, method TEXT, note TEXT, paid_at TIMESTAMP, created_at TIMESTAMP, request_id TEXT, reverses_payment_id INTEGER, kind TEXT, created_by_telegram_id TEXT, created_by_first_name TEXT, created_by_last_name TEXT, created_by_username TEXT, legacy_source TEXT)",
            "CREATE TABLE payment_allocations (id INTEGER PRIMARY KEY, payment_id INTEGER, waybill_id INTEGER, amount BIGINT, created_at TIMESTAMP)",
            "CREATE TABLE payment_claims (id INTEGER PRIMARY KEY, waybill_id INTEGER, customer_id INTEGER, amount BIGINT, created_at TIMESTAMP, status TEXT, decided_by TEXT, decided_at TIMESTAMP)",
            "CREATE TABLE store_credits (id INTEGER PRIMARY KEY, customer_id INTEGER, amount BIGINT, payment_id INTEGER, waybill_id INTEGER, note TEXT, created_at TIMESTAMP)",
            "CREATE TABLE debt_reminders (id INTEGER PRIMARY KEY, waybill_id INTEGER, customer_id INTEGER, sent_at TIMESTAMP, kind TEXT, telegram_message_id BIGINT, status TEXT)",
            "CREATE TABLE customer_order_notifications (id INTEGER PRIMARY KEY, order_id INTEGER, telegram_id TEXT, bot_env TEXT, telegram_message_id BIGINT, status TEXT, error_message TEXT, created_at TIMESTAMP, sent_at TIMESTAMP)",
            "CREATE TABLE yuk_allowed_users (telegram_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, username TEXT, full_name TEXT, approved_at TIMESTAMP, approved_by TEXT)",
            "CREATE TABLE yuk_access_requests (telegram_id TEXT PRIMARY KEY, first_name TEXT, last_name TEXT, username TEXT, full_name TEXT, status TEXT, bot_env TEXT, notify_message_id TEXT, notify_refs TEXT, created_at TIMESTAMP, notified_at TIMESTAMP, decided_at TIMESTAMP, decided_by TEXT)",
            "CREATE TABLE yuk_commission_withdrawals (id INTEGER PRIMARY KEY, amount INTEGER, note TEXT, taken_on DATE, created_at TIMESTAMP, created_by_telegram_id TEXT, created_by_username TEXT, created_by_first_name TEXT, created_by_role TEXT)",
            "CREATE TABLE expenses (id INTEGER PRIMARY KEY, category TEXT, amount NUMERIC, payment_method TEXT, batch_id INTEGER, note TEXT, expense_date TIMESTAMP, created_at TIMESTAMP)",
            "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT, description TEXT, updated_at TIMESTAMP)",
            "CREATE TABLE customer_map (id INTEGER PRIMARY KEY, legacy_uuid TEXT, customer_id INTEGER, agent_id INTEGER, legacy_source TEXT, created_at TIMESTAMP)",
            "CREATE TABLE product_map (id INTEGER PRIMARY KEY, legacy_uuid TEXT, product_id INTEGER, agent_id INTEGER, legacy_source TEXT, created_at TIMESTAMP)",
            "CREATE TABLE archived_rows (id INTEGER PRIMARY KEY, batch_key TEXT, source_table TEXT, source_id TEXT, row_data TEXT, archived_at TIMESTAMP)",
        ]
        for stmt in ddl:
            c.exec_driver_sql(stmt)

        ts = "2026-12-18 10:00:00"
        c.exec_driver_sql(f"INSERT INTO materials VALUES (1, 'Komir kukuni', 'kg', 1200, 5000, 1, 'Asosiy', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO products VALUES (10, 'Klassik 1 kg', 1.0, 4500, 3000, 'Briket', NULL, 1, 'izoh', '{ts}', '{ts}', 150)")
        c.exec_driver_sql("INSERT INTO recipes VALUES (1, 10, 1, 0.9, 1080)")
        c.exec_driver_sql(f"INSERT INTO batches VALUES (1, 'B-001', 'active', 100, 1000, 100000, 1000, 950, 5, 600, 350, 4, 50000, 'Partiya 1', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO packaging VALUES (1, 1, 10, 600, 600, 200, 2, 120000, 4500, 'qadoq', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO material_movements VALUES (1, 1, 'in', 1000, 1200, 1200000, 1, 'kirim', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO partners VALUES (1, 'Hamkor Optom', '+998901234567', 'Samarqand', 'dealer', NULL, 'Samarqand', 'Markaz', 'none', 0, 0, NULL, NULL, 1, '', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO agents VALUES (1, 888001, 'agent_ali', 'Ali Agent', NULL, 'Sotuvchi', 'approved', '2026-12-01', 1, NULL, NULL, '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO agents VALUES (2, 888099, 'agent_pend', 'Kutilayotgan Agent', NULL, 'Sotuvchi', 'pending', NULL, 0, NULL, NULL, '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO agent_access_requests VALUES (1, 888002, 'req_agent', 'Agent Sorov', 'pending', 99, NULL, NULL, NULL, NULL, '{ts}')")
        c.exec_driver_sql(f"INSERT INTO yuk_allowed_users VALUES ('888003', 'Vali', 'Karimov', 'valik', 'Vali Karimov', '{ts}', 'owner')")
        c.exec_driver_sql(f"INSERT INTO yuk_access_requests VALUES ('888004', 'Sami', '', 'samik', 'Sami', 'approved', 'prod', '10', NULL, '{ts}', '{ts}', '{ts}', 'owner')")
        c.exec_driver_sql(f"INSERT INTO customers VALUES (1, 'Markaz Market', '+998901112233', 'Toshkent Chorsu', 0, NULL, NULL, 1, '{ts}', '{ts}', 1, 41.3265, 69.2285, NULL, NULL)")
        c.exec_driver_sql(f"INSERT INTO orders VALUES (1, 'ORD-1050', NULL, NULL, NULL, 1, 'Markaz Market', '+998901112233', NULL, 'confirmed', 90000, 40000, 50000, '2026-12-30', 'web', 'tez', 'ok', '{ts}', '{ts}', '{ts}')")
        c.exec_driver_sql("INSERT INTO order_items VALUES (1, 1, 10, 'Klassik 1 kg', 20, 4500, 4500, 0, 90000)")
        c.exec_driver_sql(f"INSERT INTO shipments VALUES (1, 'SH-1', 'warehouse', NULL, 1, 10, 'Klassik 1 kg', 50, 4000, 200000, 'sent', 0, '', '{ts}', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO reyslar VALUES (1, 'R-01', 'closed', 'Samarqand reys', NULL, '{ts}', '{ts}', '{ts}', '{ts}')")
        c.exec_driver_sql("INSERT INTO reys_items VALUES (1, 1, 10, 100, 10)")
        c.exec_driver_sql(f"INSERT INTO waybills VALUES (1, 'YX-0301', 1, 1, 1, 90000, 40000, 50000, 4500, '2026-12-30', 'open', 'izoh', NULL, 1, NULL, NULL, '{ts}', '{ts}', 1, '2026-12-18', NULL, '888003', 'Vali', 'Karimov', 'valik')")
        c.exec_driver_sql("INSERT INTO waybill_items VALUES (1, 1, 10, 'Klassik 1 kg', 20, 4500, 90000, 4500, NULL, NULL)")
        c.exec_driver_sql(f"INSERT INTO agent_debt_payments VALUES (1, 1, 1, 40000, 'naqd', 1, NULL, NULL, '{ts}')")
        c.exec_driver_sql(f"INSERT INTO agent_debt_allocations VALUES (1, 1, 1, 40000, 2000, NULL, NULL, '{ts}')")
        c.exec_driver_sql(f"INSERT INTO agent_commission_events VALUES (1, 1, 1, 1, 1, 2000, 'payment', NULL, NULL, '{ts}')")
        c.exec_driver_sql(f"INSERT INTO agent_commission_withdrawals VALUES (1, 1, 1500, 'agent ulush', NULL, NULL, '{ts}')")
        c.exec_driver_sql(f"INSERT INTO yuk_commission_withdrawals VALUES (1, 3000, 'yuk ulush', '2026-12-19', '{ts}', '888003', 'valik', 'Vali', 'xodim')")
        c.exec_driver_sql(f"INSERT INTO payments VALUES (1, 1, NULL, 1, 40000, 'card', 'Karta tolov', '{ts}', '{ts}', NULL, NULL, 'collection', '888003', 'Vali', 'Karimov', 'valik', NULL)")
        c.exec_driver_sql(f"INSERT INTO payment_allocations VALUES (1, 1, 1, 40000, '{ts}')")
        c.exec_driver_sql(f"INSERT INTO payment_claims VALUES (1, 1, 1, 20000, '{ts}', 'pending', NULL, NULL)")
        c.exec_driver_sql(f"INSERT INTO store_credits VALUES (1, 1, 5000, 1, 1, 'ortiqcha', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO debt_reminders VALUES (1, 1, 1, '{ts}', 'due', 501, 'sent')")
        c.exec_driver_sql(f"INSERT INTO customer_order_notifications VALUES (1, 1, '888003', 'prod', 502, 'sent', NULL, '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO expenses VALUES (1, 'Transport', 120000, 'naqd', 1, 'Benzin', '{ts}', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO settings VALUES ('sack_wage', '1500', 'Qop haqi', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO settings VALUES ('card_number', 'ERP_OLD_CARD', 'Eski karta', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO customer_map VALUES (1, 'uuid-c1', 1, 1, 'mini', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO product_map VALUES (1, 'uuid-p1', 10, 1, 'mini', '{ts}')")
        c.exec_driver_sql(f"INSERT INTO archived_rows VALUES (1, 'b1', 'waybills', '99', '{{}}', '{ts}')")
    eng.dispose()


def test_full_35_table_migration_is_default_and_idempotent(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_35_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_35_tmp.db'}"
    _build_full_35_table_erp(src)

    t_eng = create_engine(tgt)
    m.Base.metadata.create_all(t_eng)
    # Mavjud BD sozlamasi o'zgartirilmasligini tekshirish uchun oldindan yozamiz
    with t_eng.begin() as c:
        c.exec_driver_sql("INSERT INTO settings (key, value) VALUES ('card_number', 'BD_CURRENT_CARD')")
    t_eng.dispose()

    # 1) Sukut bo'yicha dry-run va to'liq ko'chirish (include_extended ko'rsatilmasdan!)
    dry = mig.run(src, tgt)
    assert dry["mode"] == "dry-run"
    assert dry["rolled_back"] is True
    assert dry["inserted"]["products"] == 1
    assert dry["inserted"]["orders"] == 1
    assert dry["archived"]["payments"] == 1
    assert dry["archived"]["reyslar"] == 1

    # Dry-run hech narsa yozmagan
    t_eng = create_engine(tgt)
    with t_eng.connect() as c:
        assert c.execute(select(func.count()).select_from(m.Store.__table__)).scalar() == 0
        assert c.execute(select(func.count()).select_from(m.ErpArchive.__table__)).scalar() == 0
    t_eng.dispose()

    # 2) --apply (sukut bo'yicha to'liq ko'chirish)
    rep = mig.run(src, tgt, apply=True)
    assert rep["rolled_back"] is False and rep["blocked"] is False
    assert rep["not_migrated"] == {}

    # Barcha to'g'ridan-to'g'ri jadvallar ko'chdi
    assert rep["inserted"]["products"] == 1
    assert rep["inserted"]["users"] == 2          # yuk_allowed_users(888003) + approved agent(888001)
    assert rep["inserted"]["access_requests"] == 2 # yuk_access_requests + agent_access_requests
    assert rep["inserted"]["stores"] == 1
    assert rep["inserted"]["orders"] == 1
    assert rep["inserted"]["order_items"] == 1
    assert rep["inserted"]["yuk_xatlari"] == 1
    assert rep["inserted"]["yuk_xati_items"] == 1
    assert rep["inserted"]["payments"] == 1
    assert rep["inserted"]["ulush_withdrawals"] == 2  # yuk + agent
    assert rep["inserted"]["settings"] == 1           # sack_wage qo'shildi, card_number o'zgarmadi
    assert rep["inserted"]["notifications"] == 2      # customer_order_notifications + debt_reminders
    assert rep["inserted"]["raw_materials"] == 1
    assert rep["inserted"]["recipes"] == 1
    assert rep["inserted"]["batches"] == 1
    assert rep["inserted"]["expenses"] == 1

    # Barcha 15 arxiv jadvali + pending agent + recipes xom qatorlari erp_archive ga saqlandi
    expected_archived = {
        "payments", "partners", "shipments", "reyslar", "reys_items",
        "packaging", "material_movements", "payment_allocations", "payment_claims",
        "store_credits", "agent_commission_events", "agent_debt_allocations",
        "customer_map", "product_map", "archived_rows", "agents", "recipes",
    }
    assert expected_archived <= set(rep["archived"].keys())

    # Koordinata, bog'lanishlar va mavjud setting daxlsizligini tekshirish
    t_eng = create_engine(tgt)
    with t_eng.connect() as c:
        st = c.execute(select(m.Store.__table__)).mappings().one()
        assert st["map_url"] == "https://maps.google.com/?q=41.3265,69.2285"

        yx = c.execute(select(m.YukXati.__table__)).mappings().one()
        assert yx["source_order_id"] is not None
        assert yx["staff_id"] is not None and yx["created_by_user_id"] is not None

        pay = c.execute(select(m.Payment.__table__)).mappings().one()
        assert pay["applied"] is False
        assert pay["staff_id"] is not None and pay["user_id"] is not None

        card = c.execute(
            select(m.Setting.__table__.c.value).where(m.Setting.__table__.c.key == "card_number")
        ).scalar_one()
        assert card == "BD_CURRENT_CARD"

        rec = c.execute(select(m.Recipe.__table__)).mappings().one()
        assert "Komir kukuni" in rec["composition"]

        arch_pay = c.execute(
            select(m.ErpArchive.__table__.c.payload).where(m.ErpArchive.__table__.c.source_table == "erp.payments")
        ).scalar_one()
        assert json.loads(arch_pay)["method"] == "card"
    t_eng.dispose()

    # 3) Takroriy --apply: 0 ta yangi qator, 0 ta yangi arxiv
    rep2 = mig.run(src, tgt, apply=True)
    assert all(v == 0 for v in rep2["inserted"].values())
    assert rep2["archived"] == {}


def test_migration_script_has_no_destructive_sql():
    src_code = (ROOT / "migration" / "migrate_erp_to_yuk.py").read_text(encoding="utf-8")
    assert not re.search(r"\b(DELETE\s+FROM|DROP\s+TABLE|UPDATE\s+\w+\s+SET)\b", src_code, re.IGNORECASE)
    assert ".delete(" not in src_code and ".update(" not in src_code

def test_core_only_mode_and_source_is_untouched(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_35_src2.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_core_tmp.db'}"
    _build_full_35_table_erp(src)

    s_eng = create_engine(src)
    with s_eng.connect() as c:
        before_waybills = c.exec_driver_sql("SELECT COUNT(*) FROM waybills").scalar_one()
        before_payments = c.exec_driver_sql("SELECT COUNT(*) FROM payments").scalar_one()
    s_eng.dispose()

    t_eng = create_engine(tgt)
    m.Base.metadata.create_all(t_eng)
    t_eng.dispose()

    rc = mig.main(["--source", src, "--target", tgt, "--apply", "--core-only"])
    assert rc == 0

    t_eng = create_engine(tgt)
    with t_eng.connect() as c:
        assert c.execute(select(func.count()).select_from(m.Store.__table__)).scalar() == 1
        assert c.execute(select(func.count()).select_from(m.YukXati.__table__)).scalar() == 1
        assert c.execute(select(func.count()).select_from(m.Order.__table__)).scalar() == 0
        assert c.execute(select(func.count()).select_from(m.ErpArchive.__table__)).scalar() == 0
    t_eng.dispose()

    s_eng = create_engine(src)
    with s_eng.connect() as c:
        assert c.exec_driver_sql("SELECT COUNT(*) FROM waybills").scalar_one() == before_waybills
        assert c.exec_driver_sql("SELECT COUNT(*) FROM payments").scalar_one() == before_payments
    s_eng.dispose()
