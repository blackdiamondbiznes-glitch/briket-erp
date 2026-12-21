"""Lokal sinov yordamchisi: Telegram initData hosil qilish (faqat lokal/test, token muhitdan olinadi)."""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode


def make_init_data(bot_token: str, user: dict, auth_date: int | None = None) -> str:
    """Telegram WebApp initData satrini imzolaydi (HMAC-SHA256, WebAppData kaliti)."""
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "AAHdevtools",
        "user": json.dumps(user, separators=(",", ":"), ensure_ascii=False),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)
