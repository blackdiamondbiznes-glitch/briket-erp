"""Ko'chirilgan do'konlar qarzi ERP yuk xatlari qarziga teng bo'lishi kerak.

Agar ko'chirilgan to'lovlar applied=True bo'lganida, FIFO qarzni ikki marta kamaytirardi. Shu test buni ushlaydi.
"""
import pathlib
import sys

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migration"))

import erp_fixture  # noqa: E402
import migrate_erp_to_yuk as mig  # noqa: E402
import models as m  # noqa: E402
from services import store_ledger  # noqa: E402

# Sintetik fixture yuk xatlari: qarzlar 272000 + 300000 + 150000 (boshqa yuk xatlari to'liq to'langan)
ERP_DEBT = 272000 + 300000 + 150000


def test_imported_store_debt_matches_erp_debt(tmp_path):
    src = f"sqlite:///{tmp_path / 'erp_src.db'}"
    tgt = f"sqlite:///{tmp_path / 'bd_copy_tmp.db'}"
    erp_fixture.build(src)
    eng = create_engine(tgt)
    m.Base.metadata.create_all(eng)
    eng.dispose()
    rep = mig.run(src, tgt, apply=True)
    assert rep["blocked"] is False and rep["rolled_back"] is False

    eng = create_engine(tgt)
    try:
        with Session(eng) as s:
            stores = s.scalars(select(m.Store)).all()
            ledger_debt = sum(store_ledger(s, st, None).debt for st in stores)
            yx_debt = sum(max(y.total - y.paid, 0) for y in s.scalars(select(m.YukXati)).all())
    finally:
        eng.dispose()
    assert yx_debt == ERP_DEBT
    assert ledger_debt == ERP_DEBT
