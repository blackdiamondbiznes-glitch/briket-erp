"""Telegram initData tekshiruvi va foydalanuvchi huquqlari (ruxsat qatlami).

Qoidalar:
- initData imzosi serverda @briketborbot tokeni bilan HMAC-SHA256 orqali tekshiriladi.
- auth_date eskirgan bo'lsa (TELEGRAM_INITDATA_MAX_AGE, sukut 86400 s) qabul qilinmaydi.
- Egasi — ADMIN_TELEGRAM_IDS dagi ID. Egaga kirish avtomatik, tasdiqlash shart emas.
- Boshqa foydalanuvchi faqat egasi tasdiqlagandan keyin kiradi (AppUser.status = faol).
- Ruxsat har doim serverda tekshiriladi; interfeysdagi yashirin tugma yetarli emas.
"""
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

import config
import models as m
from config import utc_now
from database import get_db

INIT_DATA_HEADER = "X-Telegram-Init-Data"

REASON_TEXT = {
    "missing": "Ilova Telegram ichidan ochilishi kerak.",
    "malformed": "Telegram ma'lumoti noto'g'ri. Ilovani qayta oching.",
    "hash_mismatch": "Telegram imzosi noto'g'ri. Ilovani qayta oching.",
    "expired": "Telegram sessiyasi eskirgan. Ilovani qayta oching.",
}

DENY_TEXT = {
    "pending": "Kirish so'rovingiz egaga yuborilgan. Egasi tasdiqlashini kuting.",
    "rejected": "Sizga ruxsat berilmagan.",
    "revoked": "Sizning kirish ruxsatingiz olib tashlangan.",
    "none": "Bu bo'limga kirish uchun ruxsat so'rang.",
}


class InitDataError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def verify_init_data(init_data: str, bot_token: str, max_age: int, now: int | None = None) -> dict:
    """Telegram WebApp initData ni tekshiradi. Muvaffaqiyatda user dict qaytaradi."""
    if not init_data:
        raise InitDataError("missing")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if not received:
        raise InitDataError("malformed")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received.lower()):
        raise InitDataError("hash_mismatch")
    try:
        auth_date = int(pairs.get("auth_date", "0"))
        user = json.loads(pairs.get("user", ""))
    except (ValueError, TypeError):
        raise InitDataError("malformed")
    if auth_date <= 0 or not isinstance(user, dict) or "id" not in user:
        raise InitDataError("malformed")
    now = int(time.time()) if now is None else now
    if now - auth_date > max_age:
        raise InitDataError("expired")
    if auth_date - now > 60:
        raise InitDataError("malformed")
    return user


@dataclass(frozen=True)
class Identity:
    telegram_id: int
    username: str
    full_name: str


def get_identity(request: Request) -> Identity:
    token = config.staff_bot_token()
    if not token:
        raise HTTPException(503, "Telegram bot tokeni sozlanmagan (TELEGRAM_BOT_TOKEN_STAFF).")
    try:
        user = verify_init_data(request.headers.get(INIT_DATA_HEADER, ""), token, config.initdata_max_age())
    except InitDataError as e:
        raise HTTPException(401, detail={"message": REASON_TEXT[e.reason], "reason": e.reason})
    username = str(user.get("username") or "")
    full = " ".join(p for p in (user.get("first_name") or "", user.get("last_name") or "") if p).strip()
    return Identity(int(user["id"]), username, full or username or f"Foydalanuvchi {user['id']}")


def optional_identity(request: Request) -> Identity | None:
    try:
        return get_identity(request)
    except HTTPException:
        return None


@dataclass
class Access:
    identity: Identity
    state: str                       # ok | pending | rejected | revoked | none
    user: m.AppUser | None
    staff: m.Staff | None
    is_owner: bool
    last_request: m.AccessRequest | None

    @property
    def approved(self) -> bool:
        return self.state == "ok"

    @property
    def staff_id(self) -> int | None:
        return self.staff.id if self.staff else None

    @property
    def user_id(self) -> int | None:
        return self.user.id if self.user else None


