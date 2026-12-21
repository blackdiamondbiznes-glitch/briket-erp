"""ERP -> Black Diamond ko'chirish testlari.

Manba: sintetik ERP fixture (migration/erp_fixture.py). Nishon: vaqtinchalik SQLite fayl, nomi 'tmp' bilan.
Jonli baza va Briket Savdo jadvallariga tegilmaydi.
"""
import pathlib
import sys
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, func, insert, select
from sqlalchemy.orm import Session

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migration"))

import erp_fixture  # noqa: E402
import migrate_erp_to_yuk as mig  # noqa: E402
import models as m  # noqa: E402

TABLES = {
    "stores": m.Store.__table__,
    "yuk_xatlari": m.YukXati.__table__,
    "yuk_xati_items": m.YukXatiItem.__table__,
    "payments": m.Payment.__table__,
    "legacy_map": m.LegacyMap.__table__,
}


def counts(url):
    eng = create_engine(url)
    try:
        with eng.connect() as c:
            return {k: c.execute(select(func.count()).select_from(t)).scalar() for k, t in TABLES.items()}
    finally:
        eng.dispose()


def zeros():
    return {k: 0 for k in TABLES}


@pytest.fixture
def paths(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_tmp.db'}"
    erp_fixture.build(src)
    eng = create_engine(tgt)
    m.Base.metadata.create_all(eng)
    eng.dispose()
    return src, tgt


# ---------------------------------------------------------------- yordamchi funksiyalar

def test_tashkent_date_crosses_midnight():
    assert mig.tashkent_date(datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)) == date(2026, 12, 16)
    assert mig.tashkent_date(None) is None


def test_waybill_number_parsing():
    assert mig.waybill_number("YX-0150") == 150
    assert mig.waybill_number("YX-LEG-0152") == 152
    assert mig.waybill_number("XX-NONUM") is None


# ---------------------------------------------------------------- himoya (guard)

