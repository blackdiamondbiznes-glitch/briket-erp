"""Telegram xabar yuborish (faqat sendMessage). Webhook bu yerda o'rnatilmaydi.

@briketborbot webhooki eski Supabase funksiyasida qoladi. Shuning uchun egaga yuboriladigan
«Tasdiqlash» / «Rad etish» tugmalari callback emas, web_app tugmalari: ular Mini App ni ochadi,
tasdiqlash esa ilovaning o'zida, egasi tekshiruvidan keyin bajariladi.
Bot tokeni hech qachon logga yozilmaydi.
"""
import json
import logging
import urllib.request

import config

log = logging.getLogger("black-diamond.tg")


def _post(token: str, method: str, payload: dict) -> bool:
    try:
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/{method}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return 200 <= resp.status < 300
    except Exception:  # tarmoq yoki token xatosi — ilova ishlashda davom etadi
        log.warning("Telegram %s yuborilmadi", method)
        return False


def send_message(chat_id, text: str, buttons: list | None = None) -> bool:
    token = config.staff_bot_token()
    if not token or not chat_id:
        return False
    payload: dict = {"chat_id": chat_id, "text": text}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    return _post(token, "sendMessage", payload)


def send_staff_group(text: str, buttons: list | None = None) -> bool:
    chat = config.staff_chat_id()
    return send_message(chat, text, buttons) if chat else False


def order_buttons(order_id: int) -> list | None:
    """«Mijozdan buyurtma» xabari tugmalari. Mini App ichida tegishli amal ochiladi (webhook kerak emas)."""
    base = config.public_base_url()
    if not base.startswith("https://"):
        return None

    def btn(text: str, action: str) -> dict:
        return {"text": text, "web_app": {"url": f"{base}/yuk?buyurtma={order_id}&amal={action}"}}

    return [
        [btn("✅ Qabul qilish", "qabul"), btn("🧾 Yuk xati yaratish", "yuk")],
        [btn("❌ Bekor qilish", "bekor")],
    ]


def access_request_message(req_id: int, full_name: str, username: str, telegram_id: int,
                           when_text: str) -> tuple[str, list | None]:
    """Egaga yuboriladigan kirish so'rovi matni va tugmalari."""
    lines = [
        "🔐 Yangi kirish so'rovi",
        "",
        f"Ism: {full_name or '—'}",
        f"Username: @{username}" if username else "Username: —",
        f"Telegram ID: {telegram_id}",
        f"Vaqt: {when_text}",
    ]
    text = "\n".join(lines)
    base = config.public_base_url()
    if base.startswith("https://"):
        buttons = [[
            {"text": "✅ Tasdiqlash", "web_app": {"url": f"{base}/yuk?ruxsat={req_id}&amal=tasdiqlash"}},
            {"text": "❌ Rad etish", "web_app": {"url": f"{base}/yuk?ruxsat={req_id}&amal=rad"}},
        ]]
        return text, buttons
    text += ("\n\nTugmalar uchun PUBLIC_BASE_URL (https) sozlanmagan. "
             "Tasdiqlashni /yuk ilovasidagi «Egasi kabineti» orqali bajaring.")
    return text, None


def send_customer_message(chat_id, text: str, reply_markup: dict | None = None) -> bool:
    """@briket_mijoz_bot (TELEGRAM_BOT_TOKEN) nomidan xabar. Token yo'q bo'lsa jim o'tkaziladi."""
    token = config.customer_bot_token()
    if not token or not chat_id:
        return False
    payload: dict = {"chat_id": chat_id, "text": text}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return _post(token, "sendMessage", payload)
