"""Egasi paneli: egasi kabineti, kirish so'rovlari, umumiy narxlar, admin ERP (boshqaruv, ishlab chiqarish,
ombor, mahsulotlar, sotuv, mijozlar, pul, sozlamalar).

Hammasi require_owner bilan himoyalangan. Xodim bu endpointlarga so'rov yuborsa — 403.
"""
from datetime import date as DateT
from datetime import timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import config
import models as m
from auth import Access, require_owner
from config import tashkent_today
from database import get_db
from product_images import dump_image_list, parse_image_list, product_gallery, resolve_images
from customers import customer_dict
from services import (CATALOG_TEXT_DEFAULTS, DISCOUNT_DEFAULTS, access_request_dict, approve_request,
                      owner_overview, order_dict, product_dict, reject_request, reminders_payload, revoke_user,
                      orders_admin_list, staff_dict, staff_names, store_ledger, ulush_payload, ulush_withdraw, user_dict,
                      user_names, yx_money, yx_dict, threshold, get_setting, set_setting)

router = APIRouter(prefix="/api")

SETTINGS_ALLOWED = {
    "company_name", "company_phone", "company_telegram", "company_address",
    "hours_week", "hours_sun", "map_url", "card_type", "card_number", "card_holder",
    "optom_threshold", "reminder_time", "catalog_url", "bot_customer", "bot_staff",
    # Mijozlar katalogi: matnlar va avtomatik chegirma qoidasi (Admin → Sozlamalar → Katalog)
    "catalog_title", "catalog_intro", "catalog_price_text", "catalog_discount_text", "catalog_footer_text",
    "discount_enabled", "discount_min_qty", "discount_type", "discount_value",
}
SETTINGS_INT_KEYS = {"optom_threshold", "discount_min_qty", "discount_value"}


