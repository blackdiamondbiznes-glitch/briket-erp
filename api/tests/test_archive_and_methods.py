"""ERP arxivi (faqat egasi), ERP payments ni tarixiy to'lov sifatida ko'chirish, to'lov usuli va xomashyo qoldig'i."""
import json
import pathlib
import sys

from sqlalchemy import create_engine, select

from conftest import OWNER, approve_worker  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migration"))

import migrate_erp_to_yuk as mig  # noqa: E402
import models as m  # noqa: E402
from test_migration_full import _build_full_35_table_erp  # noqa: E402


def _migrate_full(tmp_path, extra_sql=()):
    src = f"sqlite:///{tmp_path / 'erp_35_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_arch_tmp.db'}"
    _build_full_35_table_erp(src)
    s = create_engine(src)
    with s.begin() as c:
        for q in extra_sql:
            c.exec_driver_sql(q)
    s.dispose()
    t = create_engine(tgt)
    m.Base.metadata.create_all(t)
    t.dispose()
    rep = mig.run(src, tgt, apply=True)
    return tgt, rep


def test_card_method_preserved_and_no_duplicate_payment(tmp_path):
    # fixture: agent_debt_payments #1 (40000) == payments #1 (card), payment_allocations bilan bog'langan
    tgt, rep = _migrate_full(tmp_path)
    t = create_engine(tgt)
    with t.connect() as c:
        pays = c.execute(select(m.Payment.__table__)).mappings().all()
    t.dispose()
    assert len(pays) == 1                      # ikki marta yozilmagan
    assert pays[0]["method"] == "karta"        # ERP payments.method = card saqlandi
    assert pays[0]["applied"] is False or pays[0]["applied"] == 0
    assert rep["skipped"].get("erp_payments_same_as_debt_payment") == 1


def test_unmatched_erp_payment_becomes_history_and_partner_payment_archive_only(tmp_path):
    ts = "2026-12-19 10:00:00"
    tgt, rep = _migrate_full(tmp_path, extra_sql=(
        f"INSERT INTO payments VALUES (2, NULL, NULL, 1, 15000, 'cash', 'Keyingi qarz tolovi', '{ts}', '{ts}', NULL, NULL, 'collection', NULL, NULL, NULL, NULL, NULL)",
        f"INSERT INTO payments VALUES (3, NULL, 1, NULL, 70000, 'card', 'Diler tolovi', '{ts}', '{ts}', NULL, NULL, 'collection', NULL, NULL, NULL, NULL, NULL)",
    ))
    t = create_engine(tgt)
    with t.connect() as c:
        pays = c.execute(select(m.Payment.__table__).order_by(m.Payment.__table__.c.id)).mappings().all()
        arch = c.execute(select(m.ErpArchive.__table__.c.source_key).where(
            m.ErpArchive.__table__.c.source_table == "erp.payments")).scalars().all()
    t.dispose()
    assert [(p["amount"], p["method"]) for p in pays] == [(40000, "karta"), (15000, "naqd")]
    assert all(not p["applied"] for p in pays)
    assert rep["inserted"].get("erp_payments_history") == 1
    assert rep["skipped"].get("erp_payments_no_store_archive_only") == 1
    assert len(arch) == 3                      # barcha ERP to'lovlari arxivda ham saqlangan
    # takroriy ishga tushirish dublikat yaratmaydi
    src = f"sqlite:///{tmp_path / 'erp_35_src.db'}"
    rep2 = mig.run(src, tgt, apply=True)
    assert all(v == 0 for v in rep2["inserted"].values())


def test_raw_material_balance_includes_movements(tmp_path):
    ts = "2026-12-18 10:00:00"
    # fixture: materials initial 5000, movement in 1000 -> chiqim 300 qo'shamiz => 5700
    tgt, _ = _migrate_full(tmp_path, extra_sql=(
        f"INSERT INTO material_movements VALUES (2, 1, 'out', 300, 0, 0, 1, 'sarf', '{ts}', '{ts}')",
    ))
    t = create_engine(tgt)
    with t.connect() as c:
        qty = c.execute(select(m.RawMaterial.__table__.c.qty)).scalar_one()
    t.dispose()
    assert qty == 5700


def test_erp_archive_owner_only(client, demo, tmp_path):
    tgt, _ = _migrate_full(tmp_path)
    # arxivni test bazasiga ko'chiramiz (faqat o'qish testi uchun)
    from database import SessionLocal
    src_e = create_engine(tgt)
    with src_e.connect() as c, SessionLocal() as db:
        for r in c.execute(select(m.ErpArchive.__table__)).mappings():
            db.add(m.ErpArchive(source_table=r["source_table"], source_key=r["source_key"], payload=r["payload"]))
        db.commit()
    src_e.dispose()

    r = client.get("/api/owner/erp-archive/tables", headers=OWNER)
    assert r.status_code == 200
    names = {t["table"] for t in r.json()["tables"]}
    assert {"erp.payments", "erp.packaging", "erp.material_movements", "erp.reyslar"} <= names

    r = client.get("/api/owner/erp-archive", params={"table": "erp.packaging"}, headers=OWNER)
    assert r.status_code == 200 and r.json()["total"] == 1
    assert r.json()["rows"][0]["payload"]["qty"] == 600

    worker = approve_worker(client, 900000777, "Xodim")
    assert client.get("/api/owner/erp-archive/tables", headers=worker).status_code == 403
    assert client.get("/api/owner/erp-archive", params={"table": "erp.payments"}, headers=worker).status_code == 403
    assert client.get("/api/owner/erp-archive/tables").status_code in (401, 403)
    assert client.get("/api/owner/erp-archive", params={"table": "erp.payments"}).status_code in (401, 403)
