"""Tasdiqlangan Telegram mijozlari: saqlash, ko'rinish, spam cheklovi (rate-limit)."""
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import config
import models as m
from config import utc_now
from services import get_setting, iso_dt

# Spam cheklovlari
MAX_ORDERS_PER_5_MIN = 2
MAX_ACTIVE_ORDERS_PER_24H = 5

MSG_NOT_TELEGRAM = "Buyurtma berish uchun Telegram bot orqali kiring"
MSG_NOT_VERIFIED = "Avval Telegram raqamingizni tasdiqlang"
MSG_BLOCKED = "Sizning hisobingiz buyurtma berish uchun cheklangan"
MSG_RATE_5MIN = "Juda tez-tez buyurtma yuborilmoqda. 5 daqiqadan keyin urinib ko'ring."
MSG_RATE_24H = "Sizda ko'plab ko'rib chiqilmagan buyurtmalar bor. Operator bog'lanishini kuting."


def bot_username(db: Session) -> str:
    """Mijoz boti username: env TELEGRAM_CUSTOMER_BOT_USERNAME, bo'lmasa sozlamadagi bot_customer."""
    import os
    if os.getenv("TELEGRAM_CUSTOMER_BOT_USERNAME", "").strip():
        return config.customer_bot_username()
    saved = (get_setting(db, "bot_customer") or "").strip().lstrip("@")
    return saved or config.customer_bot_username()


def upsert_customer(db: Session, *, telegram_id: int, phone: str, full_name: str = "",
                    username: str = "") -> m.Customer:
    now = utc_now()
    c = db.get(m.Customer, int(telegram_id))
    if c is None:
        c = m.Customer(telegram_id=int(telegram_id), phone=phone, full_name=full_name or "",
                       username=username or "", is_blocked=False, blocked_reason="",
                       verified_at=now, created_at=now, updated_at=now)
        db.add(c)
    else:
        c.phone = phone
        if full_name:
            c.full_name = full_name
        if username:
            c.username = username
        c.verified_at = now
        c.updated_at = now
    db.commit()
    db.refresh(c)
    return c


def me_payload(db: Session, user: dict | None) -> dict:
    bot = bot_username(db)
    if user is None:
        return {"in_telegram": False, "verified": False, "customer_bot_username": bot}
    c = db.get(m.Customer, int(user["id"]))
    full = " ".join(p for p in (user.get("first_name") or "", user.get("last_name") or "") if p).strip()
    return {
        "in_telegram": True,
        "verified": c is not None,
        "telegram_id": int(user["id"]),
        "phone": c.phone if c else "",
        "full_name": (c.full_name if c and c.full_name else full),
        "username": str(user.get("username") or (c.username if c else "") or ""),
        "is_blocked": bool(c.is_blocked) if c else False,
        "blocked_reason": (c.blocked_reason or "") if c else "",
        "customer_bot_username": bot,
    }


def require_ordering_customer(db: Session, user: dict | None) -> m.Customer:
    """Buyurtma uchun: Telegram ichidan, raqami tasdiqlangan va bloklanmagan mijoz."""
    if user is None:
        raise HTTPException(401, MSG_NOT_TELEGRAM)
    c = db.get(m.Customer, int(user["id"]))
    if c is None:
        raise HTTPException(403, MSG_NOT_VERIFIED)
    if c.is_blocked:
        raise HTTPException(403, MSG_BLOCKED)
    return c


def check_rate_limit(db: Session, telegram_id: int) -> None:
    now = utc_now()
    recent = db.scalar(select(func.count()).select_from(m.Order).where(
        m.Order.customer_telegram_id == telegram_id,
        m.Order.created_at >= now - timedelta(minutes=5))) or 0
    if recent >= MAX_ORDERS_PER_5_MIN:
        raise HTTPException(429, MSG_RATE_5MIN)
    active = db.scalar(select(func.count()).select_from(m.Order).where(
        m.Order.customer_telegram_id == telegram_id,
        m.Order.status == "yangi",
        m.Order.created_at >= now - timedelta(hours=24))) or 0
    if active >= MAX_ACTIVE_ORDERS_PER_24H:
        raise HTTPException(429, MSG_RATE_24H)


def customer_dict(c: m.Customer, orders_count: int = 0) -> dict:
    return {
        "telegram_id": c.telegram_id, "phone": c.phone, "full_name": c.full_name or "",
        "username": c.username or "", "is_blocked": bool(c.is_blocked),
        "blocked_reason": c.blocked_reason or "", "blocked_at": iso_dt(c.blocked_at),
        "orders_count": orders_count, "verified_at": iso_dt(c.verified_at),
        "created_at": iso_dt(c.created_at),
    }
