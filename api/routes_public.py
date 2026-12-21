"""Ochiq endpointlar: katalog, mijoz buyurtmalari, ochiq sozlamalar.

Katalog hamma uchun ochiq. Buyurtma berish esa faqat Telegram ichidan, raqamini bir marta
tasdiqlagan (requestContact) va bloklanmagan mijoz uchun — customers.py ga qarang.
"""
import hmac
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

import models as m
import tg
from auth import Access, optional_access
from customers import (MSG_NOT_TELEGRAM, bot_username, check_rate_limit, me_payload,
                       require_ordering_customer, upsert_customer)
from telegram_auth import InitDataError, customer_user_from_request, normalize_phone, verify_contact_response
from config import utc_now
from database import get_db
from services import (cancel_order, catalog_discount, catalog_public, create_order, get_setting, hash_token,
                      order_dict, orders_for_tokens, product_dict, threshold, iso_dt)

router = APIRouter(prefix="/api")

PUBLIC_SETTINGS = ["company_name", "company_phone", "company_telegram", "company_address", "hours_week",
                   "hours_sun", "map_url", "catalog_url", "bot_customer", "card_type", "card_number",
                   "card_holder"]


class OrderItemIn(BaseModel):
    product_id: int
    qty: int


class OrderIn(BaseModel):
    # E'tiborsiz qoldiriladi: buyurtmaga bazadagi tasdiqlangan raqam yoziladi.
    phone: str = Field(default="", max_length=40)
    address: str = Field(max_length=300)
    note: str = Field(default="", max_length=500)
    customer_name: str = Field(default="", max_length=120)
    items: list[OrderItemIn] = Field(max_length=50)
    # Mijoz xaritada belgilagan joylashuv (ixtiyoriy): tayyor havola yoki lat/lon
    map_url: str = Field(default="", max_length=500)
    lat: float | None = None
    lon: float | None = None


class MyOrdersIn(BaseModel):
    tokens: list[str] = Field(default_factory=list, max_length=50)


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok", "time": iso_dt(utc_now())}


@router.get("/catalog")
def catalog(db: Session = Depends(get_db)):
    """Mijozlar katalogi: oddiy (asosiy) narx doim qaytadi. Eski optom narxi hech qachon qaytmaydi.
    Chegirma qoidasi o'chiq bo'lsa katta hajm uchun «Narx kelishiladi» (catalog_price_text) ko'rsatiladi;
    yoqilgan bo'lsa admin belgilagan chegara + chegirma ishlaydi."""
    prods = db.scalars(select(m.Product).where(m.Product.is_active).order_by(m.Product.id)).all()
    cfg = catalog_discount(db)
    items = []
    for p in prods:
        d = product_dict(p)
        d.pop("optom_price", None)
        items.append(d)
    return {"products": items, "optom_threshold": threshold(db), "catalog": cfg,
            "customer_bot_username": bot_username(db)}


@router.get("/settings/public")
def settings_public(db: Session = Depends(get_db)):
    out = {k: get_setting(db, k) for k in PUBLIC_SETTINGS}
    out.update(catalog_public(db))  # katalog matnlari + chegirma qoidasi (standart qiymatlar bilan)
    return out


class VerifyContactIn(BaseModel):
    response: str = Field(default="", max_length=4000)


# ------------------------------------------------------------------ mijoz: Telegram raqamini tasdiqlash
@router.get("/mijoz/me")
def mijoz_me(request: Request, db: Session = Depends(get_db)):
    """Mijoz holati. Telegram tashqarisida ham 200 qaytadi (in_telegram=false)."""
    return me_payload(db, customer_user_from_request(request))


@router.post("/mijoz/verify-contact")
def mijoz_verify_contact(payload: VerifyContactIn, request: Request, db: Session = Depends(get_db)):
    user = customer_user_from_request(request)
    if user is None:
        raise HTTPException(401, MSG_NOT_TELEGRAM)
    try:
        contact = verify_contact_response(payload.response, int(user["id"]))
    except InitDataError as e:
        if e.reason == "user_mismatch":
            raise HTTPException(400, "Bu raqam sizning Telegram hisobingizga tegishli emas")
        raise HTTPException(400, "Raqamni tasdiqlash ma'lumoti noto'g'ri. Qayta urinib ko'ring.")
    full = " ".join(p for p in (contact["first_name"], contact["last_name"]) if p).strip() or \
        " ".join(p for p in (user.get("first_name") or "", user.get("last_name") or "") if p).strip()
    upsert_customer(db, telegram_id=int(user["id"]), phone=contact["phone"], full_name=full,
                    username=str(user.get("username") or ""))
    return me_payload(db, user)


# ------------------------------------------------------------------ @briket_mijoz_bot webhook
def _catalog_markup() -> dict | None:
    base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not base.startswith("https://"):
        return None
    return {"inline_keyboard": [[{"text": "🛒 Katalogni ochish", "web_app": {"url": f"{base}/mijoz"}}]]}


def _check_mijoz_secret(request: Request) -> None:
    secret = os.getenv("TELEGRAM_MIJOZ_WEBHOOK_SECRET", "").strip()
    if secret and not hmac.compare_digest(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), secret):
        raise HTTPException(403, "Webhook maxfiy kaliti noto'g'ri")


