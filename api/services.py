"""Biznes mantiq: FIFO qarz, narx qatlamlari, kabinetlar, nusxa matni, yuk xati, buyurtma, ruxsatlar.

Asosiy qoidalar:
- Qarz to'lovlari store bo'yicha, ENG ESKI ochiq yuk xatidan (sana, raqam) boshlab taqsimlanadi.
- Xodim ko'radigan qarz — uning o'z yuk xatlariga tegishli qismi (FIFO global hisoblanadi).
- Sotuv narxi: xodimning o'z narxi → bo'lmasa admin narxi (manba belgisi bilan).
- Mijozlar katalogi narxi — faqat admin (products.base_price / optom_price).
"""
from product_images import product_gallery
import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

import config
import models as m
import tg
from auth import Access, Identity
from config import TASHKENT_TZ, tashkent_today, utc_now
from numbering import allocate_number
from texts import dm, dmy, fmt, nakladnoy_text, order_text

YUK_FLOOR = 142        # oldingi ERP: oxirgi raqam 142 → keyingisi 143
ORDER_FLOOR = 1023     # birinchi buyurtma № 1024
MAX_MONEY = 100_000_000


# ------------------------------------------------------------------ sozlamalar / yordamchilar
def get_setting(db: Session, key: str, default: str = "") -> str:
    s = db.get(m.Setting, key)
    return s.value if s and s.value is not None else default


def set_setting(db: Session, key: str, value) -> None:
    s = db.get(m.Setting, key)
    if s:
        s.value = str(value)
    else:
        db.add(m.Setting(key=key, value=str(value)))


def threshold(db: Session) -> int:
    try:
        return int(get_setting(db, "optom_threshold", "100"))
    except ValueError:
        return 100


# ------------------------------------------------------------------ mijozlar katalogi: matnlar va chegirma qoidasi
CATALOG_TEXT_DEFAULTS = {
    "catalog_title": "BLACK DIAMOND",
    "catalog_intro": "",
    "catalog_price_text": "Narx kelishiladi",
    "catalog_discount_text": "",
    "catalog_footer_text": "",
}
DISCOUNT_DEFAULTS = {
    "discount_enabled": "0",
    "discount_min_qty": "100",
    "discount_type": "percent",
    "discount_value": "0",
}


def _int_setting(db: Session, key: str, default: int) -> int:
    try:
        return int(float(get_setting(db, key, str(default)) or default))
    except (TypeError, ValueError):
        return default


def catalog_discount(db: Session) -> dict:
    """Katalogdagi avtomatik chegirma qoidasi. O'chiq bo'lsa narx hech qachon jim pasaymaydi."""
    enabled = str(get_setting(db, "discount_enabled", "0") or "0").strip().lower() in ("1", "true", "yes", "on")
    min_qty = max(1, _int_setting(db, "discount_min_qty", 100))
    dtype = str(get_setting(db, "discount_type", "percent") or "percent").strip().lower()
    if dtype not in ("percent", "amount"):
        dtype = "percent"
    value = max(0, _int_setting(db, "discount_value", 0))
    return {"enabled": enabled, "min_qty": min_qty, "type": dtype, "value": value}


def catalog_public(db: Session) -> dict:
    """Mijoz ilovasiga ochiq katalog sozlamalari (bo'sh matnlar standart qiymat bilan)."""
    out: dict[str, str] = {}
    for k, default in CATALOG_TEXT_DEFAULTS.items():
        v = get_setting(db, k, "")
        out[k] = v if (v or "").strip() else default
    d = catalog_discount(db)
    out["discount_enabled"] = "1" if d["enabled"] else "0"
    out["discount_min_qty"] = str(d["min_qty"])
    out["discount_type"] = d["type"]
    out["discount_value"] = str(d["value"])
    return out


def catalog_price(db: Session, product: m.Product, qty: int, cfg: dict | None = None) -> int:
    """Mijoz buyurtmasidagi narx. Qoida o'chiq → faqat asosiy narx (optom narxga jim o'tish yo'q).
    Qoida yoqilgan va qty >= min_qty → asosiy narxdan chegirma (foiz yoki so'm)."""
    cfg = cfg or catalog_discount(db)
    base = int(product.base_price or 0)
    if not cfg["enabled"] or qty < cfg["min_qty"] or cfg["value"] <= 0:
        return base
    if cfg["type"] == "percent":
        return max(0, int(round(base * (100 - min(100, cfg["value"])) / 100)))
    return max(0, base - cfg["value"])


def norm_phone(s: str) -> str:
    return "".join(ch for ch in (s or "") if ch.isdigit())


def days_left(d) -> int | None:
    return (d - tashkent_today()).days if d else None


def fmt_dt(dt: datetime | None) -> str:
    """Toshkent vaqtida: 20.12.2026 · 14:05"""
    if dt is None:
        return ""
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return aware.astimezone(TASHKENT_TZ).strftime("%d.%m.%Y · %H:%M")


