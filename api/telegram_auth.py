"""Mijozlar katalogi (/mijoz) uchun Telegram tekshiruvi.

- initData: @briket_mijoz_bot (TELEGRAM_BOT_TOKEN) yoki @briketborbot (TELEGRAM_BOT_TOKEN_STAFF)
  tokenlaridan biri bilan HMAC-SHA256 (WebAppData) orqali tekshiriladi.
- requestContact javobi (event.response): xuddi shu algoritm bilan imzolangan query string
  (auth_date, contact=<JSON>, hash). contact.user_id initData dagi user.id ga teng bo'lishi shart —
  boshqa odamning kontaktini qayta ishlatib bo'lmaydi.
- Xodim/egasi ruxsat qatlami (auth.py) o'zgarmaydi: u faqat TELEGRAM_BOT_TOKEN_STAFF bilan ishlaydi.

Faqat lokal/test (APP_ENV != production) va birorta bot tokeni sozlanmagan bo'lsa, imzosiz
initData dagi user qabul qilinadi (dev qulayligi). Production'da tokensiz hech narsa qabul qilinmaydi.
"""
import hashlib
import hmac
import json
import re
import time
from urllib.parse import parse_qsl

import config
from auth import INIT_DATA_HEADER, InitDataError

__all__ = ["INIT_DATA_HEADER", "InitDataError", "customer_user_from_request", "verify_contact_response",
           "normalize_phone"]


def _signed_pairs(data: str, tokens: list[str]) -> dict:
    """Imzoni tekshiradi va maydonlarni qaytaradi. Xatoda InitDataError."""
    if not data:
        raise InitDataError("missing")
    pairs = dict(parse_qsl(data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if tokens:
        if not received:
            raise InitDataError("malformed")
        check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        ok = False
        for token in tokens:
            secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
            expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(expected, received.lower()):
                ok = True
                break
        if not ok:
            raise InitDataError("hash_mismatch")
    elif config.is_production():
        raise InitDataError("hash_mismatch")
    # aks holda: dev/test, token yo'q — imzosiz qabul (faqat lokal)
    return pairs


def _check_auth_date(pairs: dict, max_age: int, now: int | None = None) -> None:
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except (ValueError, TypeError):
        raise InitDataError("malformed")
    if auth_date <= 0:
        raise InitDataError("malformed")
    now = int(time.time()) if now is None else now
    if now - auth_date > max_age:
        raise InitDataError("expired")
    if auth_date - now > 60:
        raise InitDataError("malformed")


def verify_customer_init_data(init_data: str, max_age: int | None = None, now: int | None = None) -> dict:
    """Mijoz initData sini tekshiradi, user dict qaytaradi."""
    pairs = _signed_pairs(init_data, config.customer_bot_tokens())
    _check_auth_date(pairs, config.initdata_max_age() if max_age is None else max_age, now)
    try:
        user = json.loads(pairs.get("user", ""))
    except (ValueError, TypeError):
        raise InitDataError("malformed")
    if not isinstance(user, dict) or "id" not in user:
        raise InitDataError("malformed")
    try:
        user["id"] = int(user["id"])
    except (ValueError, TypeError):
        raise InitDataError("malformed")
    return user


def customer_user_from_request(request) -> dict | None:
    """So'rovdagi X-Telegram-Init-Data dan tekshirilgan Telegram user. Yo'q/noto'g'ri bo'lsa None."""
    try:
        return verify_customer_init_data(request.headers.get(INIT_DATA_HEADER, ""))
    except InitDataError:
        return None


def normalize_phone(raw) -> str:
    """Faqat raqamlar, boshida '+'. Masalan '998 90 123 45 67' -> '+998901234567'."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) < 7 or len(digits) > 15:
        raise InitDataError("malformed")
    return "+" + digits


def verify_contact_response(response_str: str, expected_user_id: int, max_age: int | None = None,
                            now: int | None = None) -> dict:
    """Telegram.WebApp.requestContact javobini tekshiradi.

    Qaytaradi: {"phone": "+998...", "user_id": int, "first_name": str, "last_name": str}.
    Xatoda InitDataError (missing | malformed | hash_mismatch | expired | user_mismatch).
    """
    pairs = _signed_pairs(response_str or "", config.customer_bot_tokens())
    _check_auth_date(pairs, config.initdata_max_age() if max_age is None else max_age, now)
    try:
        contact = json.loads(pairs.get("contact", ""))
    except (ValueError, TypeError):
        raise InitDataError("malformed")
    if not isinstance(contact, dict) or "phone_number" not in contact:
        raise InitDataError("malformed")
    try:
        uid = int(contact.get("user_id"))
    except (ValueError, TypeError):
        raise InitDataError("malformed")
    if uid != int(expected_user_id):
        raise InitDataError("user_mismatch")
    return {
        "phone": normalize_phone(contact.get("phone_number")),
        "user_id": uid,
        "first_name": str(contact.get("first_name") or ""),
        "last_name": str(contact.get("last_name") or ""),
    }
