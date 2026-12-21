"""Black Diamond — sozlamalar (env) va vaqt yordamchilari.

Barcha maxfiy qiymatlar (bot tokenlari, baza manzili) faqat muhit o'zgaruvchilaridan
o'qiladi. Kodda hech qanday token, parol yoki baza manzili yozilmaydi.

Vaqt qoidasi:
- Bazada barcha vaqtlar UTC (naive) saqlanadi — utc_now().
- Sana maydonlari (yuk xati sanasi, muddat) Toshkent kuni bo'yicha — tashkent_today().
- Javobda vaqtlar Asia/Tashkent (+05:00) ko'rinishida chiqadi — to_tashkent_iso().
"""
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TASHKENT_TZ = ZoneInfo("Asia/Tashkent")
BASE_DIR = Path(__file__).resolve().parent


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def app_env() -> str:
    return _env("APP_ENV", "development").lower()


def is_production() -> bool:
    return app_env() == "production"


def database_url() -> str:
    """Production'da DATABASE_URL majburiy va PostgreSQL bo'lishi shart.

    Jim SQLite fallback yo'q: production'da URL bo'sh bo'lsa server ishga tushmaydi.
    """
    url = _env("DATABASE_URL")
    if is_production():
        if not url:
            raise RuntimeError(
                "APP_ENV=production bo'lsa DATABASE_URL majburiy (PostgreSQL). "
                "SQLite bilan jimgina ishga tushirish o'chirilgan."
            )
        if url.lower().startswith("sqlite"):
            raise RuntimeError("Productionda SQLite ishlatish taqiqlangan.")
        return url
    return url or f"sqlite:///{BASE_DIR / 'data.db'}"


def owner_telegram_ids() -> set[int]:
    """Egalarning Telegram ID lari (vergul bilan). Bo'sh bo'lsa hech kim egasi emas."""
    ids: set[int] = set()
    for part in _env("ADMIN_TELEGRAM_IDS").split(","):
        part = part.strip()
        if not part:
            continue
        if not part.isdigit():
            raise RuntimeError(f"ADMIN_TELEGRAM_IDS da noto'g'ri qiymat: {part!r}")
        ids.add(int(part))
    return ids


def staff_bot_token() -> str:
    """@briketborbot tokeni — initData tekshiruvi va egaga xabar yuborish uchun.

    Diqqat: bu bot webhooki o'zgartirilmaydi (eski Supabase funksiyasida qoladi).
    """
    return _env("TELEGRAM_BOT_TOKEN_STAFF")


def customer_bot_token() -> str:
    """@briket_mijoz_bot tokeni — /mijoz initData va requestContact imzosini tekshirish,
    mijoz boti webhookiga javob yuborish uchun."""
    return _env("TELEGRAM_BOT_TOKEN")


def customer_bot_tokens() -> list[str]:
    """Mijoz ilovasi uchun tekshiriladigan tokenlar: avval mijoz boti, keyin xodim boti."""
    out: list[str] = []
    for t in (customer_bot_token(), staff_bot_token()):
        if t and t not in out:
            out.append(t)
    return out


def customer_bot_username() -> str:
    return _env("TELEGRAM_CUSTOMER_BOT_USERNAME", "briket_mijoz_bot").lstrip("@") or "briket_mijoz_bot"


def mijoz_webhook_secret() -> str:
    return _env("TELEGRAM_MIJOZ_WEBHOOK_SECRET")


def staff_chat_id() -> str:
    return _env("TELEGRAM_STAFF_CHAT_ID")


def initdata_max_age() -> int:
    try:
        return max(60, int(_env("TELEGRAM_INITDATA_MAX_AGE", "86400")))
    except ValueError:
        return 86400


def public_base_url() -> str:
    """Mini App ning https manzili (tugmalar uchun). Masalan: https://briket.example.uz"""
    return _env("PUBLIC_BASE_URL").rstrip("/")


def cors_origins() -> list[str]:
    default = "" if is_production() else "http://localhost:5173,http://127.0.0.1:5173"
    return [o.strip() for o in _env("CORS_ORIGINS", default).split(",") if o.strip()]


def auto_create_schema() -> bool:
    """Jadvallarni startda yaratish. Productionda sukut bo'yicha o'chiq (init-db buyrug'i orqali)."""
    default = "0" if is_production() else "1"
    return _env("AUTO_CREATE_SCHEMA", default) == "1"


# ---------------------------------------------------------------- vaqt
def utc_now() -> datetime:
    """Bazaga yoziladigan vaqt: UTC, tz-siz (naive)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def tashkent_today():
    """Toshkent vaqti bo'yicha bugungi sana."""
    return datetime.now(TASHKENT_TZ).date()


def to_tashkent_iso(dt: datetime | None) -> str | None:
    """Bazadagi UTC (naive) vaqtni Asia/Tashkent ISO ko'rinishiga o'tkazadi."""
    if dt is None:
        return None
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    return aware.astimezone(TASHKENT_TZ).isoformat(timespec="seconds")
