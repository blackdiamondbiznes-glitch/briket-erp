"""Black Diamond — FastAPI ilovasi.

Ishga tushirish (lokal): cd api && uvicorn main:app --host 0.0.0.0 --port 8000
Production: APP_ENV=production, DATABASE_URL (PostgreSQL), TELEGRAM_BOT_TOKEN_STAFF, ADMIN_TELEGRAM_IDS.
Jadvallar: python cli.py init-db (productionda startda avtomatik yaratilmaydi).
Namunaviy ma'lumot: python cli.py seed-demo (faqat lokal; productionda rad etiladi).
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
import models  # noqa: F401  — jadvallarni ro'yxatga oladi
from database import Base, engine
from product_images import ensure_product_columns
from schema_fix import ensure_customer_schema, ensure_order_columns
from routes_owner import router as owner_router
from routes_public import router as public_router
from routes_yuk import router as yuk_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    if config.auto_create_schema():
        Base.metadata.create_all(bind=engine)
    ensure_product_columns(engine)  # mavjud bazaga image_urls ustunini xavfsiz qo'shadi
    ensure_order_columns(engine)  # orders.map_url / lat / lon ustunlari
    ensure_customer_schema(engine)  # customers jadvali + orders.customer_telegram_id
    yield


app = FastAPI(title="Black Diamond API", version="2.0", lifespan=lifespan)

_origins = config.cors_origins()
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,          # aniq ro'yxat; "*" emas
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "OPTIONS"],
        allow_headers=["Content-Type", "X-Telegram-Init-Data", "X-Order-Token"],
    )

app.include_router(public_router)
app.include_router(yuk_router)
app.include_router(owner_router)

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

if WEB_DIST.exists():
    _ROOT = WEB_DIST.resolve()
    if (_ROOT / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_ROOT / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/") or full_path in ("docs", "redoc", "openapi.json"):
            raise HTTPException(404, "Not found")
        # Yo'l traversal himoyasi: faqat web/dist ichidagi haqiqiy fayllar beriladi.
        # Kodlangan (%2F, ..%2F) yo'llar ham resolve() orqali tekshiriladi.
        try:
            candidate = (_ROOT / full_path).resolve()
            inside = candidate.is_relative_to(_ROOT)
        except (OSError, ValueError):
            inside = False
        if inside and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_ROOT / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def root():
        return {"app": "Black Diamond API", "hint": "Frontend hali build qilinmagan — web/ ichida `npm run build`"}
