"""Yuk xati ilovasi (/yuk) — tasdiqlangan xodimlar.

Har bir endpoint: ruxsat (require_access) + ma'lumot doirasi (staff_scope). Xodim faqat o'z
yuk xatlari, do'konlari, qarzlari, ulushi va narxlarini ko'radi. Boshqa xodim ID si bilan
so'rov 403 qaytaradi. Xodim yuborgan staff_id hech qachon ishonchli deb olinmaydi.
"""
from datetime import date as DateT

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import models as m
import tg
from auth import (DENY_TEXT, Access, can_edit_yuk, get_access, get_identity, require_access,
                  resolve_access, staff_scope)
from config import tashkent_today
from database import get_db
from services import (access_request_dict, cabinet_payload, create_yukxati, get_setting, list_yukxati,
                      my_price_rows, notifications_payload, order_dict, patch_yukxati, price_for,
                      record_payment, reminder_text, reminders_payload, request_access, set_my_prices,
                      staff_dict, staff_names, store_brief, store_detail_payload, store_ledger,
                      stores_payload, threshold, ulush_payload, user_names, yx_dict, yx_money, export_text)
from texts import ad_text, all_ad_text

router = APIRouter(prefix="/api")


def yx_view(db: Session, yx: m.YukXati) -> dict:
    paid, debt = yx_money(db, [yx])[yx.id]
    return yx_dict(yx, paid, debt, user_names(db), staff_names(db))


def _visible_yx(db: Session, access: Access, yid: int) -> m.YukXati:
    yx = db.get(m.YukXati, yid)
    if not yx:
        raise HTTPException(404, "Yuk xati topilmadi")
    if not can_edit_yuk(access, yx):
        raise HTTPException(403, detail={"message": "Boshqa xodimning yuk xatiga ruxsat yo'q.",
                                         "reason": "other_staff"})
    return yx


# ------------------------------------------------------------------ kirish holati
@router.get("/me")
def me(access: Access = Depends(get_access)):
    pending = access.last_request if access.state == "pending" else None
    return {
        "telegram_id": access.identity.telegram_id,
        "name": access.identity.full_name,
        "username": access.identity.username,
        "state": access.state,
        "approved": access.approved,
        "is_owner": access.is_owner,
        "role": "Egasi" if access.is_owner else (access.staff.role if access.staff else None),
        "staff": staff_dict(access.staff) if access.approved and access.staff else None,
        "request": access_request_dict(pending) if pending else None,
        "message": None if access.approved else DENY_TEXT.get(access.state),
    }


@router.post("/access-requests")
def create_access_request(identity=Depends(get_identity), db: Session = Depends(get_db)):
    access = resolve_access(db, identity)
    if access.approved:
        return {"state": "ok"}
    req, created = request_access(db, identity)
    return {"state": "pending", "created": created, "request": access_request_dict(req),
            "message": "Kirish so'rovi yuborildi. Egasi tasdiqlashini kuting."}


# ------------------------------------------------------------------ bildirishnomalar / buyurtmalar
@router.get("/notifications")
def notifications(limit: int = Query(30, ge=1, le=200), offset: int = Query(0, ge=0),
                  access: Access = Depends(require_access), db: Session = Depends(get_db)):
    return notifications_payload(db, access, limit, offset)


class OrderStatusIn(BaseModel):
    status: str = Field(max_length=30)


@router.post("/orders/{oid}/status")
def order_status(oid: int, payload: OrderStatusIn, access: Access = Depends(require_access),
                 db: Session = Depends(get_db)):
    if payload.status not in ("yangi", "qabul_qilindi", "yetkazilmoqda", "yetkazildi", "bekor"):
        raise HTTPException(400, "Holat noto'g'ri")
    o = db.get(m.Order, oid)
    if not o:
        raise HTTPException(404, "Buyurtma topilmadi")
    o.status = payload.status
    for n in db.scalars(select(m.Notification).where(m.Notification.order_id == o.id)).all():
        if payload.status == "qabul_qilindi":
            n.status = "accepted"
        elif payload.status == "bekor":
            n.status = "cancelled"
    db.commit()
    return order_dict(o)


class OrderToYXIn(BaseModel):
    store_id: int | None = None
    payment_type: str = "naqd"
    paid: int = 0
    due_date: DateT | None = None
    staff_id: int | None = None


