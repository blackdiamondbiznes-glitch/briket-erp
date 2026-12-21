"""Xodim kabineti izolyatsiyasi, to'lovni kim qabul qilgani, FIFO qarz taqsimoti."""
from sqlalchemy import select

import models as m
from conftest import DEMO_A, DEMO_B, OWNER, hdr, staff_id_of
from database import SessionLocal


def test_worker_lists_only_own_waybills(client, demo):
    a, b = hdr(DEMO_A), hdr(DEMO_B)
    ra = client.get("/api/yukxati", headers=a).json()
    rb = client.get("/api/yukxati", headers=b).json()
    assert ra["total"] == 18
    assert rb["total"] == 1 and [y["number"] for y in rb["yukxati"]] == ["0141"]
    assert "0141" not in [y["number"] for y in ra["yukxati"]]


def test_other_workers_waybill_by_id_is_403(client, demo):
    a, b = hdr(DEMO_A), hdr(DEMO_B)
    yid = client.get("/api/yukxati", headers=b).json()["yukxati"][0]["id"]
    assert client.get(f"/api/yukxati/{yid}", headers=a).status_code == 403
    assert client.patch(f"/api/yukxati/{yid}", headers=a, json={"note": "x"}).status_code == 403
    assert client.post(f"/api/yukxati/{yid}/send", headers=a).status_code == 403
    assert client.get(f"/api/yukxati/{yid}", headers=b).status_code == 200


def test_other_staff_ids_rejected(client, demo):
    a = hdr(DEMO_A)
    b_id = staff_id_of(client, hdr(DEMO_B))
    assert client.get(f"/api/yukxati?staff_id={b_id}", headers=a).status_code == 403
    assert client.get(f"/api/cabinet?staff_id={b_id}", headers=a).status_code == 403
    assert client.get(f"/api/ulush?staff_id={b_id}", headers=a).status_code == 403


def test_worker_cabinet_shows_name_role_and_own_data(client, demo):
    cab = client.get("/api/cabinet", headers=hdr(DEMO_A)).json()
    assert cab["readonly"] is False
    assert cab["cabinet"]["staff"]["name"] == "Namunaviy sotuvchi A"
    assert cab["cabinet"]["staff"]["role"] == "Sotuvchi"
    assert cab["cabinet"]["yuk_xatlari_count"] == 18
    assert "my_prices" in cab


def test_owner_views_other_cabinet_readonly(client, demo):
    b_id = staff_id_of(client, hdr(DEMO_B))
    r = client.get(f"/api/cabinet?staff_id={b_id}", headers=OWNER).json()
    assert r["readonly"] is True
    assert r["cabinet"]["staff"]["id"] == b_id
    assert client.get("/api/cabinet", headers=OWNER).json()["readonly"] is False


def test_worker_store_list_only_stores_they_worked_on(client, demo):
    b = hdr(DEMO_B)
    names = [s["name"] for s in client.get("/api/stores", headers=b).json()["stores"]]
    assert names == ["Chorsu Do'kon"]
    assert client.get("/api/stores/1", headers=b).status_code == 404


def test_payment_records_accepting_user(client, demo):
    a = hdr(DEMO_A)
    r = client.post("/api/payments", headers=a, json={"store_id": 1, "amount": 100_000, "method": "naqd"})
    assert r.status_code == 200, r.text
    with SessionLocal() as s:
        pay = s.scalars(select(m.Payment).order_by(m.Payment.id.desc())).first()
        user = s.scalar(select(m.AppUser).where(m.AppUser.telegram_id == DEMO_A))
        assert pay.amount == 100_000
        assert pay.user_id == user.id
        assert pay.staff_id == user.staff_id


def test_payment_cannot_exceed_total_debt(client, demo):
    r = client.post("/api/payments", headers=hdr(DEMO_A), json={"store_id": 1, "amount": 2_000_000})
    assert r.status_code == 400


def test_fifo_pays_oldest_open_waybill_first(client, demo):
    r = client.post("/api/payments", headers=OWNER, json={"store_id": 1, "amount": 1_000_000})
    assert r.status_code == 200, r.text
    store = client.get("/api/stores/1", headers=OWNER).json()
    debts = {y["number"]: y["debt"] for y in store["yukxati"]}
    assert debts["0122"] == 0          # eng eski ochiq yuk xati (878 000 qarz) to'liq yopildi
    assert debts["0142"] == 150_000    # qolgan 122 000 keyingisiga o'tdi
    assert store["debt"] == 150_000