def iso_dt(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return aware.astimezone(TASHKENT_TZ).isoformat(timespec="seconds")


def user_names(db: Session) -> dict[int, str]:
    return {u.id: (u.full_name or u.username or f"ID {u.telegram_id}")
            for u in db.scalars(select(m.AppUser)).all()}


def staff_names(db: Session) -> dict[int, str]:
    return {s.id: s.name for s in db.scalars(select(m.Staff)).all()}


# ------------------------------------------------------------------ mahsulot / buyurtma ko'rinishi
def product_dict(p: m.Product) -> dict:
    return {
        "id": p.id, "name": p.name, "weight": p.weight, "weight_kg": p.weight_kg,
        "description": p.description, "base_price": p.base_price, "optom_price": p.optom_price,
        "stock": p.stock, "min_stock": p.min_stock, "image": p.image, "is_active": p.is_active,
        "image_urls": product_gallery(p),
        "low_stock": p.stock <= p.min_stock,
    }


def order_dict(o: m.Order, customer: m.Customer | None = None, admin: bool = False) -> dict:
    d = _order_dict(o)
    if admin:
        d["customer_telegram_id"] = o.customer_telegram_id
        d["customer_is_blocked"] = bool(customer.is_blocked) if customer else False
        d["customer_verified"] = customer is not None
    return d


def orders_admin_list(db: Session, orders: list[m.Order]) -> list[dict]:
    ids = {o.customer_telegram_id for o in orders if o.customer_telegram_id}
    custs = {}
    if ids:
        custs = {c.telegram_id: c for c in db.scalars(select(m.Customer).where(m.Customer.telegram_id.in_(ids))).all()}
    return [order_dict(o, custs.get(o.customer_telegram_id), admin=True) for o in orders]


def _order_dict(o: m.Order) -> dict:
    return {
        "id": o.id, "code": o.code, "customer_name": o.customer_name, "phone": o.phone,
        "address": o.address, "note": o.note, "total": o.total, "status": o.status,
        "map_url": o.map_url or "", "lat": o.lat, "lon": o.lon,
        "created_at": iso_dt(o.created_at),
        "items": [
            {"product_id": i.product_id, "name": i.name, "weight": i.weight,
             "qty": i.qty, "price": i.price, "line_total": i.line_total}
            for i in o.items
        ],
    }


def staff_dict(s: m.Staff) -> dict:
    return {"id": s.id, "name": s.name, "role": s.role, "share_pct": s.share_pct, "is_active": s.is_active}


# ------------------------------------------------------------------ narxlar
def price_for(db: Session, staff_id: int | None, product: m.Product, qty: int, th: int) -> tuple[int, str]:
    """Sotuv narxi: xodimning o'z narxi (manba 'own'), bo'lmasa admin narxi ('admin')."""
    own = None
    if staff_id:
        own = db.scalar(select(m.StaffPrice).where(
            m.StaffPrice.staff_id == staff_id, m.StaffPrice.product_id == product.id))
    if qty >= th:
        if own and own.optom_price:
            return own.optom_price, "own"
        return product.optom_price, "admin"
    if own and own.base_price:
        return own.base_price, "own"
    return product.base_price, "admin"


def my_price_rows(db: Session, staff_id: int) -> tuple[list[dict], int]:
    own_map = {r.product_id: r for r in db.scalars(
        select(m.StaffPrice).where(m.StaffPrice.staff_id == staff_id)).all()}
    rows = []
    for p in db.scalars(select(m.Product).order_by(m.Product.id)).all():
        r = own_map.get(p.id)
        ob = r.base_price if r and r.base_price else None
        oo = r.optom_price if r and r.optom_price else None
        rows.append({
            "product_id": p.id, "name": p.name, "weight": p.weight, "weight_kg": p.weight_kg,
            "description": p.description, "image": p.image, "image_urls": product_gallery(p), "is_active": p.is_active,
            "stock": p.stock, "min_stock": p.min_stock, "low_stock": p.stock <= p.min_stock,
            "admin_base_price": p.base_price, "admin_optom_price": p.optom_price,
            "own_base_price": ob, "own_optom_price": oo,
            "base_source": "own" if ob else "admin", "optom_source": "own" if oo else "admin",
            "base_price": ob or p.base_price, "optom_price": oo or p.optom_price,
        })
    return rows, threshold(db)


def set_my_prices(db: Session, staff_id: int, items: list[dict]) -> None:
    for it in items:
        pid = int(it["product_id"])
        if not db.get(m.Product, pid):
            raise HTTPException(404, f"Mahsulot topilmadi (id {pid})")
        for key in ("base_price", "optom_price"):
            v = it.get(key)
            if v is not None and (int(v) <= 0 or int(v) > MAX_MONEY):
                raise HTTPException(400, "Narx 1 dan 100 000 000 so'mgacha bo'lsin")
        row = db.scalar(select(m.StaffPrice).where(
            m.StaffPrice.staff_id == staff_id, m.StaffPrice.product_id == pid))
        base = it.get("base_price")
        optom = it.get("optom_price")
        if base is None and optom is None:
            if row:
                db.delete(row)
            continue
        if row is None:
            row = m.StaffPrice(staff_id=staff_id, product_id=pid)
            db.add(row)
        row.base_price = int(base) if base is not None else None
        row.optom_price = int(optom) if optom is not None else None
        row.updated_at = utc_now()


# ------------------------------------------------------------------ qarz (FIFO) va do'konlar
class StoreLedger:
    """Do'kon bo'yicha hisob. scope=None — hammasi; scope=staff_id — faqat shu xodimning yuk xatlari."""

    def __init__(self, store: m.Store | None, yxs: list, paid_of: dict, debt_of: dict):
        self.store = store
        self.yxs = yxs
        self.paid_of = paid_of
        self.debt_of = debt_of

    @property
    def total(self) -> int:
        return sum(y.total for y in self.yxs)

    @property
    def paid(self) -> int:
        return sum(self.paid_of[y.id] for y in self.yxs)

    @property
    def debt(self) -> int:
        return sum(self.debt_of[y.id] for y in self.yxs)

    @property
    def open_rows(self) -> list:
        return [(y, self.debt_of[y.id]) for y in self.yxs if self.debt_of[y.id] > 0]

    @property
    def nearest_due(self):
        dues = [y.due_date for y, _ in self.open_rows if y.due_date]
        return min(dues) if dues else None

    @property
    def last_number(self) -> int | None:
        return max((y.number for y in self.yxs), default=None)


def store_ledger(db: Session, store: m.Store, scope: int | None = None) -> StoreLedger:
    q_yx = select(m.YukXati).where(m.YukXati.store_id == store.id)
    q_pay = select(m.Payment).where(m.Payment.store_id == store.id, m.Payment.applied.is_(True))
    if scope is not None:
        q_yx = q_yx.where(m.YukXati.staff_id == scope)
        q_pay = q_pay.where(m.Payment.staff_id == scope)
    yxs = db.scalars(q_yx.order_by(m.YukXati.date, m.YukXati.number)).all()
    paid_later = sum(p.amount for p in db.scalars(q_pay).all())
    open_amt = {y.id: max(y.total - y.paid, 0) for y in yxs}
    paid_of = {y.id: y.paid for y in yxs}
    remaining = paid_later
    for y in yxs:                           # eng eski ochiq yuk xatidan boshlab
        if remaining <= 0:
            break
        take = min(open_amt[y.id], remaining)
        open_amt[y.id] -= take
        paid_of[y.id] += take
        remaining -= take
    return StoreLedger(store, yxs, paid_of, open_amt)


def store_brief(s: m.Store, L: StoreLedger) -> dict:
    last = L.last_number
    return {
        "id": s.id, "name": s.name, "phone": s.phone, "address": s.address, "map_url": s.map_url,
        "total": L.total, "paid": L.paid, "debt": L.debt,
        "due_date": L.nearest_due.isoformat() if L.nearest_due else None,
        "days_left": days_left(L.nearest_due),
        "last_yukxati": f"{last:04d}" if last else None,
        "open_count": len(L.open_rows),
    }


def stores_payload(db: Session, scope: int | None) -> list[dict]:
    q = select(m.Store).order_by(m.Store.id)
    if scope is not None:
        ids = select(m.YukXati.store_id).where(m.YukXati.staff_id == scope, m.YukXati.store_id.is_not(None))
        q = q.where(m.Store.id.in_(ids))
    return [store_brief(s, store_ledger(db, s, scope)) for s in db.scalars(q).all()]


def store_detail_payload(db: Session, store: m.Store, scope: int | None) -> dict:
    L = store_ledger(db, store, scope)
    names = user_names(db)
    sn = staff_names(db)
    rows = []
    for y in sorted(L.yxs, key=lambda y: (y.date, y.number), reverse=True):
        rows.append(yx_brief(y, L.paid_of[y.id], L.debt_of[y.id], sn))
    return {**store_brief(store, L), "yukxati": rows}


# ------------------------------------------------------------------ yuk xati ko'rinishi
def yx_money(db: Session, yxs: list) -> dict[int, tuple[int, int]]:
    """yuk xati id → (to'langan, qarz). Do'konli yuk xatlari FIFO bo'yicha."""
    out: dict[int, tuple[int, int]] = {}
    cache: dict[int, StoreLedger] = {}
    for y in yxs:
        if y.store_id:
            if y.store_id not in cache:
                cache[y.store_id] = store_ledger(db, y.store, None)
            L = cache[y.store_id]
            out[y.id] = (L.paid_of[y.id], L.debt_of[y.id])
        else:
            out[y.id] = (y.paid, max(y.total - y.paid, 0))
    return out


def yx_brief(y: m.YukXati, paid: int, debt: int, sn: dict[int, str]) -> dict:
    return {
        "id": y.id, "number": f"{y.number:04d}", "date": y.date.isoformat(),
        "total": y.total, "paid": paid, "debt": debt,
        "status": "qarz" if debt > 0 else "tolangan",
        "due_date": y.due_date.isoformat() if y.due_date else None,
        "days_left": days_left(y.due_date),
        "seller": sn.get(y.staff_id, "") if y.staff_id else "",
    }


def yx_items(y: m.YukXati) -> list[dict]:
    return [{"product_id": i.product_id, "name": i.name, "weight": i.weight, "qty": i.qty,
             "price": i.price, "line_total": i.line_total} for i in y.items]


def yx_dict(y: m.YukXati, paid: int, debt: int, un: dict[int, str], sn: dict[int, str]) -> dict:
    buyer = y.store.name if y.store else (y.customer_name or "Mijoz")
    items = yx_items(y)
    src = y.source_order if y.source_order_id else None
    map_url = (src.map_url or "") if src else ""
    doc = nakladnoy_text(y.number, y.date, buyer, y.payment_type, items, y.total, paid, debt, y.due_date,
                         map_url=map_url)
    return {
        "id": y.id, "number": f"{y.number:04d}", "date": y.date.isoformat(),
        "store_id": y.store_id, "store_name": y.store.name if y.store else None,
        "customer_name": y.customer_name, "buyer": buyer,
        "staff_id": y.staff_id, "seller": sn.get(y.staff_id, "") if y.staff_id else "",
        "created_by": un.get(y.created_by_user_id, "") if y.created_by_user_id else "",
        "payment_type": y.payment_type, "total": y.total, "paid": paid, "debt": debt,
        "due_date": y.due_date.isoformat() if y.due_date else None,
        "days_left": days_left(y.due_date), "note": y.note,
        "source_order_id": y.source_order_id, "map_url": map_url,
        "status": "qarz" if debt > 0 else "tolangan",
        "items": items, "doc_text": doc,
    }


def list_yukxati(db: Session, scope: int | None, store_id: int | None, limit: int, offset: int) -> tuple[list, int]:
    where = []
    if scope is not None:
        where.append(m.YukXati.staff_id == scope)
    if store_id:
        where.append(m.YukXati.store_id == store_id)
    total = db.scalar(select(func.count()).select_from(m.YukXati).where(*where)) or 0
    rows = db.scalars(select(m.YukXati).where(*where)
                      .order_by(m.YukXati.date.desc(), m.YukXati.number.desc())
                      .offset(offset).limit(limit)).all()
    money = yx_money(db, rows)
    un, sn = user_names(db), staff_names(db)
    return [yx_dict(y, *money[y.id], un, sn) for y in rows], total


def yx_for_view(db: Session, yx: m.YukXati, access: Access, scope_is_other: bool) -> dict:
    paid, debt = yx_money(db, [yx])[yx.id]
    return yx_dict(yx, paid, debt, user_names(db), staff_names(db))


# ------------------------------------------------------------------ yuk xati yaratish
def create_yukxati(db: Session, access: Access, *, store_id, customer_name, yx_date, payment_type,
                   items: list[dict], paid, due_date, note, source_order_id=None,
                   override_staff_id: int | None = None) -> m.YukXati:
    th = threshold(db)
    store = db.get(m.Store, store_id) if store_id else None
    if store_id and store is None:
        raise HTTPException(404, "Do'kon topilmadi")
    if not store and not (customer_name or "").strip():
        raise HTTPException(400, "Do'kon yoki mijoz tanlanmagan")
    if not items:
        raise HTTPException(400, "Mahsulot qo'shilmagan")
    if payment_type not in ("naqd", "karta"):
        raise HTTPException(400, "To'lov turi noto'g'ri")

    need: dict[int, int] = {}
    rows, total = [], 0
    for it in items:
        prod = db.get(m.Product, int(it["product_id"]))
        if not prod or not prod.is_active:
            raise HTTPException(404, "Mahsulot topilmadi")
        qty = int(it["qty"])
        if qty <= 0:
            raise HTTPException(400, "Miqdor noto'g'ri")
        manual = it.get("price")
        if manual and int(manual) > 0:
            price = int(manual)                       # xodim narxni qo'lda o'zgartirdi
        else:
            price, _src = price_for(db, access.staff_id, prod, qty, th)
        if price <= 0 or price > MAX_MONEY:
            raise HTTPException(400, "Narx noto'g'ri")
        lt = price * qty
        total += lt
        need[prod.id] = need.get(prod.id, 0) + qty
        rows.append((prod, qty, price, lt))

    # Ombor: shartli UPDATE — ikki so'rov bir vaqtda ortiqcha sotmasin
    for pid, qty in need.items():
        res = db.execute(update(m.Product).where(m.Product.id == pid, m.Product.stock >= qty)
                         .values(stock=m.Product.stock - qty))
        if res.rowcount == 0:
            p = db.get(m.Product, pid)
            raise HTTPException(400, f"«{p.name}» omborda yetarli emas (qoldiq: {p.stock} dona, kerak: {qty})")

    number = allocate_number(db, "yuk_xati", floor=db.scalar(select(func.max(m.YukXati.number))) or YUK_FLOOR)
    paid_v = max(0, min(int(paid or 0), total))
    yx = m.YukXati(
        number=number, date=yx_date or tashkent_today(),
        store_id=store.id if store else None,
        customer_name=(customer_name or "").strip() or (store.name if store else "Mijoz"),
        staff_id=(override_staff_id if (access.is_owner and override_staff_id) else access.staff_id), created_by_user_id=access.user_id,
        payment_type=payment_type, total=total, paid=paid_v,
        paid_by_user_id=access.user_id if paid_v > 0 else None,
        due_date=due_date, note=note or "", source_order_id=source_order_id,
    )
    db.add(yx)
    db.flush()
    for prod, qty, price, lt in rows:
        db.add(m.YukXatiItem(yuk_xati_id=yx.id, product_id=prod.id, name=prod.name,
                             weight=prod.weight, qty=qty, price=price, line_total=lt))
    if source_order_id:
        o = db.get(m.Order, source_order_id)
        if o:
            o.status = "yetkazilmoqda"
            n = db.scalar(select(m.Notification).where(m.Notification.order_id == o.id))
            if n:
                n.status = "accepted"
    db.commit()
    db.refresh(yx)
    return yx


def patch_yukxati(db: Session, yx: m.YukXati, access: Access, *, paid, payment_type, due_date, note) -> None:
    if paid is not None:
        newp = max(0, min(int(paid), yx.total))
        if newp != yx.paid:
            yx.paid = newp
            yx.paid_by_user_id = access.user_id
    if payment_type in ("naqd", "karta"):
        yx.payment_type = payment_type
    if due_date is not None:
        yx.due_date = due_date
    if note is not None:
        yx.note = note
    db.commit()


# ------------------------------------------------------------------ to'lov
def record_payment(db: Session, access: Access, store: m.Store, amount: int, method: str, note: str) -> m.Payment:
    if amount <= 0 or amount > MAX_MONEY:
        raise HTTPException(400, "Summani kiriting")
    scope = None if access.is_owner else access.staff_id
    L = store_ledger(db, store, scope)
    if scope is not None and not L.yxs:
        raise HTTPException(403, detail={"message": "Bu do'kon sizning kabinetingizda yo'q.",
                                         "reason": "other_staff"})
    debt = L.debt
    if amount > debt:
        raise HTTPException(400, f"Qarz miqdoridan oshib ketdi (jami qarz: {fmt(debt)} so'm)")
    p = m.Payment(store_id=store.id, amount=amount,
                  method=method if method in ("naqd", "karta") else "naqd",
                  note=note or "", date=tashkent_today(),
                  staff_id=access.staff_id, user_id=access.user_id)
    db.add(p)
    db.commit()
    return p


# ------------------------------------------------------------------ eslatmalar
def reminders_payload(db: Session, scope: int | None) -> list[dict]:
    out = []
    for s in db.scalars(select(m.Store).order_by(m.Store.id)).all():
        L = store_ledger(db, s, scope)
        if not L.yxs or L.debt <= 0:
            continue
        opens = []
        for y, amt in sorted(L.open_rows, key=lambda p: (p[0].due_date or datetime.max.date(), p[0].id)):
            opens.append({"number": f"{y.number:04d}", "debt": amt,
                          "due_date": y.due_date.isoformat() if y.due_date else None,
                          "days_left": days_left(y.due_date)})
        out.append({"store_id": s.id, "name": s.name, "phone": s.phone, "debt": L.debt,
                    "due_date": L.nearest_due.isoformat() if L.nearest_due else None,
                    "days_left": days_left(L.nearest_due), "open": opens})
    out.sort(key=lambda r: (r["days_left"] if r["days_left"] is not None else 9999))
    return out


def reminder_text(store: m.Store, debt: int, due) -> str:
    due_part = f", muddat {dmy(due)}" if due else ""
    return (f"⏰ Hurmatli {store.name}! Black Diamond eslatmasi: "
            f"qarzingiz {fmt(debt)} so'm{due_part}. Iltimos, to'lovni amalga oshiring. Rahmat!")


# ------------------------------------------------------------------ ulush / kabinet
def ulush_payload(db: Session, staff: m.Staff) -> dict:
    yxs = db.scalars(select(m.YukXati).where(m.YukXati.staff_id == staff.id)
                     .order_by(m.YukXati.date.desc(), m.YukXati.id.desc())).all()
    accrued = round(sum(y.total for y in yxs) * staff.share_pct / 100)
    wds = db.scalars(select(m.UlushWithdrawal).where(m.UlushWithdrawal.staff_id == staff.id)
                     .order_by(m.UlushWithdrawal.date.desc(), m.UlushWithdrawal.id.desc())).all()
    withdrawn = sum(w.amount for w in wds)
    ledger = []
    for y in yxs[:10]:
        buyer = y.store.name if y.store else (y.customer_name or "Mijoz")
        ledger.append({"date": y.date.isoformat(), "title": f"{dmy(y.date)} · {buyer} savdosi",
                       "sub": f"{fmt(y.total)} so'm × {('%g' % staff.share_pct)}%",
                       "amount": round(y.total * staff.share_pct / 100), "kind": "in"})
    for w in wds[:10]:
        ledger.append({"date": w.date.isoformat(), "title": f"{dmy(w.date)} · Ulush olindi",
                       "sub": w.method.capitalize(), "amount": -w.amount, "kind": "out"})
    ledger.sort(key=lambda x: x["date"], reverse=True)
    return {"staff_id": staff.id, "name": staff.name, "share_pct": staff.share_pct,
            "accrued": accrued, "withdrawn": withdrawn, "balance": accrued - withdrawn,
            "ledger": ledger[:14]}


def cabinet_payload(db: Session, staff: m.Staff) -> dict:
    yxs = db.scalars(select(m.YukXati).where(m.YukXati.staff_id == staff.id)).all()
    money = yx_money(db, yxs)
    payments = db.scalars(select(m.Payment).where(m.Payment.staff_id == staff.id)).all()
    ul = ulush_payload(db, staff)
    return {
        "staff": staff_dict(staff),
        "sales": sum(y.total for y in yxs),
        "paid": sum(money[y.id][0] for y in yxs),
        "debt": sum(money[y.id][1] for y in yxs),
        "payments_received": sum(p.amount for p in payments),
        "yuk_xatlari_count": len(yxs),
        "stores_count": len({y.store_id for y in yxs if y.store_id}),
        "ulush": {"accrued": ul["accrued"], "withdrawn": ul["withdrawn"], "balance": ul["balance"]},
    }


def ulush_withdraw(db: Session, owner: Access, staff: m.Staff, amount: int, method: str) -> None:
    data = ulush_payload(db, staff)
    if amount <= 0:
        raise HTTPException(400, "Summani kiriting")
    if amount > data["balance"]:
        raise HTTPException(400, f"Qoldiqdan oshib ketdi (qoldiq: {fmt(data['balance'])} so'm)")
    db.add(m.UlushWithdrawal(staff_id=staff.id, amount=amount,
                             method=method if method in ("naqd", "karta") else "naqd",
                             date=tashkent_today(), user_id=owner.user_id))
    db.commit()


# ------------------------------------------------------------------ nusxa matni (barcha do'konlar)
def export_text(db: Session, access: Access) -> tuple[str, dict]:
    scope = None if access.is_owner else access.staff_id
    now = datetime.now(TASHKENT_TZ).strftime("%d.%m.%Y %H:%M")
    who = "Egasi (barcha do'konlar va yuk xatlari)" if access.is_owner else f"Xodim: {access.identity.full_name}"
    lines = [
        "📦 BLACK DIAMOND — barcha do'konlar va yuk xatlari",
        f"Sana: {now} (Asia/Tashkent)",
        f"Kim uchun: {who}",
        "",
    ]
    prod_tot: dict[str, dict] = {}
    grand = {"stores": 0, "yuks": 0, "total": 0, "paid": 0, "debt": 0}

    def add_yx_lines(y: m.YukXati, paid: int, debt: int):
        lines.append(f"  Yuk xati № {y.number:04d} · {dmy(y.date)}"
                     + (f" · muddat {dmy(y.due_date)}" if y.due_date else ""))
        for i in y.items:
            lines.append(f"    • {i.name} {i.weight} — {i.qty} dona × {fmt(i.price)} = {fmt(i.line_total)} so'm")
            key = f"{i.name} {i.weight}".strip()
            agg = prod_tot.setdefault(key, {"qty": 0, "sum": 0})
            agg["qty"] += i.qty
            agg["sum"] += i.line_total
        lines.append(f"    Jami: {fmt(y.total)} so'm · To'langan: {fmt(paid)} so'm · Qarz: {fmt(debt)} so'm")
        grand["yuks"] += 1
        grand["total"] += y.total
        grand["paid"] += paid
        grand["debt"] += debt

    stores = db.scalars(select(m.Store).order_by(m.Store.id)).all()
    idx = 0
    for s in stores:
        L = store_ledger(db, s, scope)
        if scope is not None and not L.yxs:
            continue
        idx += 1
        grand["stores"] += 1
        lines += [f"{idx}) {s.name}", f"Telefon: {s.phone or '—'}", f"Manzil: {s.address or '—'}",
                  f"Qarz: {fmt(L.debt)} so'm"]
        if not L.yxs:
            lines.append("  Sotuv yo'q")
        for y in L.yxs:
            add_yx_lines(y, L.paid_of[y.id], L.debt_of[y.id])
        lines.append("")

    standalone = db.scalars(select(m.YukXati).where(m.YukXati.store_id.is_(None))
                            .order_by(m.YukXati.date, m.YukXati.number)).all()
    if scope is not None:
        standalone = [y for y in standalone if y.staff_id == scope]
    if standalone:
        lines += ["Do'konsiz yuk xatlari (mijozlar)"]
        for y in standalone:
            paid, debt = y.paid, max(y.total - y.paid, 0)
            lines.append(f"Mijoz: {y.customer_name or 'Mijoz'}")
            add_yx_lines(y, paid, debt)
        lines.append("")

    lines += [
        "JAMI",
        f"Do'konlar soni: {grand['stores']}",
        f"Yuk xatlari soni: {grand['yuks']}",
        f"Umumiy summa: {fmt(grand['total'])} so'm",
        f"Jami to'langan summa: {fmt(grand['paid'])} so'm",
        f"Qarz: {fmt(grand['debt'])} so'm",
        "Mahsulotlar bo'yicha:",
    ]
    if not prod_tot:
        lines.append("  —")
    for name, agg in sorted(prod_tot.items()):
        lines.append(f"  • {name}: {agg['qty']} dona · {fmt(agg['sum'])} so'm")
    text = "\n".join(lines)
    return text, {"stores": grand["stores"], "yuk_xatlari": grand["yuks"]}


# ------------------------------------------------------------------ mijoz buyurtmalari
def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def clean_map_url(map_url: str = "", lat=None, lon=None) -> str:
    """Xarita havolasi: faqat http(s), 500 belgidan oshmaydi. Koordinata bo'lsa OSM havolasi yasaladi."""
    url = (map_url or "").strip()
    if url and not url.lower().startswith(("http://", "https://")):
        url = ""
    if len(url) > 500:
        url = ""
    if not url and lat is not None and lon is not None:
        try:
            la, lo = float(lat), float(lon)
        except (TypeError, ValueError):
            return ""
        if -90 <= la <= 90 and -180 <= lo <= 180:
            url = f"https://www.openstreetmap.org/?mlat={la:.6f}&mlon={lo:.6f}#map=17/{la:.6f}/{lo:.6f}"
    return url


def create_order(db: Session, *, phone: str, address: str, note: str, customer_name: str,
                 items: list, map_url: str = "", lat: float | None = None,
                 lon: float | None = None,
                 customer_telegram_id: int | None = None) -> tuple[m.Order, str]:
    phone = (phone or "").strip()
    address = (address or "").strip()
    if len(norm_phone(phone)) < 9:
        raise HTTPException(400, "Telefon raqamini to'g'ri kiriting")
    if not address:
        raise HTTPException(400, "Yetkazib berish manzilini kiriting")
    if not items:
        raise HTTPException(400, "Savat bo'sh")
    cfg = catalog_discount(db)
    need: dict[int, tuple[m.Product, int]] = {}
    for it in items:
        prod = db.get(m.Product, int(it.product_id))
        if not prod or not prod.is_active:
            raise HTTPException(404, "Mahsulot topilmadi")
        if it.qty <= 0:
            raise HTTPException(400, "Miqdor noto'g'ri")
        prev_qty = need[prod.id][1] if prod.id in need else 0
        need[prod.id] = (prod, prev_qty + it.qty)
    for _pid, (prod, req_qty) in need.items():
        if req_qty > prod.stock:
            raise HTTPException(400, f"«{prod.name}» omborda yetarli emas (qoldiq: {prod.stock} dona, so'ralgan: {req_qty})")
    rows, total = [], 0
    for it in items:
        prod, full_qty = need[int(it.product_id)]
        price = catalog_price(db, prod, full_qty, cfg)
        lt = price * it.qty
        total += lt
        rows.append((prod, it.qty, price, lt))
    code = allocate_number(db, "order_code", floor=db.scalar(select(func.max(m.Order.code))) or ORDER_FLOOR)
    token = secrets.token_urlsafe(24)
    order = m.Order(code=code, customer_name=(customer_name or "").strip() or "Mijoz",
                    phone=phone, address=address, note=(note or "").strip(), status="yangi",
                    total=total, created_at=utc_now(), access_token_hash=hash_token(token),
                    map_url=clean_map_url(map_url, lat, lon), lat=lat, lon=lon,
                    customer_telegram_id=customer_telegram_id)
    db.add(order)
    db.flush()
    for prod, qty, price, lt in rows:
        db.add(m.OrderItem(order_id=order.id, product_id=prod.id, name=prod.name, weight=prod.weight,
                           qty=qty, price=price, line_total=lt))
    db.flush()
    db.refresh(order)
    body = order_text(order.code, order.customer_name, order.phone, order.address,
                      [{"name": i.name, "weight": i.weight, "qty": i.qty, "price": i.price,
                        "line_total": i.line_total} for i in order.items], order.total, order.note,
                      map_url=order.map_url or "")
    db.add(m.Notification(kind="order", title=f"🛒 Mijozdan buyurtma — № {order.code}",
                          body=body, order_id=order.id, status="new", created_at=utc_now()))
    db.commit()
    tg.send_staff_group(body, tg.order_buttons(order.id))
    return order, token


def orders_for_tokens(db: Session, tokens: list[str]) -> list[m.Order]:
    hashes = [hash_token(t) for t in tokens[:50] if t]
    if not hashes:
        return []
    return db.scalars(select(m.Order).where(m.Order.access_token_hash.in_(hashes))
                      .order_by(m.Order.created_at.desc(), m.Order.id.desc())).all()


def cancel_order(db: Session, o: m.Order) -> m.Order:
    if o.status not in ("yangi", "qabul_qilindi"):
        raise HTTPException(400, "Bu buyurtmani bekor qilib bo'lmaydi")
    o.status = "bekor"
    for n in db.scalars(select(m.Notification).where(m.Notification.order_id == o.id)).all():
        if n.status in ("new", "accepted"):
            n.status = "cancelled"
    db.commit()
    return o


# ------------------------------------------------------------------ bildirishnomalar
def notifications_payload(db: Session, access: Access, limit: int, offset: int) -> dict:
    where = []
    if not access.is_owner:
        where.append((m.Notification.staff_id.is_(None)) | (m.Notification.staff_id == access.staff_id))
    total = db.scalar(select(func.count()).select_from(m.Notification).where(*where)) or 0
    rows = db.scalars(select(m.Notification).where(*where)
                      .order_by(m.Notification.created_at.desc(), m.Notification.id.desc())
                      .offset(offset).limit(limit)).all()
    out = []
    for n in rows:
        o = db.get(m.Order, n.order_id) if n.order_id else None
        out.append({"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "status": n.status,
                    "created_at": iso_dt(n.created_at), "order_id": n.order_id,
                    "order": order_dict(o) if o else None})
    new_orders_count = db.scalar(
        select(func.count()).select_from(m.Notification)
        .where(*where, m.Notification.kind == "order", m.Notification.status == "new")
    ) or 0
    return {"notifications": out, "total": total, "has_more": offset + len(out) < total,
            "new_orders_count": new_orders_count}


# ------------------------------------------------------------------ kirish so'rovlari
def access_request_dict(r: m.AccessRequest) -> dict:
    return {"id": r.id, "telegram_id": r.telegram_id, "username": r.username, "full_name": r.full_name,
            "status": r.status, "created_at": iso_dt(r.created_at), "decided_at": iso_dt(r.decided_at)}


def request_access(db: Session, ident: Identity) -> tuple[m.AccessRequest, bool]:
    """Yangi so'rov yaratadi. Kutilayotgan so'rov bo'lsa — o'sha qaytadi (egaga qayta xabar yo'q)."""
    pending = db.scalar(select(m.AccessRequest).where(
        m.AccessRequest.telegram_id == ident.telegram_id, m.AccessRequest.status == "kutilmoqda")
        .order_by(m.AccessRequest.id.desc()).limit(1))
    if pending:
        return pending, False
    req = m.AccessRequest(telegram_id=ident.telegram_id, username=ident.username,
                          full_name=ident.full_name, status="kutilmoqda", created_at=utc_now())
    db.add(req)
    db.commit()
    text, buttons = tg.access_request_message(req.id, req.full_name, req.username, req.telegram_id,
                                              fmt_dt(req.created_at))
    sent = False
    for oid in sorted(config.owner_telegram_ids()):
        sent = tg.send_message(oid, text, buttons) or sent
    req.owner_notified = sent
    db.commit()
    return req, True


def approve_request(db: Session, req: m.AccessRequest, owner: Access) -> m.AppUser:
    if req.status != "kutilmoqda":
        raise HTTPException(400, "Bu so'rov allaqachon ko'rib chiqilgan")
    req.status = "tasdiqlangan"
    req.decided_at = utc_now()
    req.decided_by_user_id = owner.user_id
    user = db.scalar(select(m.AppUser).where(m.AppUser.telegram_id == req.telegram_id))
    if user is None:
        user = m.AppUser(telegram_id=req.telegram_id, role="xodim")
        db.add(user)
    user.status = "faol"
    user.role = "xodim" if user.role != "egasi" else "egasi"
    user.username = req.username
    user.full_name = req.full_name
    user.approved_at = utc_now()
    user.approved_by_user_id = owner.user_id
    if user.staff_id is None:
        staff = m.Staff(name=req.full_name or f"Xodim {req.telegram_id}", role="Sotuvchi", share_pct=5)
        db.add(staff)
        db.flush()
        user.staff_id = staff.id
    db.commit()
    tg.send_message(req.telegram_id, "✅ Kirish ruxsati tasdiqlandi. Endi «Black Diamond» ilovasidan foydalanishingiz mumkin.")
    return user


def reject_request(db: Session, req: m.AccessRequest, owner: Access) -> None:
    if req.status != "kutilmoqda":
        raise HTTPException(400, "Bu so'rov allaqachon ko'rib chiqilgan")
    req.status = "rad_etilgan"
    req.decided_at = utc_now()
    req.decided_by_user_id = owner.user_id
    db.commit()
    tg.send_message(req.telegram_id, "❌ Kirish so'rovingiz rad etildi.")


def revoke_user(db: Session, user: m.AppUser) -> None:
    if user.role == "egasi":
        raise HTTPException(400, "Egasining ruxsatini olib bo'lmaydi")
    user.status = "olib_tashlangan"
    db.commit()


def user_dict(db: Session, u: m.AppUser) -> dict:
    staff = db.get(m.Staff, u.staff_id) if u.staff_id else None
    return {"id": u.id, "telegram_id": u.telegram_id, "username": u.username, "full_name": u.full_name,
            "role": u.role, "status": u.status, "staff_id": u.staff_id,
            "share_pct": staff.share_pct if staff else None,
            "approved_at": iso_dt(u.approved_at)}


# ------------------------------------------------------------------ egasi paneli: umumiy ko'rinish
def owner_overview(db: Session) -> dict:
    pending = db.scalars(select(m.AccessRequest).where(m.AccessRequest.status == "kutilmoqda")
                         .order_by(m.AccessRequest.id)).all()
    users = db.scalars(select(m.AppUser).order_by(m.AppUser.id)).all()
    staff_rows = db.scalars(select(m.Staff).order_by(m.Staff.id)).all()
    cabinets = [cabinet_payload(db, s) for s in staff_rows]
    return {
        "pending_count": len(pending),
        "pending": [access_request_dict(r) for r in pending],
        "users": [user_dict(db, u) for u in users],
        "cabinets": cabinets,
        "orders_new": db.scalar(select(func.count()).select_from(m.Order).where(m.Order.status == "yangi")) or 0,
    }