@router.post("/orders/{oid}/to-yukxati")
def order_to_yukxati(oid: int, payload: OrderToYXIn, access: Access = Depends(require_access),
                     db: Session = Depends(get_db)):
    o = db.get(m.Order, oid)
    if not o:
        raise HTTPException(404, "Buyurtma topilmadi")
    if o.status == "bekor":
        raise HTTPException(400, "Bekor qilingan buyurtmadan yuk xati yaratilmaydi")
    exists = db.scalar(select(m.YukXati).where(m.YukXati.source_order_id == o.id))
    if exists:
        raise HTTPException(400, f"Bu buyurtma uchun yuk xati allaqachon yaratilgan (№ {exists.number:04d})")
    # Narx: xodimning o'z sotish narxi (7.2-band). Buyurtma narxi yuk xatiga ko'chirilmaydi.
    items = [{"product_id": i.product_id, "qty": i.qty} for i in o.items if i.product_id]
    note = f"Mijoz ilovasidan buyurtma № {o.code}" + (f" · {o.note}" if o.note else "")
    override_sid = None
    if access.is_owner and payload.staff_id:
        st = db.get(m.Staff, payload.staff_id)
        if not st or not st.is_active:
            raise HTTPException(404, "Sotuvchi topilmadi")
        override_sid = st.id
    try:
        yx = create_yukxati(
            db, access, store_id=payload.store_id,
            customer_name=f"{o.customer_name} · {o.phone} · {o.address}",
            yx_date=tashkent_today(), payment_type=payload.payment_type, items=items,
            paid=payload.paid, due_date=payload.due_date, note=note, source_order_id=o.id,
            override_staff_id=override_sid)
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Bu buyurtma uchun yuk xati allaqachon yaratilgan")
    return yx_view(db, yx)


# ------------------------------------------------------------------ do'konlar va to'lovlar
@router.get("/stores")
def stores(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    return {"stores": stores_payload(db, staff_scope(access, None))}


@router.get("/stores/directory")
def stores_directory(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    """Savdo formasi uchun do'kon nomlari. Qarz, telefon va manzil ko'rinmaydi."""
    rows = db.scalars(select(m.Store).where(m.Store.is_active).order_by(m.Store.name)).all()
    return {"stores": [{"id": s.id, "name": s.name} for s in rows]}


class StoreIn(BaseModel):
    name: str = Field(max_length=120)
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=240)
    map_url: str = Field(default="", max_length=300)


class StorePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=240)
    map_url: str | None = Field(default=None, max_length=300)


def _store_name_free(db: Session, name: str, exclude_id: int | None = None) -> bool:
    q = select(m.Store.id).where(func.lower(m.Store.name) == name.lower())
    if exclude_id:
        q = q.where(m.Store.id != exclude_id)
    return db.scalar(q.limit(1)) is None


@router.post("/stores")
def store_create(payload: StoreIn, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    """Yangi do'kon (savdo ekranidagi «+ Yangi do'kon qo'shish» va admin «Do'konlar»)."""
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(400, "Do'kon nomini kiriting")
    if not _store_name_free(db, name):
        raise HTTPException(400, f"«{name}» nomli do'kon allaqachon bor")
    s = m.Store(name=name, phone=(payload.phone or "").strip(), address=(payload.address or "").strip(),
                map_url=(payload.map_url or "").strip() or "", is_active=True)
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"store": store_brief(s, store_ledger(db, s, staff_scope(access, None)))}


@router.patch("/stores/{sid}")
def store_patch(sid: int, payload: StorePatch, access: Access = Depends(require_access),
                db: Session = Depends(get_db)):
    """Do'kon ma'lumotlarini tahrirlash. Xodim faqat o'ziga tegishli (yoki hali sotilmagan) do'konni o'zgartiradi."""
    s = db.get(m.Store, sid)
    if not s:
        raise HTTPException(404, "Do'kon topilmadi")
    scope = staff_scope(access, None)
    if scope is not None:
        own_yx = db.scalar(select(m.YukXati.id).where(m.YukXati.store_id == sid,
                                                      m.YukXati.staff_id == scope).limit(1))
        any_yx = db.scalar(select(m.YukXati.id).where(m.YukXati.store_id == sid).limit(1))
        if not own_yx and any_yx:
            raise HTTPException(403, detail={"message": "Boshqa xodimning do'konini tahrirlash mumkin emas.",
                                             "reason": "other_staff"})
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(400, "Do'kon nomini kiriting")
        if not _store_name_free(db, name, exclude_id=sid):
            raise HTTPException(400, f"«{name}» nomli do'kon allaqachon bor")
        s.name = name
    if payload.phone is not None:
        s.phone = payload.phone.strip()
    if payload.address is not None:
        s.address = payload.address.strip()
    if payload.map_url is not None:
        s.map_url = payload.map_url.strip()
    db.commit()
    db.refresh(s)
    return {"store": store_brief(s, store_ledger(db, s, scope))}


