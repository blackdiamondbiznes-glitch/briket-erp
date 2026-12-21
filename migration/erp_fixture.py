"""Sintetik ERP nusxasi (sinov uchun). HAQIQIY ERP MA'LUMOTI EMAS.

Ustun nomlari: migrations 004 (waybills, waybill_items, agent_debt_payments, customers qo'shimchalari),
007 (waybills.sale_date; payments.kind, reverses_payment_id) va schema.sql (customers, payments) asosida.
customers.name / phone / address ERP sxemasida TASDIQLANMAGAN: fixture ularni sinov uchun qo'yadi.

Ishlatish:  python erp_fixture.py --url sqlite:///.../erp_src.db [--mismatch]
Xavfsizlik: manba nomi 'erp', 'test' yoki 'tmp' bo'lishi shart. Faqat shu jadvallar qayta yaratiladi.
"""
import argparse
import os
import sys
from datetime import date, datetime, timezone

from sqlalchemy import (BigInteger, Boolean, Column, Date, DateTime, Integer, MetaData, Numeric, Table, Text,
                        create_engine, insert)
from sqlalchemy.engine import make_url

meta = MetaData()
customers = Table(
    "customers", meta,
    Column("id", Integer, primary_key=True), Column("name", Text, nullable=False), Column("phone", Text),
    Column("address", Text), Column("is_active", Boolean), Column("telegram_id", Text), Column("legacy_id", Text),
)
products = Table(
    "products", meta,
    Column("id", Integer, primary_key=True), Column("sku", Text, nullable=False), Column("weight_kg", Numeric),
)
waybills = Table(
    "waybills", meta,
    Column("id", BigInteger, primary_key=True), Column("waybill_code", Text, nullable=False),
    Column("customer_id", Integer), Column("total_amount", Numeric), Column("paid_amount", Numeric),
    Column("debt_amount", Numeric), Column("due_date", Date), Column("sale_date", Date),
    Column("created_at", DateTime(timezone=True)), Column("note", Text), Column("status", Text),
    Column("legacy_id", Text),
)
waybill_items = Table(
    "waybill_items", meta,
    Column("id", Integer, primary_key=True), Column("waybill_id", BigInteger), Column("product_id", Integer),
    Column("product_name", Text, nullable=False), Column("quantity", Numeric), Column("price", Numeric),
    Column("subtotal", Numeric),
)
agent_debt_payments = Table(
    "agent_debt_payments", meta,
    Column("id", Integer, primary_key=True), Column("agent_id", Integer), Column("customer_id", Integer),
    Column("amount", Numeric), Column("notes", Text), Column("applied_to_waybills", Boolean),
    Column("legacy_source", Text), Column("legacy_id", Text), Column("created_at", DateTime(timezone=True)),
)
# ERP payments (order/partner/yuk to'lovlari): migratsiya bu jadvalni ko'chirmaydi, faqat sanaydi.
payments = Table(
    "payments", meta,
    Column("id", Integer, primary_key=True), Column("customer_id", Integer), Column("amount", Numeric),
    Column("method", Text), Column("note", Text), Column("paid_at", DateTime(timezone=True)),
    Column("kind", Text), Column("reverses_payment_id", Integer),
)


def _name(url: str) -> str:
    u = make_url(url)
    n = os.path.basename(u.database or "") if u.drivername.startswith("sqlite") else (u.database or "")
    return n.lower()


def _ts(y, mo, d, h=0):
    return datetime(y, mo, d, h, tzinfo=timezone.utc)