@router.post("/telegram/mijoz-webhook")
def mijoz_webhook(update: dict, request: Request, db: Session = Depends(get_db)):
    """Faqat @briket_mijoz_bot uchun. @briketborbot webhookiga tegilmaydi."""
    _check_mijoz_secret(request)
    msg = update.get("message") if isinstance(update, dict) else None
    if not isinstance(msg, dict):
        return {"ok": True}
    frm = msg.get("from") or {}
    chat_id = (msg.get("chat") or {}).get("id") or frm.get("id")
    if not frm.get("id") or (msg.get("chat") or {}).get("type", "private") != "private":
        return {"ok": True}
    contact = msg.get("contact")
    if isinstance(contact, dict):
        try:
            same = int(contact.get("user_id")) == int(frm["id"])
        except (TypeError, ValueError):
            same = False
        if not same:
            tg.send_customer_message(chat_id, "Iltimos, o'zingizning raqamingizni «📱 Raqamni tasdiqlash» "
                                             "tugmasi orqali yuboring.")
            return {"ok": True}
        try:
            phone = normalize_phone(contact.get("phone_number"))
        except InitDataError:
            tg.send_customer_message(chat_id, "Raqamni o'qib bo'lmadi. Qayta urinib ko'ring.")
            return {"ok": True}
        full = " ".join(p for p in (frm.get("first_name") or "", frm.get("last_name") or "") if p).strip()
        upsert_customer(db, telegram_id=int(frm["id"]), phone=phone, full_name=full,
                        username=str(frm.get("username") or ""))
        markup = _catalog_markup() or {"remove_keyboard": True}
        tg.send_customer_message(chat_id, "✅ Raqamingiz tasdiqlandi! Endi katalogdan buyurtma bera olasiz.",
                                 markup)
        return {"ok": True}
    text = str(msg.get("text") or "")
    if text.startswith("/start"):
        verified = db.get(m.Customer, int(frm["id"])) is not None
        if verified:
            tg.send_customer_message(
                chat_id,
                "Assalomu alaykum! Black Diamond briket katalogiga xush kelibsiz. "
                "Raqamingiz tasdiqlangan — katalogdan buyurtma berishingiz mumkin.",
                _catalog_markup())
        else:
            kb = {"keyboard": [[{"text": "📱 Raqamni tasdiqlash", "request_contact": True}]],
                  "resize_keyboard": True, "one_time_keyboard": True}
            tg.send_customer_message(
                chat_id,
                "Assalomu alaykum! Black Diamond briket katalogiga xush kelibsiz.\n\n"
                "Soxta buyurtmalarning oldini olish uchun «📱 Raqamni tasdiqlash» tugmasini bosing — "
                "Telegram raqamingiz bir marta tasdiqlanadi.",
                kb)
            markup = _catalog_markup()
            if markup:
                tg.send_customer_message(chat_id, "Katalogni ko'rish uchun:", markup)
    return {"ok": True}


# ------------------------------------------------------------------ buyurtmalar
@router.post("/orders")
def post_order(payload: OrderIn, request: Request, db: Session = Depends(get_db)):
    """Buyurtma faqat Telegram ichidan, raqami tasdiqlangan mijozdan qabul qilinadi.

    Telefon raqami so'rov tanasidan emas, bazadagi tasdiqlangan raqamdan olinadi.
    Javobda access_token bir marta qaytadi — mijoz uni saqlaydi (serverda faqat hash).
    """
    customer = require_ordering_customer(db, customer_user_from_request(request))
    check_rate_limit(db, customer.telegram_id)
    order, token = create_order(db, phone=customer.phone, address=payload.address, note=payload.note,
                                customer_name=payload.customer_name or customer.full_name, items=payload.items,
                                map_url=payload.map_url, lat=payload.lat, lon=payload.lon,
                                customer_telegram_id=customer.telegram_id)
    return {**order_dict(order), "access_token": token}


@router.post("/orders/my")
def my_orders(payload: MyOrdersIn, request: Request, db: Session = Depends(get_db)):
    """Mijoz o'z buyurtmalari: qurilmadagi tokenlar + (Telegram ichida bo'lsa) o'z telegram_id si.
    Telefon raqami bo'yicha qidiruv yo'q."""
    rows = {o.id: o for o in orders_for_tokens(db, payload.tokens)}
    user = customer_user_from_request(request)
    if user is not None:
        for o in db.scalars(select(m.Order).where(m.Order.customer_telegram_id == int(user["id"]))):
            rows[o.id] = o
    orders = sorted(rows.values(), key=lambda o: (o.created_at, o.id), reverse=True)
    return {"orders": [order_dict(o) for o in orders]}


@router.post("/orders/{oid}/cancel")
def cancel(oid: int, request: Request, db: Session = Depends(get_db),
           access: Access | None = Depends(optional_access)):
    """Bekor qilish: buyurtma egasi (X-Order-Token) yoki ruxsatli xodim."""
    o = db.get(m.Order, oid)
    if not o:
        raise HTTPException(404, "Buyurtma topilmadi")
    token = request.headers.get("X-Order-Token", "")
    owns = bool(token) and bool(o.access_token_hash) and hmac.compare_digest(
        hash_token(token), o.access_token_hash)
    user = customer_user_from_request(request)
    owns_tg = user is not None and o.customer_telegram_id is not None and \
        int(o.customer_telegram_id) == int(user["id"])
    if not owns and not owns_tg and access is None:
        raise HTTPException(403, "Bekor qilish uchun buyurtma belgisi yoki xodim ruxsati kerak")
    return order_dict(cancel_order(db, o))