@router.get("/stores/{sid}")
def store_detail(sid: int, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    s = db.get(m.Store, sid)
    scope = staff_scope(access, None)
    if not s or (scope is not None and not db.scalar(
            select(m.YukXati.id).where(m.YukXati.store_id == sid, m.YukXati.staff_id == scope).limit(1))):
        raise HTTPException(404, "Do'kon topilmadi")
    return store_detail_payload(db, s, scope)


class PaymentIn(BaseModel):
    store_id: int
    amount: int
    method: str = Field(default="naqd", max_length=10)
    note: str = Field(default="", max_length=240)


@router.post("/payments")
def add_payment(payload: PaymentIn, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    s = db.get(m.Store, payload.store_id)
    if not s:
        raise HTTPException(404, "Do'kon topilmadi")
    record_payment(db, access, s, payload.amount, payload.method, payload.note)
    if access.is_owner:
        return store_detail_payload(db, s, None)
    return {"ok": True, "store_id": s.id, "amount": payload.amount}


# ------------------------------------------------------------------ yuk xatlari
class YXItemIn(BaseModel):
    product_id: int
    qty: int
    price: int | None = None


class YukXatiIn(BaseModel):
    store_id: int | None = None
    customer_name: str = Field(default="", max_length=120)
    date: DateT | None = None
    payment_type: str = Field(default="naqd", max_length=10)
    items: list[YXItemIn] = Field(max_length=100)
    paid: int = 0
    due_date: DateT | None = None
    note: str = Field(default="", max_length=1000)
    # staff_id yuborilsa ham e'tiborga olinmaydi: yuk xati kirgan xodimning o'ziga yoziladi


@router.get("/yukxati")
def yukxati_list(store_id: int | None = None, staff_id: int | None = None,
                 limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                 access: Access = Depends(require_access), db: Session = Depends(get_db)):
    scope = staff_scope(access, staff_id)
    items, total = list_yukxati(db, scope, store_id, limit, offset)
    return {"yukxati": items, "total": total, "limit": limit, "offset": offset,
            "has_more": offset + len(items) < total}


@router.post("/yukxati")
def yukxati_create(payload: YukXatiIn, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    yx = create_yukxati(
        db, access, store_id=payload.store_id, customer_name=payload.customer_name,
        yx_date=payload.date, payment_type=payload.payment_type,
        items=[i.model_dump() for i in payload.items], paid=payload.paid,
        due_date=payload.due_date, note=payload.note)
    return yx_view(db, yx)


@router.get("/yukxati/{yid}")
def yukxati_get(yid: int, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    return yx_view(db, _visible_yx(db, access, yid))


class YXPatch(BaseModel):
    paid: int | None = None
    payment_type: str | None = None
    due_date: DateT | None = None
    note: str | None = None


@router.patch("/yukxati/{yid}")
def yukxati_patch(yid: int, payload: YXPatch, access: Access = Depends(require_access),
                  db: Session = Depends(get_db)):
    yx = _visible_yx(db, access, yid)
    patch_yukxati(db, yx, access, paid=payload.paid, payment_type=payload.payment_type,
                  due_date=payload.due_date, note=payload.note)
    return yx_view(db, yx)


@router.post("/yukxati/{yid}/send")
def yukxati_send(yid: int, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    yx = _visible_yx(db, access, yid)
    text = yx_view(db, yx)["doc_text"]
    return {"sent": tg.send_staff_group(text), "doc_text": text}


# ------------------------------------------------------------------ eslatmalar
@router.get("/reminders")
def reminders(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    return {"reminders": reminders_payload(db, staff_scope(access, None))}


@router.post("/reminders/{store_id}/send")
def reminder_send(store_id: int, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    s = db.get(m.Store, store_id)
    if not s:
        raise HTTPException(404, "Do'kon topilmadi")
    L = store_ledger(db, s, staff_scope(access, None))
    if not L.yxs or L.debt <= 0:
        raise HTTPException(400, "Bu do'konda qarz yo'q")
    body = reminder_text(s, L.debt, L.nearest_due)
    db.add(m.Notification(kind="reminder", title=f"Eslatma: {s.name}", body=body, status="sent",
                          staff_id=access.staff_id))
    db.commit()
    return {"ok": True, "telegram": tg.send_staff_group(body), "text": body}


# ------------------------------------------------------------------ ulush (faqat o'z ulushi)
@router.get("/ulush")
def ulush(staff_id: int | None = None, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    scope = staff_scope(access, staff_id if staff_id is not None else access.staff_id)
    staff = db.get(m.Staff, scope)
    if not staff:
        raise HTTPException(404, "Xodim topilmadi")
    return ulush_payload(db, staff)


# ------------------------------------------------------------------ mahsulotlar, narxlar, reklama
@router.get("/products")
def products(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    """Umumiy katalog: nom, og'irlik, tavsif, ombor. Narxlar admin narxi (o'qish uchun)."""
    rows, th = my_price_rows(db, access.staff_id)
    prods = db.scalars(select(m.Product).order_by(m.Product.id)).all()
    from services import product_dict
    return {"products": [product_dict(p) for p in prods], "optom_threshold": th, "my_prices": rows}


@router.get("/me/prices")
def my_prices(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    rows, th = my_price_rows(db, access.staff_id)
    return {"products": rows, "optom_threshold": th}


class PriceItemIn(BaseModel):
    product_id: int
    base_price: int | None = None
    optom_price: int | None = None


class MyPricesIn(BaseModel):
    items: list[PriceItemIn] = Field(max_length=500)


@router.put("/me/prices")
def put_my_prices(payload: MyPricesIn, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    set_my_prices(db, access.staff_id, [i.model_dump() for i in payload.items])
    db.commit()
    rows, th = my_price_rows(db, access.staff_id)
    return {"products": rows, "optom_threshold": th}


@router.get("/reklama")
def reklama(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    """Reklama katalogi: narx foydalanuvchining o'z narxi bilan; yo'q bo'lsa admin narxi (manba belgisi bilan)."""
    rows, th = my_price_rows(db, access.staff_id)
    prods = []
    for r in rows:
        if not r["is_active"]:
            continue
        prods.append({"id": r["product_id"], "name": r["name"], "weight": r["weight"],
                      "image": r["image"], "image_urls": r["image_urls"], "description": r["description"], "weight_kg": r["weight_kg"],
                      "stock": r["stock"], "min_stock": r["min_stock"], "low_stock": r["low_stock"],
                      "base_price": r["base_price"], "optom_price": r["optom_price"],
                      "base_source": r["base_source"], "optom_source": r["optom_source"],
                      "is_active": r["is_active"]})
    return {
        "catalog_url": get_setting(db, "catalog_url", ""),
        "optom_threshold": th,
        "products": [{**p, "ad_text": ad_text(p, th)} for p in prods],
        "all_text": all_ad_text(prods, th),
    }


@router.get("/export/stores-text")
def export_stores(access: Access = Depends(require_access), db: Session = Depends(get_db)):
    """Barcha do'konlar va yuk xatlari matni. Xodim uchun — faqat o'z qismi."""
    text, counts = export_text(db, access)
    return {"text": text, **counts}


@router.get("/cabinet")
def cabinet(staff_id: int | None = None, access: Access = Depends(require_access), db: Session = Depends(get_db)):
    """Xodim kabineti. Egasi boshqa xodimni faqat ko'radi (readonly). Xodim — faqat o'zini."""
    scope = staff_scope(access, staff_id if staff_id is not None else access.staff_id)
    staff = db.get(m.Staff, scope)
    if not staff:
        raise HTTPException(404, "Xodim topilmadi")
    items, _ = list_yukxati(db, staff.id, None, 50, 0)
    out = {
        "cabinet": cabinet_payload(db, staff),
        "readonly": access.is_owner and staff.id != access.staff_id,
        "stores": stores_payload(db, staff.id),
        "yukxati": items,
        "ulush": ulush_payload(db, staff),
    }
    if staff.id == access.staff_id:
        rows, th = my_price_rows(db, staff.id)
        out["my_prices"] = {"products": rows, "optom_threshold": th}
    return out