def build(url: str, mismatch: bool = False) -> None:
    words = set(_name(url).replace(".", "_").replace("-", "_").split("_"))
    if not (words & {"erp", "test", "tmp"}):
        raise SystemExit("REFUSED: manba nomi 'erp', 'test' yoki 'tmp' bo'lishi shart")
    eng = create_engine(url)
    meta.drop_all(eng)
    meta.create_all(eng)
    with eng.begin() as c:
        c.execute(insert(customers), [
            dict(id=1, name="Guliston Market", phone="+998901112233", address="Guliston, Markaziy ko'cha 1",
                 is_active=True, telegram_id=None, legacy_id=None),
            dict(id=2, name="Toshkent Savdo", phone="+998901112244", address="Toshkent, Chilonzor",
                 is_active=True, telegram_id=None, legacy_id=None),
            dict(id=3, name="Dublikat Market", phone="+998901112233", address="Guliston 2",
                 is_active=True, telegram_id=None, legacy_id=None),
            dict(id=4, name="Faol emas", phone=None, address=None, is_active=False, telegram_id=None,
                 legacy_id=None),
        ])
        c.execute(insert(products), [
            dict(id=1, sku="1kg Starter", weight_kg=1),
            dict(id=2, sku="2kg Starter", weight_kg=2),
        ])
        c.execute(insert(waybills), [
            dict(id=1, waybill_code="YX-0150", customer_id=1, total_amount=672000, paid_amount=400000,
                 debt_amount=272000, due_date=date(2026, 12, 25), sale_date=date(2026, 12, 15),
                 created_at=_ts(2026, 12, 15, 8), note="Birinchi", status="open", legacy_id=None),
            dict(id=2, waybill_code="YX-0151", customer_id=2, total_amount=4250000, paid_amount=4250000,
                 debt_amount=0, due_date=None, sale_date=date(2026, 12, 16),
                 created_at=_ts(2026, 12, 16, 6), note=None, status="open", legacy_id=None),
            dict(id=3, waybill_code="YX-LEG-0152", customer_id=1, total_amount=300000, paid_amount=0,
                 debt_amount=300000, due_date=None, sale_date=None, created_at=_ts(2026, 12, 10, 5),
                 note=None, status="open", legacy_id=None),
            dict(id=4, waybill_code="XX-NONUM", customer_id=2, total_amount=100000, paid_amount=100000,
                 debt_amount=0, due_date=None, sale_date=date(2026, 12, 16),
                 created_at=_ts(2026, 12, 16, 7), note=None, status="open", legacy_id=None),
            dict(id=5, waybill_code="YX-0153", customer_id=2, total_amount=200000, paid_amount=50000,
                 debt_amount=(100000 if mismatch else 150000), due_date=date(2026, 12, 30),
                 sale_date=date(2026, 12, 17), created_at=_ts(2026, 12, 17, 6), note=None, status="open",
                 legacy_id=None),
        ])
        c.execute(insert(waybill_items), [
            dict(id=1, waybill_id=1, product_id=1, product_name="1kg Starter", quantity=100, price=4500, subtotal=450000),
            dict(id=2, waybill_id=1, product_id=2, product_name="2kg Starter", quantity=111, price=2000, subtotal=222000),
            dict(id=3, waybill_id=2, product_id=None, product_name="Aralash", quantity=1, price=4250000, subtotal=4250000),
            dict(id=4, waybill_id=3, product_id=1, product_name="1kg Starter", quantity=60, price=5000, subtotal=300000),
            dict(id=5, waybill_id=4, product_id=2, product_name="2kg Starter", quantity=10, price=10000, subtotal=100000),
            dict(id=6, waybill_id=5, product_id=2, product_name="2kg Starter", quantity=50, price=4000, subtotal=200000),
        ])
        c.execute(insert(agent_debt_payments), [
            dict(id=1, agent_id=None, customer_id=1, amount=400000, notes="Naqd to'lov", applied_to_waybills=True,
                 legacy_source="briket-mini-app", legacy_id="ADP-1", created_at=_ts(2026, 12, 15, 9)),
            dict(id=2, agent_id=None, customer_id=2, amount=50000, notes="Karta", applied_to_waybills=True,
                 legacy_source=None, legacy_id=None, created_at=_ts(2026, 12, 16, 7)),
            dict(id=3, agent_id=None, customer_id=2, amount=10000, notes=None, applied_to_waybills=False,
                 legacy_source="briket-mini-app", legacy_id="ADP-3", created_at=_ts(2026, 12, 17, 7)),
            dict(id=4, agent_id=None, customer_id=1, amount=-5000, notes="Qaytarish", applied_to_waybills=True,
                 legacy_source=None, legacy_id=None, created_at=_ts(2026, 12, 18, 7)),
            dict(id=5, agent_id=None, customer_id=None, amount=7000, notes="Mijozsiz", applied_to_waybills=True,
                 legacy_source=None, legacy_id=None, created_at=_ts(2026, 12, 18, 8)),
            dict(id=6, agent_id=None, customer_id=1, amount=0, notes=None, applied_to_waybills=True,
                 legacy_source=None, legacy_id=None, created_at=_ts(2026, 12, 18, 9)),
        ])
        c.execute(insert(payments), [
            dict(id=1, customer_id=1, amount=400000, method="cash", note="ERP to'lov (order)",
                 paid_at=_ts(2026, 12, 15, 9), kind="collection", reverses_payment_id=None),
        ])
    eng.dispose()


if __name__ == "__main__":
    import argparse as _ap
    ap = _ap.ArgumentParser(description="Sintetik ERP nusxasini yaratish (sinov)")
    ap.add_argument("--url", required=True)
    ap.add_argument("--mismatch", action="store_true", help="qarz farqli holat (bloklash sinovi)")
    a = ap.parse_args()
    build(a.url, mismatch=a.mismatch)
    print("erp fixture ready")
    sys.exit(0)