# ------------------------------------------------------------------ egasi kabineti
@router.get("/owner/overview")
def owner_overview_route(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    return owner_overview(db)


@router.get("/access-requests")
def access_requests(status: str | None = None, access: Access = Depends(require_owner),
                    db: Session = Depends(get_db)):
    q = select(m.AccessRequest).order_by(m.AccessRequest.id.desc())
    if status:
        q = q.where(m.AccessRequest.status.in_(status.split(",")))
    rows = db.scalars(q).all()
    pending = db.scalar(select(func.count()).select_from(m.AccessRequest)
                        .where(m.AccessRequest.status == "kutilmoqda")) or 0
    return {"requests": [access_request_dict(r) for r in rows], "pending_count": pending}


def _req_or_404(db: Session, rid: int) -> m.AccessRequest:
    r = db.get(m.AccessRequest, rid)
    if not r:
        raise HTTPException(404, "So'rov topilmadi")
    return r


@router.post("/access-requests/{rid}/approve")
def access_approve(rid: int, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    user = approve_request(db, _req_or_404(db, rid), access)
    return user_dict(db, user)


@router.post("/access-requests/{rid}/reject")
def access_reject(rid: int, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    reject_request(db, _req_or_404(db, rid), access)
    return {"ok": True}


@router.get("/owner/users")
def owner_users(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    return {"users": [user_dict(db, u) for u in db.scalars(select(m.AppUser).order_by(m.AppUser.id)).all()]}


@router.post("/owner/users/{uid}/revoke")
def owner_revoke(uid: int, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    u = db.get(m.AppUser, uid)
    if not u:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    revoke_user(db, u)
    return user_dict(db, u)


@router.get("/orders")
def list_orders(status: str | None = None, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    q = select(m.Order).order_by(m.Order.created_at.desc(), m.Order.id.desc())
    if status:
        q = q.where(m.Order.status.in_(status.split(",")))
    return {"orders": orders_admin_list(db, db.scalars(q).all())}


# ------------------------------------------------------------------ mijozlar (Telegram raqami tasdiqlangan) va bloklash
class CustomerBlockIn(BaseModel):
    reason: str = Field(default="", max_length=300)


def _customer_or_404(db: Session, telegram_id: int) -> m.Customer:
    c = db.get(m.Customer, telegram_id)
    if not c:
        raise HTTPException(404, "Mijoz topilmadi")
    return c


@router.get("/admin/customers")
def admin_customers(q: str | None = None, blocked: bool | None = None,
                    access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(m.Order.customer_telegram_id, func.count())
                             .where(m.Order.customer_telegram_id.is_not(None))
                             .group_by(m.Order.customer_telegram_id)).all())
    rows = db.scalars(select(m.Customer).order_by(m.Customer.verified_at.desc())).all()
    out = [customer_dict(c, int(counts.get(c.telegram_id, 0))) for c in rows]
    if blocked is not None:
        out = [c for c in out if c["is_blocked"] == blocked]
    if q:
        needle = q.strip().lower().lstrip("@")
        digits = "".join(ch for ch in needle if ch.isdigit())
        out = [c for c in out if needle in (c["full_name"] or "").lower()
               or needle in (c["username"] or "").lower()
               or (digits and (digits in "".join(ch for ch in c["phone"] if ch.isdigit())
                               or digits in str(c["telegram_id"])))]
    return {"customers": out, "total": len(out), "blocked_count": sum(1 for c in rows if c.is_blocked)}


@router.post("/admin/customers/{telegram_id}/block")
def admin_customer_block(telegram_id: int, payload: CustomerBlockIn | None = Body(default=None),
                         access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    from config import utc_now
    c = _customer_or_404(db, telegram_id)
    c.is_blocked = True
    c.blocked_reason = ((payload.reason if payload else "") or "").strip()
    c.blocked_at = utc_now()
    c.updated_at = utc_now()
    db.commit()
    return customer_dict(c, _orders_count(db, telegram_id))


@router.post("/admin/customers/{telegram_id}/unblock")
def admin_customer_unblock(telegram_id: int, access: Access = Depends(require_owner),
                           db: Session = Depends(get_db)):
    from config import utc_now
    c = _customer_or_404(db, telegram_id)
    c.is_blocked = False
    c.blocked_reason = ""
    c.blocked_at = None
    c.updated_at = utc_now()
    db.commit()
    return customer_dict(c, _orders_count(db, telegram_id))


def _orders_count(db: Session, telegram_id: int) -> int:
    return int(db.scalar(select(func.count()).select_from(m.Order)
                         .where(m.Order.customer_telegram_id == telegram_id)) or 0)


# ------------------------------------------------------------------ mahsulot va umumiy narx (faqat admin)
class ProductIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    weight: str | None = Field(default=None, max_length=20)
    weight_kg: float | None = None
    description: str | None = Field(default=None, max_length=2000)
    base_price: int | None = Field(default=None, ge=0, le=100_000_000)
    optom_price: int | None = Field(default=None, ge=0, le=100_000_000)
    stock: int | None = Field(default=None, ge=0)
    min_stock: int | None = Field(default=None, ge=0)
    image: str | None = Field(default=None, max_length=500)
    image_url: str | None = Field(default=None, max_length=500)   # image uchun eski/muqobil nom
    image_urls: list[str] | None = Field(default=None, max_length=12)   # galereya (tartib bilan)
    is_active: bool | None = None


@router.post("/products")
def product_create(payload: ProductIn, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    if not payload.name:
        raise HTTPException(400, "Nom kiriting")
    if payload.base_price is not None and payload.base_price <= 0:
        raise HTTPException(400, "Asosiy narx 0 dan katta bo'lishi kerak")
    if payload.optom_price is not None and payload.optom_price <= 0:
        raise HTTPException(400, "Optom narx 0 dan katta bo'lishi kerak")
    eff_base = payload.base_price or 0
    eff_optom = payload.optom_price if payload.optom_price is not None else eff_base
    if eff_base > 0 and eff_optom > eff_base:
        raise HTTPException(400, "Optom narx asosiy narxdan katta bo'lmasligi kerak")
    img, gallery = resolve_images(payload.image or payload.image_url, payload.image_urls)
    p = m.Product(
        name=payload.name, weight=payload.weight or "1 kg", weight_kg=payload.weight_kg or 1,
        description=payload.description or "", base_price=eff_base,
        optom_price=eff_optom,
        stock=payload.stock or 0, min_stock=payload.min_stock if payload.min_stock is not None else 100,
        image=img, image_urls=dump_image_list(gallery),
        is_active=payload.is_active if payload.is_active is not None else True,
    )
    db.add(p)
    db.commit()
    return product_dict(p)


@router.patch("/products/{pid}")
def product_patch(pid: int, payload: ProductIn, access: Access = Depends(require_owner),
                  db: Session = Depends(get_db)):
    p = db.get(m.Product, pid)
    if not p:
        raise HTTPException(404, "Mahsulot topilmadi")
    if payload.base_price is not None and payload.base_price <= 0:
        raise HTTPException(400, "Asosiy narx 0 dan katta bo'lishi kerak")
    if payload.optom_price is not None and payload.optom_price <= 0:
        raise HTTPException(400, "Optom narx 0 dan katta bo'lishi kerak")
    if payload.base_price is not None or payload.optom_price is not None:
        new_base = payload.base_price if payload.base_price is not None else p.base_price
        new_optom = payload.optom_price if payload.optom_price is not None else p.optom_price
        if new_base > 0 and new_optom > new_base:
            raise HTTPException(400, "Optom narx asosiy narxdan katta bo'lmasligi kerak")
    for field in ("name", "weight", "weight_kg", "description", "base_price", "optom_price",
                  "stock", "min_stock", "is_active"):
        val = getattr(payload, field)
        if val is not None:
            setattr(p, field, val)
    given_image = payload.image if payload.image is not None else payload.image_url
    if payload.image_urls is not None:
        urls = parse_image_list(payload.image_urls)
        if urls:
            p.image, p.image_urls = urls[0], dump_image_list(urls)
        elif given_image:
            p.image, p.image_urls = given_image, dump_image_list([given_image])
    elif given_image is not None:
        # Faqat asosiy rasm berildi: galereyada birinchi o'ringa qo'yiladi, qolganlari saqlanadi.
        rest = [u for u in product_gallery(p)[1:] if u != given_image] if given_image == p.image else []
        p.image = given_image
        p.image_urls = dump_image_list([given_image] + rest)
    db.commit()
    return product_dict(p)


# ------------------------------------------------------------------ sozlamalar, tizim, xodimlar
@router.get("/settings")
def settings_all(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    raw = {r.key: r.value for r in db.scalars(select(m.Setting)).all()}
    # Katalog sozlamalari hali yozilmagan bo'lsa — amaldagi standart qiymatlar ko'rsatiladi
    return {"settings": {**CATALOG_TEXT_DEFAULTS, **DISCOUNT_DEFAULTS, **raw}}


@router.patch("/settings")
def settings_patch(payload: dict = Body(...), access: Access = Depends(require_owner),
                   db: Session = Depends(get_db)):
    changed = {}
    for k, v in payload.items():
        if k not in SETTINGS_ALLOWED:
            continue
        if k in SETTINGS_INT_KEYS:
            try:
                v = int(v)
            except (TypeError, ValueError):
                raise HTTPException(400, "Qiymat butun son bo'lsin")
            if v < 0 or (k == "discount_min_qty" and v < 1):
                raise HTTPException(400, "Qiymat noto'g'ri")
        if k == "discount_type" and str(v) not in ("percent", "amount"):
            raise HTTPException(400, "Chegirma turi: percent yoki amount")
        if k == "discount_enabled":
            v = "1" if str(v).strip().lower() in ("1", "true", "yes", "on") else "0"
        set_setting(db, k, v)
        changed[k] = str(v)
    db.commit()
    return {"changed": changed}


@router.get("/meta")
def meta(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    tg_ok = bool(config.staff_bot_token())
    return {"telegram_configured": tg_ok, "db": db.get_bind().dialect.name,
            "production": config.is_production(), "version": "2.0"}


@router.get("/staff")
def staff_list(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    return {"staff": [staff_dict(s) for s in db.scalars(select(m.Staff).order_by(m.Staff.id)).all()]}


class StaffPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    role: str | None = Field(default=None, max_length=60)
    share_pct: float | None = Field(default=None, ge=0, le=100)


@router.patch("/staff/{sid}")
def staff_patch(sid: int, payload: StaffPatch, access: Access = Depends(require_owner),
                db: Session = Depends(get_db)):
    s = db.get(m.Staff, sid)
    if not s:
        raise HTTPException(404, "Xodim topilmadi")
    if payload.name:
        s.name = payload.name
    if payload.role is not None:
        s.role = payload.role
    if payload.share_pct is not None:
        s.share_pct = payload.share_pct
    db.commit()
    return staff_dict(s)


class WithdrawIn(BaseModel):
    staff_id: int                    # ulushi olinayotgan xodim (egasi tanlaydi)
    amount: int
    method: str = Field(default="naqd", max_length=10)


@router.post("/ulush/withdraw")
def ulush_withdraw_route(payload: WithdrawIn, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    staff = db.get(m.Staff, payload.staff_id)
    if not staff:
        raise HTTPException(404, "Xodim topilmadi")
    ulush_withdraw(db, access, staff, payload.amount, payload.method)
    return ulush_payload(db, staff)


# ------------------------------------------------------------------ admin ERP: boshqaruv, hisobot, xarajat
@router.get("/admin/dashboard")
def dashboard(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    today = tashkent_today()
    yxs = db.scalars(select(m.YukXati)).all()
    today_sales = sum(y.total for y in yxs if y.date == today)
    yest = sum(y.total for y in yxs if y.date == today - timedelta(days=1))
    ms = today.replace(day=1)
    month_sales = sum(y.total for y in yxs if ms <= y.date <= today)
    stores = db.scalars(select(m.Store).order_by(m.Store.id)).all()
    total_debt = sum(store_ledger(db, s, None).debt for s in stores)
    rem = reminders_payload(db, None)
    overdue_cnt = len([r for r in rem if r["days_left"] is not None and r["days_left"] < 0])
    prods = db.scalars(select(m.Product).order_by(m.Product.id)).all()
    labels = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]
    chart = []
    for i in range(6, -1, -1):
        dt = today - timedelta(days=i)
        chart.append({"label": labels[dt.weekday()], "date": dt.isoformat(),
                      "value": sum(y.total for y in yxs if y.date == dt)})
    orders = db.scalars(select(m.Order).order_by(m.Order.created_at.desc()).limit(4)).all()
    un, sn = user_names(db), staff_names(db)
    recent_yx = []
    for y in db.scalars(select(m.YukXati).order_by(m.YukXati.date.desc(), m.YukXati.id.desc()).limit(3)).all():
        paid, debt = yx_money(db, [y])[y.id]
        recent_yx.append({"id": y.id, "number": f"{y.number:04d}", "date": y.date.isoformat(),
                          "buyer": y.store.name if y.store else (y.customer_name or "Mijoz"),
                          "total": y.total, "debt": debt})
    return {
        "kpi": {
            "today_sales": today_sales,
            "today_delta_pct": None if yest == 0 else round((today_sales - yest) / yest * 100),
            "month_sales": month_sales, "total_debt": total_debt, "overdue_count": overdue_cnt,
            "stock_total": sum(p.stock for p in prods),
            "low_stock": [p.name for p in prods if p.stock <= p.min_stock],
        },
        "chart": chart,
        "recent_orders": [order_dict(o) for o in orders],
        "recent_yukxati": recent_yx,
        "due": rem[:4],
    }


@router.get("/reports/monthly")
def reports_monthly(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    today = tashkent_today()
    ms = today.replace(day=1)
    yxs = [y for y in db.scalars(select(m.YukXati)).all() if ms <= y.date <= today]
    pays = [p for p in db.scalars(select(m.Payment)).all() if ms <= p.date <= today and p.applied]
    money = yx_money(db, yxs)
    sales = sum(y.total for y in yxs)
    cash = sum(y.paid for y in yxs if y.payment_type == "naqd") + sum(p.amount for p in pays if p.method == "naqd")
    card = sum(y.paid for y in yxs if y.payment_type == "karta") + sum(p.amount for p in pays if p.method == "karta")
    qarzga = sum(money[y.id][1] for y in yxs)
    income = cash + card
    expenses = [e for e in db.scalars(select(m.Expense)).all() if ms <= e.date <= today]
    exp_total = sum(e.amount for e in expenses)
    cats: dict[str, int] = {}
    for e in expenses:
        cats[e.category] = cats.get(e.category, 0) + e.amount
    whole = cash + card + qarzga
    mix = [
        {"key": "naqd", "label": "Naqd", "value": cash, "pct": round(cash / whole * 100) if whole else 0},
        {"key": "karta", "label": "Karta", "value": card, "pct": round(card / whole * 100) if whole else 0},
        {"key": "qarz", "label": "Qarz", "value": qarzga, "pct": round(qarzga / whole * 100) if whole else 0},
    ]
    return {
        "month": ms.strftime("%Y-%m"), "sales": sales, "cash": cash, "card": card, "income": income,
        "qarzga": qarzga, "expenses_total": exp_total, "profit": income - exp_total, "mix": mix,
        "expense_cats": [{"category": k, "amount": v} for k, v in cats.items()],
    }


@router.get("/expenses")
def expenses_list(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Expense).order_by(m.Expense.date.desc(), m.Expense.id.desc())).all()
    return {"expenses": [{"id": e.id, "date": e.date.isoformat(), "category": e.category,
                          "title": e.title, "amount": e.amount} for e in rows]}


class ExpenseIn(BaseModel):
    category: str = Field(default="Boshqa", max_length=60)
    title: str = Field(default="", max_length=160)
    amount: int = Field(gt=0, le=100_000_000)
    date: DateT | None = None


@router.post("/expenses")
def expense_add(payload: ExpenseIn, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    e = m.Expense(category=payload.category or "Boshqa", title=payload.title, amount=payload.amount,
                  date=payload.date or tashkent_today())
    db.add(e)
    db.commit()
    return {"id": e.id, "ok": True}


# ------------------------------------------------------------------ ishlab chiqarish va ombor
@router.get("/raw-materials")
def raw_materials(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    return {"items": [{"id": r.id, "name": r.name, "qty": r.qty, "unit": r.unit, "note": r.note}
                      for r in db.scalars(select(m.RawMaterial).order_by(m.RawMaterial.id)).all()]}


class RawPatch(BaseModel):
    qty: float | None = None
    note: str | None = Field(default=None, max_length=120)


@router.patch("/raw-materials/{rid}")
def raw_patch(rid: int, payload: RawPatch, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    r = db.get(m.RawMaterial, rid)
    if not r:
        raise HTTPException(404, "Topilmadi")
    if payload.qty is not None:
        r.qty = payload.qty
    if payload.note is not None:
        r.note = payload.note
    db.commit()
    return {"id": r.id, "name": r.name, "qty": r.qty, "unit": r.unit, "note": r.note}


@router.get("/recipes")
def recipes(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Recipe).order_by(m.Recipe.id)).all()
    prods = {p.id: p for p in db.scalars(select(m.Product)).all()}
    return {"items": [{"id": r.id, "product_id": r.product_id,
                       "product_name": prods[r.product_id].name if r.product_id in prods else "",
                       "weight": prods[r.product_id].weight if r.product_id in prods else "",
                       "composition": r.composition} for r in rows]}


@router.get("/batches")
def batches(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Batch).order_by(m.Batch.date.desc(), m.Batch.id.desc())).all()
    prods = {p.id: p for p in db.scalars(select(m.Product)).all()}
    return {"batches": [{
        "id": b.id, "code": b.code, "date": b.date.isoformat(), "product_id": b.product_id,
        "product_name": prods[b.product_id].name if b.product_id in prods else "",
        "weight": prods[b.product_id].weight if b.product_id in prods else "",
        "qty": b.qty, "packed": b.packed, "status": b.status, "note": b.note,
    } for b in rows]}


class BatchPatch(BaseModel):
    packed: int | None = Field(default=None, ge=0)
    status: str | None = None


@router.patch("/batches/{bid}")
def batch_patch(bid: int, payload: BatchPatch, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    b = db.get(m.Batch, bid)
    if not b:
        raise HTTPException(404, "Partiya topilmadi")
    if payload.packed is not None:
        b.packed = max(0, min(payload.packed, b.qty))
    if payload.status in ("tayyorlashda", "qadoqlashda", "tayyor"):
        b.status = payload.status
    db.commit()
    return {"id": b.id, "packed": b.packed, "status": b.status}


class CardIn(BaseModel):
    card_type: str | None = Field(default=None, max_length=40)
    card_number: str | None = Field(default=None, max_length=40)
    card_holder: str | None = Field(default=None, max_length=120)


CARD_KEYS = ("card_type", "card_number", "card_holder")


@router.patch("/settings/card")
def card_patch(payload: CardIn, access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    """To'lov kartasi (mijoz katalogi va nakladnoy uchun). Faqat egasi o'zgartiradi."""
    for k in CARD_KEYS:
        v = getattr(payload, k)
        if v is not None:
            set_setting(db, k, v.strip())
    db.commit()
    return {k: get_setting(db, k) for k in CARD_KEYS}


# ------------------------------------------------------------------ ERP arxivi (faqat egasi)
ARCHIVE_LABELS = {
    "erp.payments": "ERP to'lovlari",
    "erp.partners": "Hamkorlar / dilerlar",
    "erp.shipments": "Jo'natmalar",
    "erp.reyslar": "Reyslar",
    "erp.reys_items": "Reys mahsulotlari",
    "erp.packaging": "Qadoqlash jurnali",
    "erp.material_movements": "Xomashyo harakatlari",
    "erp.payment_allocations": "To'lov taqsimoti",
    "erp.payment_claims": "To'lov da'volari",
    "erp.store_credits": "Do'kon kreditlari",
    "erp.agent_commission_events": "Agent ulush hodisalari",
    "erp.agent_debt_allocations": "Qarz to'lovi taqsimoti",
    "erp.customer_map": "Eski mijoz xaritasi",
    "erp.product_map": "Eski mahsulot xaritasi",
    "erp.archived_rows": "ERP ichki arxivi",
    "erp.recipes": "Retsept qatorlari",
    "erp.agents": "Ko'chirilmagan agentlar",
}


def _archive_label(t: str) -> str:
    return ARCHIVE_LABELS.get(t, t[4:] if t.startswith("erp.") else t)


@router.get("/owner/erp-archive/tables")
def erp_archive_tables(access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    """Ko'chirishda erp_archive ga saqlangan ERP jadvallari va qatorlar soni. Faqat egasi."""
    rows = db.execute(
        select(m.ErpArchive.source_table, func.count()).group_by(m.ErpArchive.source_table)
        .order_by(m.ErpArchive.source_table)
    ).all()
    # legacy_map: arxivdagi qator ishchi jadvalga ham ko'chirilganmi
    used = db.execute(
        select(m.LegacyMap.source_table, func.count()).group_by(m.LegacyMap.source_table)
    ).all()
    used_map = {t: n for t, n in used}
    return {"tables": [{"table": t, "label": _archive_label(t), "count": n,
                        "working_rows": used_map.get(t, 0)} for t, n in rows],
            "total": sum(n for _, n in rows)}


@router.get("/owner/erp-archive")
def erp_archive_rows(table: str = Query(..., max_length=80), offset: int = Query(0, ge=0),
                     limit: int = Query(50, ge=1, le=200),
                     access: Access = Depends(require_owner), db: Session = Depends(get_db)):
    """Bitta ERP jadvalining arxiv qatorlari (JSON asl holida). Faqat egasi, faqat o'qish."""
    import json as _json
    q = select(m.ErpArchive).where(m.ErpArchive.source_table == table)
    total = db.scalar(select(func.count()).select_from(m.ErpArchive).where(m.ErpArchive.source_table == table)) or 0
    rows = db.scalars(q.order_by(m.ErpArchive.id).offset(offset).limit(limit)).all()
    mapped = {
        (lm.source_key): {"target_table": lm.target_table, "target_id": lm.target_id}
        for lm in db.scalars(select(m.LegacyMap).where(m.LegacyMap.source_table == table)).all()
    }
    out = []
    for r in rows:
        try:
            payload = _json.loads(r.payload)
        except ValueError:
            payload = {"raw": r.payload}
        out.append({"id": r.id, "source_key": r.source_key, "payload": payload,
                    "migrated_to": mapped.get(r.source_key)})
    return {"table": table, "label": _archive_label(table), "total": total, "offset": offset,
            "limit": limit, "rows": out}