def _ensure_owner(db: Session, ident: Identity) -> tuple[m.AppUser, m.Staff]:
    user = db.scalar(select(m.AppUser).where(m.AppUser.telegram_id == ident.telegram_id))
    changed = False
    if user is None:
        user = m.AppUser(telegram_id=ident.telegram_id, role="egasi", status="faol",
                         approved_at=utc_now())
        db.add(user)
        changed = True
    if user.role != "egasi" or user.status != "faol":
        user.role, user.status = "egasi", "faol"
        changed = True
    if user.username != ident.username or user.full_name != ident.full_name:
        user.username, user.full_name = ident.username, ident.full_name
        changed = True
    staff = db.get(m.Staff, user.staff_id) if user.staff_id else None
    if staff is None:
        staff = m.Staff(name=ident.full_name, role="Egasi", share_pct=0)
        db.add(staff)
        db.flush()
        user.staff_id = staff.id
        changed = True
    elif staff.role == "Egasi" and ident.full_name and staff.name != ident.full_name:
        staff.name = ident.full_name
        changed = True
    if changed:
        db.commit()
    return user, staff


def resolve_access(db: Session, ident: Identity) -> Access:
    if ident.telegram_id in config.owner_telegram_ids():
        user, staff = _ensure_owner(db, ident)
        return Access(ident, "ok", user, staff, True, None)

    user = db.scalar(select(m.AppUser).where(m.AppUser.telegram_id == ident.telegram_id))
    last = db.scalar(
        select(m.AccessRequest).where(m.AccessRequest.telegram_id == ident.telegram_id)
        .order_by(m.AccessRequest.id.desc()).limit(1)
    )
    if user and user.status == "faol" and user.staff_id:
        staff = db.get(m.Staff, user.staff_id)
        if staff and staff.is_active:
            return Access(ident, "ok", user, staff, False, last)
    if last and last.status == "kutilmoqda":
        state = "pending"
    elif user and user.status == "olib_tashlangan":
        state = "revoked"
    elif last and last.status == "rad_etilgan":
        state = "rejected"
    else:
        state = "none"
    return Access(ident, state, user, None, False, last)


def get_access(identity: Identity = Depends(get_identity), db: Session = Depends(get_db)) -> Access:
    """Kimligi tasdiqlangan, ruxsati bo'lishi shart emas (so'rov yuborish, holatni bilish uchun)."""
    return resolve_access(db, identity)


def require_access(access: Access = Depends(get_access)) -> Access:
    if not access.approved:
        raise HTTPException(403, detail={"message": DENY_TEXT[access.state], "reason": access.state})
    return access


def require_owner(access: Access = Depends(require_access)) -> Access:
    if not access.is_owner:
        raise HTTPException(403, detail={"message": "Bu amal faqat egasi uchun.", "reason": "not_owner"})
    return access


def optional_access(request: Request, db: Session = Depends(get_db)) -> Access | None:
    """Ochiq endpointlar uchun: initData bo'lsa va ruxsat bo'lsa — Access, aks holda None."""
    ident = optional_identity(request)
    if ident is None:
        return None
    access = resolve_access(db, ident)
    return access if access.approved else None


def staff_scope(access: Access, requested: int | None) -> int | None:
    """Ma'lumot doirasi. Xodim faqat o'z staff_id sini ko'radi; boshqasi bo'lsa 403.

    Egasi uchun: requested=None → hammasi; aks holda tanlangan xodim.
    """
    if access.is_owner:
        return requested
    if requested is not None and requested != access.staff_id:
        raise HTTPException(403, detail={"message": "Boshqa xodimning ma'lumotlarini ko'rish mumkin emas.",
                                         "reason": "other_staff"})
    return access.staff_id


def can_edit_yuk(access: Access, yx: m.YukXati) -> bool:
    return access.is_owner or (yx.staff_id is not None and yx.staff_id == access.staff_id)