def test_refuses_target_without_copy_test_tmp_name(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_src.db'}"
    live_like = f"sqlite:///{tmp_path / 'briket_live.db'}"
    erp_fixture.build(src)
    with pytest.raises(SystemExit):
        mig.run(src, live_like, apply=True)


def test_refuses_same_database_and_production(paths, monkeypatch):
    src, tgt = paths
    with pytest.raises(SystemExit):
        mig.run(src, src, apply=True)
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(SystemExit):
        mig.run(src, tgt, apply=True)


def test_erp_fixture_refuses_non_erp_name(tmp_path):
    with pytest.raises(SystemExit):
        erp_fixture.build(f"sqlite:///{tmp_path / 'briket.db'}")


def test_empty_target_is_refused(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_empty.db'}"
    erp_fixture.build(src)
    with pytest.raises(SystemExit):
        mig.run(src, tgt, apply=True)


def test_refuses_source_missing_required_column(tmp_path, paths):
    """customers.name ERP sxemasida tasdiqlanmagan: yo'q bo'lsa skript taxmin qilmasdan to'xtaydi."""
    _, tgt = paths
    src = f"sqlite:///{tmp_path / 'erp_bad.db'}"
    eng = create_engine(src)
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE customers (id INTEGER PRIMARY KEY, phone TEXT, address TEXT, is_active BOOLEAN)")
        c.exec_driver_sql("CREATE TABLE waybills (id INTEGER PRIMARY KEY, waybill_code TEXT, customer_id INTEGER, "
                          "total_amount NUMERIC, paid_amount NUMERIC, debt_amount NUMERIC, due_date DATE, "
                          "created_at TIMESTAMP, note TEXT)")
        c.exec_driver_sql("CREATE TABLE waybill_items (id INTEGER PRIMARY KEY, waybill_id INTEGER, product_id INTEGER, "
                          "product_name TEXT, quantity NUMERIC, price NUMERIC, subtotal NUMERIC)")
        c.exec_driver_sql("CREATE TABLE agent_debt_payments (id INTEGER PRIMARY KEY, customer_id INTEGER, "
                          "amount NUMERIC, notes TEXT, applied_to_waybills BOOLEAN, created_at TIMESTAMP)")
    eng.dispose()
    with pytest.raises(SystemExit) as e:
        mig.run(src, tgt, apply=True)
    assert "ustun yo'q: name" in str(e.value)
    assert counts(tgt) == zeros()


# ---------------------------------------------------------------- asosiy ko'chirish

def test_dry_run_writes_nothing(paths):
    src, tgt = paths
    rep = mig.run(src, tgt, apply=False)
    assert counts(tgt) == zeros()
    assert rep["rolled_back"] is True
    assert rep["inserted"]["stores"] == 4
    assert rep["inserted"]["yuk_xatlari"] == 4


def test_apply_inserts_expected_rows(paths):
    src, tgt = paths
    rep = mig.run(src, tgt, apply=True)
    assert rep["rolled_back"] is False and rep["blocked"] is False
    assert rep["inserted"] == {"stores": 4, "yuk_xatlari": 4, "yuk_xati_items": 5, "payments": 3, "products": 2}
    assert counts(tgt) == {"stores": 4, "yuk_xatlari": 4, "yuk_xati_items": 5, "payments": 3, "legacy_map": 18}
    assert rep["issues"]["no_waybill_number"] == [{"erp_id": 4, "code": "XX-NONUM"}]
    assert rep["issues"]["payment_non_positive"] == [{"erp_id": 4, "amount": -5000}, {"erp_id": 6, "amount": 0}]
    assert rep["issues"]["payment_no_store"] == [{"erp_id": 5, "customer_id": None}]
    # 1 ta qarz toʻlovi ERP payments dagi mos yozuvdan usulini oldi (fixture: cash)
    assert rep["issues"]["method_defaulted"] == 2
    assert rep["issues"]["method_from_erp_payments"] == 1
    assert rep["issues"]["product_not_linked"] == 0
    assert [1, 3] in rep["issues"]["duplicate_phone_groups"]
    assert rep["archived"] == {"payments": 1}


def test_erp_order_payments_are_not_imported(paths):
    """ERP payments dagi 1 qator agent_debt_payments bilan bir xil to'lov — qayta yozilmaydi."""
    src, tgt = paths
    mig.run(src, tgt, apply=True)
    assert counts(tgt)["payments"] == 3  # faqat agent_debt_payments dan


def test_imported_payments_are_not_applied(paths):
    src, tgt = paths
    mig.run(src, tgt, apply=True)
    eng = create_engine(tgt)
    try:
        with eng.connect() as c:
            flags = c.execute(select(m.Payment.__table__.c.applied)).scalars().all()
            methods = c.execute(select(m.Payment.__table__.c.method)).scalars().all()
    finally:
        eng.dispose()
    assert len(flags) == 3 and not any(flags)
    assert methods == ["naqd", "naqd", "naqd"]


def test_second_apply_creates_no_duplicates(paths):
    src, tgt = paths
    mig.run(src, tgt, apply=True)
    before = counts(tgt)
    rep = mig.run(src, tgt, apply=True)
    assert all(v == 0 for v in rep["inserted"].values())
    assert counts(tgt) == before


def test_debt_mismatch_blocks_apply_until_accepted(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_tmp.db'}"
    erp_fixture.build(src, mismatch=True)
    eng = create_engine(tgt)
    m.Base.metadata.create_all(eng)
    eng.dispose()
    assert mig.main(["--source", src, "--target", tgt]) == 0  # dry-run: blokda ham 0
    rep = mig.run(src, tgt, apply=True)
    assert rep["blocked"] is True and rep["rolled_back"] is True
    assert counts(tgt) == zeros()
    assert mig.main(["--source", src, "--target", tgt, "--apply"]) == 2
    rep2 = mig.run(src, tgt, apply=True, accept_debt=True)
    assert rep2["blocked"] is False and rep2["rolled_back"] is False
    assert counts(tgt)["yuk_xatlari"] == 4


def test_existing_rows_are_never_changed(paths):
    src, tgt = paths
    eng = create_engine(tgt)
    with eng.begin() as c:
        c.execute(insert(m.YukXati.__table__).values(
            number=150, date=date(2026, 12, 1), customer_name="Eski", total=999, paid=0,
            payment_type="naqd", note="qo'lda"))
    eng.dispose()
    rep = mig.run(src, tgt, apply=True)
    assert rep["issues"]["number_conflict"] == [{"erp_id": 1, "code": "YX-0150", "number": 150}]
    eng = create_engine(tgt)
    with eng.connect() as c:
        row = c.execute(select(m.YukXati.__table__).where(m.YukXati.__table__.c.number == 150)).mappings().one()
    eng.dispose()
    assert row["total"] == 999 and row["customer_name"] == "Eski" and row["note"] == "qo'lda"
    assert counts(tgt)["yuk_xatlari"] == 4  # eski 150 + 151, 152, 153


def test_product_links_map_and_stock_unchanged(paths):
    src, tgt = paths
    eng = create_engine(tgt)
    with Session(eng) as s:
        p1 = m.Product(name="1 kg", weight="1 kg", weight_kg=1, base_price=4500, optom_price=3900,
                       stock=50, min_stock=0, image="", is_active=True)
        p2 = m.Product(name="2 kg", weight="2 kg", weight_kg=2, base_price=8500, optom_price=7500,
                       stock=20, min_stock=0, image="", is_active=True)
        s.add_all([p1, p2])
        s.commit()
        ids = (p1.id, p2.id)
    eng.dispose()
    rep = mig.run(src, tgt, apply=True, links={"products": {"1": ids[0], "2": ids[1]}})
    assert rep["issues"]["product_not_linked"] == 0
    eng = create_engine(tgt)
    with eng.connect() as c:
        stock = dict(c.execute(select(m.Product.__table__.c.id, m.Product.__table__.c.stock)).all())
        linked = c.execute(select(m.YukXatiItem.__table__.c.product_id)).scalars().all()
    eng.dispose()
    assert stock == {ids[0]: 50, ids[1]: 20}
    assert ids[0] in linked and set(linked) <= {None, ids[0], ids[1]}


def test_legacy_id_does_not_collide_with_erp_id(tmp_path):
    """legacy_id='1' bo'lgan mijoz ERP id=1 bo'lgan mijozni 'existing' deb o'tkazib yubormasligi kerak."""
    src = f"sqlite:///{tmp_path / 'erp_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_tmp.db'}"
    erp_fixture.build(src)
    eng = create_engine(src)
    with eng.begin() as c:
        c.exec_driver_sql("UPDATE customers SET legacy_id = '1' WHERE id = 2")
    eng.dispose()
    eng = create_engine(tgt)
    m.Base.metadata.create_all(eng)
    eng.dispose()
    rep = mig.run(src, tgt, apply=True)
    assert rep["inserted"]["stores"] == 4
    assert "stores_existing" not in rep["skipped"]
    eng = create_engine(tgt)
    with eng.connect() as c:
        names = set(c.execute(select(m.Store.__table__.c.name)).scalars().all())
    eng.dispose()
    assert {"Guliston Market", "Toshkent Savdo"} <= names
