"""«Barchasini nusxalash»: matn to'liqligi, footer jami, xodim/egasi doirasi, sahifalash."""
from conftest import DEMO_B, OWNER, hdr
from database import SessionLocal
import models as m


def _export(client, headers):
    return client.get("/api/export/stores-text", headers=headers).json()


def test_owner_copy_has_all_stores_and_waybills(client, demo):
    r = _export(client, OWNER)
    t = r["text"]
    assert r["stores"] == 6 and r["yuk_xatlari"] == 19
    assert "Umumiy summa: 30 540 000 so'm" in t
    assert "Jami to'langan summa: 17 790 000 so'm" in t
    assert "Qarz: 12 750 000 so'm" in t
    assert "Klassik briket 1 kg:" in t
    for store in ("Guliston Market", "Chorsu Do'kon", "Yangi Bozor №4",
                  "UzAuto Market", "Olmazor Savdo", "Farg'ona Baza"):
        assert store in t
    assert "Telefon: +998 91 555 44 33" in t
    assert "Yuk xati № 0109" in t and "Yuk xati № 0143" in t


def test_worker_copy_is_own_data_only(client, demo):
    t = _export(client, hdr(DEMO_B))["text"]
    assert "№ 0141" in t
    assert "№ 0143" not in t and "№ 0109" not in t
    assert "Umumiy summa: 410 000 so'm" in t
    assert "Guliston Market" not in t


def test_store_without_sales_says_sotuv_yoq(client, demo):
    with SessionLocal() as s:
        s.add(m.Store(name="Bo'sh do'kon", phone="", address="Test"))
        s.commit()
    assert "Sotuv yo'q" in _export(client, OWNER)["text"]


def test_pagination_drops_nothing(client, demo):
    seen, off = [], 0
    while True:
        page = client.get(f"/api/yukxati?limit=5&offset={off}", headers=OWNER).json()
        seen += [y["number"] for y in page["yukxati"]]
        if not page["has_more"]:
            break
        off += 5
    assert len(seen) == 19 and len(set(seen)) == 19
