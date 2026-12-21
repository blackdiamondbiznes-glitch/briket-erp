"""Ochiq endpointlar: katalog, mijoz buyurtmalari, ochiq sozlamalar. Telegram ruxsati talab qilinmaydi."""
import hmac

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

import models as m
from auth import Access, optional_access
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
    phone: str = Field(max_length=40)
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
    return {"products": items, "optom_threshold": threshold(db), "catalog": cfg}


@router.get("/settings/public")
def settings_public(db: Session = Depends(get_db)):
    out = {k: get_setting(db, k) for k in PUBLIC_SETTINGS}
    out.update(catalog_public(db))  # katalog matnlari + chegirma qoidasi (standart qiymatlar bilan)
    return out


@router.post("/orders")
def post_order(payload: OrderIn, db: Session = Depends(get_db)):
    """Buyurtma. Javobda access_token bir marta qaytadi — mijoz uni saqlaydi (serverda faqat hash)."""
    order, token = create_order(db, phone=payload.phone, address=payload.address, note=payload.note,
                                customer_name=payload.customer_name, items=payload.items,
                                map_url=payload.map_url, lat=payload.lat, lon=payload.lon)
    return {**order_dict(order), "access_token": token}


@router.post("/orders/my")
def my_orders(payload: MyOrdersIn, db: Session = Depends(get_db)):
    """Mijoz o'z buyurtmalari: token ro'yxati bo'yicha. Telefon raqami bo'yicha qidiruv yo'q."""
    return {"orders": [order_dict(o) for o in orders_for_tokens(db, payload.tokens)]}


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
    if not owns and access is None:
        raise HTTPException(403, "Bekor qilish uchun buyurtma belgisi yoki xodim ruxsati kerak")
    return order_dict(cancel_order(db, o))
