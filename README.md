# Black Diamond — briket savdo tizimi

Uchta ilova — bitta ma'lumot bazasi:

| Ilova | Manzil | Kim uchun |
|---|---|---|
| Mijozlar ilovasi | `/mijoz` | Mijozlar — katalog, savat, buyurtmalar, aloqa (`@briket_mijoz_bot`) |
| Yuk xati ilovasi | `/yuk` | Tasdiqlangan xodimlar va egasi (`@briketborbot`) — sotuv/nakladnoy, do'konlar, qarzlar, ulush, eslatmalar, reklama katalogi, egasi kabineti |
| Admin panel | `/admin` | Faqat egasi — Briket ERP (boshqaruv, ishlab chiqarish, ombor, mahsulotlar, sotuv, qarzlar, pul va hisobotlar, sozlamalar) |

Bosh sahifa `/` — oddiy foydalanuvchiga faqat `/mijoz` va `/yuk` ko'rinadi; `/admin` havolasi faqat egasiga ko'rsatiladi.

## Texnologiyalar

- **api/** — Python 3.11+ · FastAPI · SQLAlchemy 2 · PostgreSQL (production, majburiy) / SQLite (faqat lokal sinov)
- **web/** — React 18 · Vite 5 · bitta CSS

## Ishga tushirish

### 1. Backend

```bash
cd api
pip install -r requirements.txt
python cli.py init-db
# Faqat lokal sinov uchun (productionda rad etiladi):
python cli.py seed-demo
uvicorn main:app --host 0.0.0.0 --port 8000
```

Ishlab chiqarishda (`APP_ENV=production`):
- `DATABASE_URL` (PostgreSQL) majburiy — bo'sh bo'lsa server SQLite bilan jimgina ishga tushmaydi.
- Namunaviy ma'lumotlar (`seed-demo`) avtomatik yozilmaydi va productionda rad etiladi.
- Jadvallar `python cli.py init-db` bilan yaratiladi.

### 2. Frontend yig'ish (build)

`web/dist` fayllari git'ga kiritilmaydi (`.gitignore`). Ishga tushirishdan oldin frontend quyidagicha yig'iladi:

```bash
cd web
npm install
npm run build      # web/dist/ yaratiladi — FastAPI uni o'zi tarqatadi
```

Lokal ishlab chiqish uchun: `npm run dev` (`http://localhost:5173`, `/api` so'rovlari 8000-portga proxy qilinadi).

## Muhit o'zgaruvchilari (env)

| Nomi | Tavsif |
|---|---|
| `APP_ENV` | `development` (lokal) yoki `production` (PostgreSQL majburiy) |
| `DATABASE_URL` | PostgreSQL: `postgresql+psycopg://user:pass@host:5432/briket` |
| `TELEGRAM_BOT_TOKEN_STAFF` | `@briketborbot` tokeni — Telegram `initData` imzo tekshiruvi va xabarlar uchun (webhook o'zgartirilmaydi) |
| `ADMIN_TELEGRAM_IDS` | Egasi Telegram ID lari (vergul bilan ajratilgan) |
| `TELEGRAM_STAFF_CHAT_ID` | Xodimlar guruhi chat ID (ixtiyoriy) |
| `TELEGRAM_INITDATA_MAX_AGE` | `initData` yaroqlilik muddati soniyada (sukut `86400`) |
| `PUBLIC_BASE_URL` | Mini App https manzili (Telegram tugmalari uchun) |
| `CORS_ORIGINS` | Ruxsat etilgan manzillar ro'yxati (vergul bilan, `*` emas) |

## Xavfsizlik, kabinetlar va narxlar

- **Kirish va ruxsatlar:** `/yuk` va `/admin` API so'rovlari serverda Telegram `initData` (HMAC-SHA256 + `auth_date`) orqali tekshiriladi. Yangi foydalanuvchi kirish so'rovi yuboradi va egasi tasdiqlamaguncha kira olmaydi.
- **Alohida kabinetlar:** Har bir xodim faqat o'z yuk xatlari, o'zi ishlagan do'konlar, o'z to'lovlari, qarzlari, narxlari, ulushi va eslatmalarini ko'radi.
- **Egasi kabineti:** Faqat `ADMIN_TELEGRAM_IDS` dagi egasiga ochiq: kirish so'rovlari, foydalanuvchilar, barcha kabinetlar, umumiy sotuv/qarz/nusxalash, buyurtmalar, ulush hisobi va mijozlar katalogi narxlari.
- **Narxlar ajratilgan:**
  - Mijozlar katalogi (`/mijoz`) faqat admin belgilagan umumiy narxni ko'rsatadi (`products.base_price` / `optom_price`).
  - Har bir xodim «Mening sotish narxlarim» bo'limida o'z sotish narxini saqlaydi — bu mijozlar katalogiga va boshqa xodimlarga ta'sir qilmaydi.
  - Yuk xati ilovasidagi reklama katalogi va reklama matni foydalanuvchining o'z sotish narxi bilan tuziladi (kiritilmagan bo'lsa admin narxi belgi bilan ko'rsatiladi).
- **Mijoz buyurtmalari:** Buyurtma berilganda `access_token` qaytariladi (serverda SHA-256 hash saqlanadi). «Buyurtmalarim» va bekor qilish faqat shu token (yoki ruxsatli xodim) orqali ishlaydi.
- **Vaqt va raqamlash:** Barcha vaqtlar UTC saqlanadi va `Asia/Tashkent` (+05:00) da ko'rsatiladi. Buyurtma va yuk xati raqamlari atomik `counters` jadvali bilan beriladi.

## Testlar

```bash
cd api
pip install -r requirements-dev.txt
pytest -v
```

## Migratsiya (Briket ERP → Black Diamond)

- Reja va jadval xaritasi: `migration/PLAN.md`.
- Skript: `migration/migrate_erp_to_yuk.py` — sukut dry-run; faqat nusxa bazaga (nishon nomi `copy`, `test` yoki `tmp`).
- Ko'chiriladigan jadvallar: `products`, `yuk_allowed_users`/`agents`, `yuk_access_requests`, `customers`, `waybills`, `waybill_items`, `agent_debt_payments`, `yuk_commission_withdrawals`.
