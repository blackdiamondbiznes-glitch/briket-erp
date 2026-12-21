"""Testlar uchun: Telegram initData va requestContact javobini haqiqiy HMAC bilan imzolash,
tasdiqlangan mijoz yaratish."""
import hashlib
import hmac
import itertools
import json
import time
from urllib.parse import urlencode

from conftest import TOKEN
from devtools import make_init_data

_ids = itertools.count(800000001)


def sign(fields: dict, token: str = TOKEN) -> str:
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields = dict(fields)
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def cust_hdr(tg_id: int, name: str = "Mijoz", token: str = TOKEN) -> dict:
    return {"X-Telegram-Init-Data": make_init_data(token, {"id": tg_id, "first_name": name,
                                                          "username": f"mijoz{tg_id}"})}


def contact_response(tg_id: int, phone: str = "998901112233", token: str = TOKEN,
                     contact_user_id: int | None = None, auth_date: int | None = None) -> str:
    contact = {"phone_number": phone, "first_name": "Mijoz", "last_name": "Test",
               "user_id": tg_id if contact_user_id is None else contact_user_id}
    return sign({"auth_date": str(int(time.time()) if auth_date is None else auth_date),
                 "contact": json.dumps(contact, separators=(",", ":"))}, token)


def verified_customer(client, tg_id: int | None = None, phone: str = "998901112233") -> tuple[int, dict]:
    """Yangi tasdiqlangan mijoz: (telegram_id, headers)."""
    tg_id = next(_ids) if tg_id is None else tg_id
    h = cust_hdr(tg_id)
    r = client.post("/api/mijoz/verify-contact", headers=h, json={"response": contact_response(tg_id, phone)})
    assert r.status_code == 200, r.text
    return tg_id, h
