#!/usr/bin/env python3
"""Briket ERP (Postgres nusxasi) -> Black Diamond: to'liq ma'lumot ko'chirish va arxivlash.

Jadval xaritasi va ochiq savollar: migration/PLAN.md.

Xavfsizlik qoidalari:
- Sukut: DRY-RUN. Hisobot chiqadi, hech narsa saqlanmaydi (tranzaksiya rollback).
- --apply: faqat INSERT. Mavjud qatorlar o'zgartirilmaydi va o'chirilmaydi.
- Nishon baza nomi so'z bo'yicha 'copy', 'test' yoki 'tmp' bo'lishi shart (substring emas).
  'live', 'prod', 'production' so'zi bo'lsa — rad.
- Manba va nishon bir xil bo'lsa, yoki APP_ENV=production bo'lsa — rad.
- Manba sxemasi ishga tushishdan oldin tekshiriladi; kerakli ustun yo'q bo'lsa to'xtaydi.
- Takroriy ishga tushirish: legacy_map va erp_archive (source_table, source_key) bo'yicha idempotent.
- Qarz farqi bo'lsa --apply to'xtaydi (exit 2). --accept-debt-as-stored: paid_amount saqlanadi,
  qarz = jami − to'langan hisoblanadi (ERP debt_amount e'tiborsiz).
- Manba faqat o'qiladi (SELECT va sxema o'qish).
"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

# Modellarni import qilish uchun. Skript faqat berilgan nishon URL ga ulanadi.
os.environ.setdefault("DATABASE_URL", "sqlite://")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from sqlalchemy import MetaData, Table, create_engine, insert, inspect, select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

import models as m  # noqa: E402
from product_images import (  # noqa: E402
    LEGACY_DEFAULTS, STANDARD_IMAGES, dump_image_list, ensure_product_columns, parse_image_list, standard_gallery,
)

TZ = ZoneInfo("Asia/Tashkent")
SAFE_TARGET_WORDS = {"copy", "test", "tmp"}
UNSAFE_TARGET_WORDS = {"live", "prod", "production"}

# Asosiy majburiy manba jadvallari va ustunlari (schema.sql va migrations 004..015).
SOURCE_REQUIRED = {
    "customers": {"id", "name", "phone", "address", "is_active"},
    "waybills": {"id", "waybill_code", "customer_id", "total_amount", "paid_amount", "debt_amount",
                 "due_date", "created_at", "note"},
    "waybill_items": {"id", "waybill_id", "product_id", "product_name", "quantity", "price", "subtotal"},
    "agent_debt_payments": {"id", "customer_id", "amount", "notes", "applied_to_waybills", "created_at"},
}

# To'g'ridan-to'g'ri Black Diamond jadvallariga ko'chiriladigan qo'shimcha ERP jadvallari.
EXTENDED_DIRECT_TABLES = (
    "products",
    "yuk_allowed_users",
    "agents",
    "yuk_access_requests",
    "agent_access_requests",
    "orders",
    "order_items",
    "yuk_commission_withdrawals",
    "agent_commission_withdrawals",
    "settings",
    "customer_order_notifications",
    "debt_reminders",
    "materials",
    "recipes",
    "batches",
    "expenses",
)

# Black Diamond sxemasida alohida jadvali bo'lmagan ERP jadvallari -> erp_archive jadvaliga saqlanadi.
ARCHIVE_TABLES = (
    "payments",
    "partners",
    "shipments",
    "reyslar",
    "reys_items",
    "packaging",
    "material_movements",
    "payment_allocations",
    "payment_claims",
    "store_credits",
    "agent_commission_events",
    "agent_debt_allocations",
    "customer_map",
    "product_map",
    "archived_rows",
)

SYSTEM_TABLES = {"sqlite_sequence", "alembic_version", "schema_migrations"}

TARGET_REQUIRED = (
    "stores", "yuk_xatlari", "yuk_xati_items", "payments", "legacy_map",
    "products", "erp_archive",
)
COUNT_KEYS = ("stores", "yuk_xatlari", "yuk_xati_items", "payments")

ORDER_STATUS_MAP = {
    "new": "yangi",
    "pending": "yangi",
    "yangi": "yangi",
    "confirmed": "tasdiqlangan",
    "accepted": "tasdiqlangan",
    "processing": "tasdiqlangan",
    "tasdiqlangan": "tasdiqlangan",
    "delivered": "bajarilgan",
    "completed": "bajarilgan",
    "done": "bajarilgan",
    "bajarilgan": "bajarilgan",
    "cancelled": "bekor",
    "canceled": "bekor",
    "bekor": "bekor",
}

BATCH_STATUS_MAP = {
    "active": "tayyorlashda",
    "in_progress": "tayyorlashda",
    "drying": "quritishda",
    "completed": "tayyor",
    "closed": "tayyor",
    "done": "tayyor",
}



# Eski Google Drive rasmlari (Black_Diamond_Briket, 2_SKU) -> standart 4:3 lokal nusxalar
DRIVE_IMAGE_MAP = {
    "1b4Qjq2m1NjvUtIG6FCYKSzcpSix3wm_5": "/img/1kg-umumiy.jpg",
    "1b8XJB0xY9pSWXvCIXeTweBGkxZvRwFEH": "/img/1kg-old.jpg",
    "1sbgSOaNj64_Qd2p_VwZP-Ii1nGcijNN1": "/img/1kg-orqa.jpg",
    "190V-je9n6kN7j8mZDHU_r2kUGkp-or1_": "/img/1kg-oddiy.jpg",
    "1ENXIjeO70DCjMOzkif0xwPuv5HOEKNGK": "/img/1-5kg-umumiy.jpg",
    "1T4HEaBUiVGgWzBKU561ij1wVJ22R1LoX": "/img/1-5kg-old.jpg",
    "1ClmRQJl0y1I8Ci1Zj6fi0sXmktUMf2Ik": "/img/1-5kg-orqa.jpg",
    "191fpYVmOD5WEYc9F1XHw_3z5ASiobKfT": "/img/2kg-umumiy.jpg",
    "1e0uKlUJAMzEhYi_ELqoZaAQjnTydLriJ": "/img/2kg-old.jpg",
    "17uL1FRl6Siuk_iB5NHNDMLLavMfUgvjA": "/img/2kg-orqa.jpg",
    "1HONlGADDLgdJlhhCUqoB_GWSX1WwSkYm": "/img/2kg-oddiy.jpg",
    "1Khue64UNGgKpXUG4wihTTk28tvmW4bxZ": "/img/ochiq-quti.jpg",
    "1ScL7sAWFD4VkREsomoYK59oKL3PwNTb1": "/img/piramida-briket.jpg",
    "1A-Gf1FOkl1jYFyTTIpiXDRg1QscSZSSr": "/img/qadoqlangan-quti.jpg",
}


def drive_image_to_local(image_urls):
    """Eski rasm havola(lar)ida ma'lum Drive fayl ID bo'lsa, uning standart lokal nusxasini qaytaradi."""
    if image_urls is None:
        return None
    if isinstance(image_urls, (list, tuple)):
        text = " ".join(str(u) for u in image_urls)
    else:
        text = str(image_urls)
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                text = " ".join(str(u) for u in parsed)
        except (ValueError, TypeError):
            pass
    # Ro'yxatdagi birinchi tanish rasm asosiy hisoblanadi
    best = None
    for fid, local in DRIVE_IMAGE_MAP.items():
        pos = text.find(fid)
        if pos >= 0 and (best is None or pos < best[0]):
            best = (pos, local)
    return best[1] if best else None


def standard_product_image(weight_kg, name="", image_urls=None):
    """Mahsulot uchun standart 4:3 (1200x900) lokal rasm.

    1) Eski Drive havolasida ma'lum fayl ID bo'lsa — aynan o'sha rasmning standart nusxasi.
    2) Aks holda SKU/nom va og'irlik bo'yicha asosiy rasm.
    """
    local = drive_image_to_local(image_urls)
    if local:
        return local
    label = str(name or "").lower()
    try:
        w = float(weight_kg or 0)
    except (TypeError, ValueError):
        w = 0
    if w <= 0:
        m_ = re.search(r"(\d+(?:[.,]\d+)?)", label)
        if m_:
            w = float(m_.group(1).replace(",", "."))
    if w >= 10 or "pech" in label or "печь" in label:
        return "/img/ochiq-quti.jpg"
    oddiy = "oddiy" in label
    if w >= 1.75:
        return "/img/2kg-oddiy.jpg" if oddiy else "/img/2kg-umumiy.jpg"
    if w >= 1.25:
        return "/img/1-5kg-umumiy.jpg"
    return "/img/1kg-oddiy.jpg" if oddiy else "/img/1kg-umumiy.jpg"


def drive_images_to_local_list(image_urls):
    """Eski image_urls (ro'yxat, JSON, vergul bilan ajratilgan yoki Postgres massivi) dagi BARCHA
    tanish Drive fayl ID larini tartibni saqlab standart lokal rasmlarga aylantiradi."""
    out = []
    for item in parse_image_list(image_urls):
        local = None
        for fid, loc in DRIVE_IMAGE_MAP.items():
            if fid in item:
                local = loc
                break
        if local is None and item in STANDARD_IMAGES:
            local = item  # allaqachon standart lokal rasm
        if local and local not in out:
            out.append(local)
    return out


def standard_product_gallery(weight_kg, name="", image_urls=None):
    """Mahsulot uchun to'liq 3 rasmli galereya (suriladigan).

    - Manbada bir nechta rasm bo'lsa, hammasi (tartibi bilan) olinadi.
    - Olingan rasmlar standart to'plamga tegishli bo'lsa (yoki rasm umuman bo'lmasa), to'plamning
      qolgan rasmlari (old/orqa/umumiy) oxiriga qo'shiladi.
    - Admin bergan nostandart rasm bo'lsa, u o'zgartirilmaydi.
    Birinchi element standard_product_image(...) bilan mos.
    """
    label = str(name or "")
    base = standard_gallery(weight_kg, label)
    mapped = drive_images_to_local_list(image_urls)
    if not mapped:
        first = standard_product_image(weight_kg, label, None)
        return [first] + [u for u in base if u != first]
    canon = [LEGACY_DEFAULTS.get(u, u) for u in mapped]
    if all(c in STANDARD_IMAGES for c in canon):
        # To'plam: manbadagi rasmlar tegishli bo'lgan standart to'plam (aks holda nom/og'irlik bo'yicha)
        pool = set(base)
        if not all(c in pool for c in canon):
            # masalan manba rasmi boshqa variant (oddiy) bo'lsa — o'sha rasm kirgan to'plam
            from product_images import G_1KG, G_1KG_ODDIY, G_15KG, G_2KG, G_2KG_ODDIY, G_PECH
            for g in (G_1KG_ODDIY, G_2KG_ODDIY, G_PECH, G_1KG, G_15KG, G_2KG):
                if all(c in g for c in canon):
                    pool = set(g)
                    base = list(g)
                    break
        out = list(mapped)
        for u in base:
            if u not in canon and u not in out:
                out.append(u)
        return out
    return mapped


def db_name(url: str) -> str:
    u = make_url(url)
    raw = os.path.basename(u.database or "") if u.drivername.startswith("sqlite") else (u.database or "")
    return raw.lower()


def name_words(name: str) -> set:
    return {w for w in re.split(r"[^a-z0-9]+", name.lower()) if w}


def guard(source_url: str, target_url: str) -> None:
    if os.environ.get("APP_ENV", "").lower() == "production":
        raise SystemExit("REFUSED: APP_ENV=production da ishlamaydi")
    if source_url == target_url:
        raise SystemExit("REFUSED: manba va nishon bir xil")
    name = db_name(target_url)
    words = name_words(name)
    if words & UNSAFE_TARGET_WORDS:
        raise SystemExit(f"REFUSED: nishon bazasi nomi '{name}' jonli/production ko'rinishida")
    if not (words & SAFE_TARGET_WORDS):
        raise SystemExit(
            f"REFUSED: nishon bazasi nomi '{name}' — 'copy', 'test' yoki 'tmp' so'zi bo'lishi shart "
            "(jonli bazaga yozishning oldini olish)"
        )


def money(v) -> int:
    return int(round(float(v or 0)))


def tashkent_date(v):
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            v = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            try:
                return date.fromisoformat(s[:10])
            except ValueError:
                return None
    if isinstance(v, datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.astimezone(TZ).date()
    return v if isinstance(v, date) else None


def utc_naive(v):
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            v = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(v, datetime):
        if v.tzinfo is not None:
            return v.astimezone(timezone.utc).replace(tzinfo=None)
        return v
    return None


def waybill_number(code):
    mt = re.search(r"(\d+)\s*$", str(code or ""))
    return int(mt.group(1)) if mt else None


def legacy_key(r) -> str:
    """legacy_map kaliti: legacy_id bor bo'lsa u, aks holda ERP id."""
    lid = r.get("legacy_id")
    return f"legacy:{lid}" if lid not in (None, "") else f"id:{r['id']}"


def json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    return obj


def new_report(apply: bool) -> dict:
    return {
        "mode": "apply" if apply else "dry-run",
        "inserted": {k: 0 for k in COUNT_KEYS},
        "archived": {},
        "skipped": {},
        "not_migrated": {},
        "issues": {
            "no_waybill_number": [], "number_conflict": [], "no_date": [], "debt_mismatch": [],
            "store_missing_for_waybill": [], "qty_not_integer": [], "product_not_linked": 0,
            "payment_non_positive": [], "payment_no_store": [], "method_defaulted": 0,
            "duplicate_phone_groups": [],
        },
        "blocked": False,
        "rolled_back": True,
    }


def schema_check(insp) -> None:
    problems = []
    for table, cols in SOURCE_REQUIRED.items():
        if not insp.has_table(table):
            problems.append(f"{table}: jadval yo'q")
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        absent = sorted(cols - have)
        if absent:
            problems.append(f"{table}: ustun yo'q: {', '.join(absent)}")
    if problems:
        raise SystemExit("REFUSED: manba sxemasi kutilganidek emas — " + "; ".join(problems))


def run(
    source_url,
    target_url,
    apply=False,
    links=None,
    accept_debt=False,
    report_path=None,
    include_extended=True,
) -> dict:
    guard(source_url, target_url)
    prod_links = {int(k): int(v) for k, v in ((links or {}).get("products") or {}).items()}
    rep = new_report(apply)
    src = create_engine(source_url)
    tgt = create_engine(target_url)
    try:
        with tgt.connect() as chk:
            tinsp = inspect(chk)
            missing = [t for t in TARGET_REQUIRED if not tinsp.has_table(t)]
        if missing:
            raise SystemExit(f"Nishon bazada jadval yo'q: {missing}. Avval: cd api && python cli.py init-db")
        if not missing:
            # Eski nishon bazada products.image_urls ustuni bo'lmasa xavfsiz qo'shiladi.
            ensure_product_columns(tgt)
        with src.connect() as sc:
            sinsp = inspect(sc)
            schema_check(sinsp)
            S = {n: Table(n, MetaData(), autoload_with=sc) for n in SOURCE_REQUIRED}
            archive_list: list[str] = []
            if include_extended:
                for n in EXTENDED_DIRECT_TABLES:
                    if sinsp.has_table(n):
                        S[n] = Table(n, MetaData(), autoload_with=sc)
                known_direct = set(SOURCE_REQUIRED) | set(EXTENDED_DIRECT_TABLES)
                for n in ARCHIVE_TABLES:
                    if sinsp.has_table(n):
                        S[n] = Table(n, MetaData(), autoload_with=sc)
                        archive_list.append(n)
                for n in sorted(sinsp.get_table_names()):
                    if n in known_direct or n in archive_list or n in SYSTEM_TABLES:
                        continue
                    S[n] = Table(n, MetaData(), autoload_with=sc)
                    archive_list.append(n)
            else:
                for n in ARCHIVE_TABLES:
                    if sinsp.has_table(n):
                        t = Table(n, MetaData(), autoload_with=sc)
                        rep["not_migrated"][n] = len(sc.execute(select(t)).all())
            with tgt.connect() as tc:
                trans = tc.begin()
                try:
                    _import(sc, tc, S, archive_list, rep, prod_links, accept_debt)
                    rep["blocked"] = bool(rep["issues"]["debt_mismatch"]) and not accept_debt
                    do_commit = apply and not rep["blocked"]
                    rep["rolled_back"] = not do_commit
                    if do_commit:
                        trans.commit()
                    else:
                        trans.rollback()
                except BaseException:
                    trans.rollback()
                    raise
    finally:
        src.dispose()
        tgt.dispose()
    if report_path:
        Path(report_path).write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return rep


def norm_method(v):
    s = str(v or "").strip().lower()
    if s in ("card", "karta", "plastik"):
        return "karta"
    if s in ("cash", "naqd"):
        return "naqd"
    return None


def _import(sc, tc, S, archive_list, rep, prod_links, accept_debt):
    def bump(group, key):
        rep[group][key] = rep[group].get(key, 0) + 1

    def legacy(st, key):
        t = m.LegacyMap.__table__
        return tc.execute(select(t.c.target_id).where(
            t.c.source_table == st, t.c.source_key == key)).scalar()

    def remember(st, key, target_table, target_id):
        tc.execute(insert(m.LegacyMap.__table__).values(
            source_table=st, source_key=key, target_table=target_table, target_id=target_id))

    def archive_row(source_table, key, row_dict):
        at = m.ErpArchive.__table__
        exists = tc.execute(
            select(at.c.id).where(at.c.source_table == source_table, at.c.source_key == key)
        ).first()
        if exists is not None:
            bump("skipped", f"archive_{source_table}_existing")
            return
        tc.execute(insert(at).values(
            source_table=source_table[:80],
            source_key=str(key)[:120],
            payload=json.dumps(json_safe(row_dict), ensure_ascii=False),
        ))
        short = source_table[4:] if source_table.startswith("erp.") else source_table
        bump("archived", short)

    def rows(name):
        t = S[name]
        if "id" in t.c:
            return [dict(r) for r in sc.execute(select(t).order_by(t.c["id"])).mappings()]
        return [dict(r) for r in sc.execute(select(t)).mappings()]

    def parse_tg_id(raw):
        if raw is None:
            return None
        s = str(raw).strip()
        return int(s) if s.isdigit() and int(s) > 0 else None

    # 0a) products -> products
    if "products" in S:
        for r in rows("products"):
            rid, key, st = r["id"], legacy_key(r), "erp.products"
            if int(rid) in prod_links:
                bump("skipped", "products_linked")
                continue
            found = legacy(st, key)
            if found is not None:
                prod_links.setdefault(int(rid), int(found))
                bump("skipped", "products_existing")
                continue
            wkg = float(r.get("weight_kg") or 0)
            w_str = f"{wkg:g} kg".replace(".", ",") if wkg > 0 else ""
            # Eski katalog rasmlari (Google Drive) standart 4:3 shaklga keltirilgan lokal
            # /img/<nom>.jpg fayllariga almashtiriladi: Drive ID bo'yicha aynan o'sha rasm,
            # aks holda SKU/og'irlik bo'yicha asosiy rasm.
            # Admin keyin mahsulotga boshqa rasm (URL) bersa, u saqlanadi.
            label = r.get("sku") or r.get("name") or ""
            gallery = standard_product_gallery(wkg, label, r.get("image_urls"))
            img = gallery[0] if gallery else standard_product_image(wkg, label, r.get("image_urls"))
            price = money(r.get("price"))
            pid = tc.execute(insert(m.Product.__table__).values(
                name=(r.get("sku") or r.get("name") or f"Mahsulot {rid}")[:120],
                weight=w_str[:20],
                weight_kg=wkg or 1.0,
                description=(r.get("description") or ""),
                base_price=price,
                optom_price=price,
                stock=0,
                min_stock=100,
                image=str(img)[:200],
                image_urls=dump_image_list(gallery),
                is_active=bool(r["is_active"]) if r.get("is_active") is not None else True,
            ).returning(m.Product.__table__.c.id)).scalar_one()
            remember(st, key, "products", pid)
            prod_links.setdefault(int(rid), int(pid))
            bump("inserted", "products")

    # 0b) yuk_allowed_users / agents -> staff + yuk_allowed_users
    tg_user_map: dict[int, tuple[int, int | None]] = {}
    agent_map: dict[int, tuple[int, int | None]] = {}

    def ensure_user_from_erp(st_name, key, tg_raw, full_name, username, role="Sotuvchi", approved_at=None):
        tg_id = parse_tg_id(tg_raw)
        if tg_id is None:
            rep["issues"].setdefault("invalid_telegram_id", []).append({"source": st_name, "key": key, "raw": tg_raw})
            return None
        if tg_id in tg_user_map:
            return tg_user_map[tg_id]
        existing = tc.execute(
            select(m.AppUser.__table__.c.id, m.AppUser.__table__.c.staff_id)
            .where(m.AppUser.__table__.c.telegram_id == tg_id)
        ).first()
        if existing is not None:
            pair = (int(existing[0]), int(existing[1]) if existing[1] is not None else None)
            tg_user_map[tg_id] = pair
            bump("skipped", "users_existing")
            return pair
        if legacy(st_name, key) is not None:
            bump("skipped", "users_existing")
            return None
        sid = tc.execute(insert(m.Staff.__table__).values(
            name=(full_name or username or f"Xodim {tg_id}")[:120],
            role=role[:60],
            share_pct=5.0,
            is_active=True,
        ).returning(m.Staff.__table__.c.id)).scalar_one()
        user_vals = dict(
            telegram_id=tg_id,
            username=(username or "")[:64],
            full_name=(full_name or username or f"Xodim {tg_id}")[:160],
            role="xodim",
            status="faol",
            staff_id=sid,
        )
        app_dt = utc_naive(approved_at)
        if app_dt is not None:
            user_vals["approved_at"] = app_dt
        uid = tc.execute(insert(m.AppUser.__table__).values(**user_vals).returning(
            m.AppUser.__table__.c.id)).scalar_one()
        remember(st_name, key, "yuk_allowed_users", uid)
        pair = (int(uid), int(sid))
        tg_user_map[tg_id] = pair
        bump("inserted", "users")
        return pair

    if "yuk_allowed_users" in S:
        for r in rows("yuk_allowed_users"):
            tg_raw = r.get("telegram_id")
            full = (r.get("full_name") or " ".join(p for p in (r.get("first_name"), r.get("last_name")) if p)).strip()
            pair = ensure_user_from_erp(
                "erp.yuk_allowed_users", f"tg:{tg_raw}", tg_raw, full, r.get("username") or "",
                approved_at=r.get("approved_at"),
            )
            if pair is None:
                archive_row("erp.yuk_allowed_users", f"tg:{tg_raw}", r)

    if "agents" in S:
        for r in rows("agents"):
            rid = r["id"]
            key = legacy_key(r)
            status_val = str(r.get("access_status") or "approved").lower()
            if status_val not in ("approved", "active", "faol"):
                archive_row("erp.agents", key, r)
                continue
            pair = ensure_user_from_erp(
                "erp.agents", key, r.get("telegram_id"),
                (r.get("full_name") or "").strip(), r.get("telegram_username") or "",
                role=(r.get("role") or "Sotuvchi"),
            )
            if pair is not None:
                agent_map[int(rid)] = pair
            else:
                archive_row("erp.agents", key, r)

    # 0c) yuk_access_requests & agent_access_requests -> yuk_access_requests
    st_req_map = {"pending": "kutilmoqda", "approved": "tasdiqlangan", "rejected": "rad_etilgan"}

    if "yuk_access_requests" in S:
        for r in rows("yuk_access_requests"):
            tg_raw = r.get("telegram_id")
            tg_id = parse_tg_id(tg_raw)
            key = f"tg:{tg_raw}"
            if tg_id is None:
                rep["issues"].setdefault("invalid_telegram_id", []).append(
                    {"source": "erp.yuk_access_requests", "key": key, "raw": tg_raw})
                archive_row("erp.yuk_access_requests", key, r)
                continue
            if legacy("erp.yuk_access_requests", key) is not None:
                bump("skipped", "access_requests_existing")
                continue
            full = (r.get("full_name") or " ".join(p for p in (r.get("first_name"), r.get("last_name")) if p)).strip()
            vals = dict(
                telegram_id=tg_id,
                username=(r.get("username") or "")[:64],
                full_name=full[:160],
                status=st_req_map.get(str(r.get("status") or "pending").lower(), "kutilmoqda"),
                owner_notified=bool(r.get("notified_at")),
            )
            if utc_naive(r.get("created_at")):
                vals["created_at"] = utc_naive(r.get("created_at"))
            if utc_naive(r.get("decided_at")):
                vals["decided_at"] = utc_naive(r.get("decided_at"))
            req_id = tc.execute(insert(m.AccessRequest.__table__).values(**vals).returning(
                m.AccessRequest.__table__.c.id)).scalar_one()
            remember("erp.yuk_access_requests", key, "yuk_access_requests", req_id)
            bump("inserted", "access_requests")

    if "agent_access_requests" in S:
        for r in rows("agent_access_requests"):
            tg_raw = r.get("telegram_id")
            tg_id = parse_tg_id(tg_raw)
            key = legacy_key(r)
            if tg_id is None:
                rep["issues"].setdefault("invalid_telegram_id", []).append(
                    {"source": "erp.agent_access_requests", "key": key, "raw": tg_raw})
                archive_row("erp.agent_access_requests", key, r)
                continue
            if legacy("erp.agent_access_requests", key) is not None:
                bump("skipped", "access_requests_existing")
                continue
            vals = dict(
                telegram_id=tg_id,
                username=(r.get("telegram_username") or "")[:64],
                full_name=(r.get("full_name") or "")[:160],
                status=st_req_map.get(str(r.get("status") or "pending").lower(), "kutilmoqda"),
                owner_notified=bool(r.get("notify_message_id")),
            )
            if utc_naive(r.get("created_at")):
                vals["created_at"] = utc_naive(r.get("created_at"))
            if utc_naive(r.get("decided_at")):
                vals["decided_at"] = utc_naive(r.get("decided_at"))
            req_id = tc.execute(insert(m.AccessRequest.__table__).values(**vals).returning(
                m.AccessRequest.__table__.c.id)).scalar_one()
            remember("erp.agent_access_requests", key, "yuk_access_requests", req_id)
            bump("inserted", "access_requests")

    # 1) customers -> stores (shu jumladan latitude/longitude -> map_url)
    cust_store, cust_name, cust_addr, phone_groups = {}, {}, {}, {}
    for r in rows("customers"):
        rid, key, st = r["id"], legacy_key(r), "erp.customers"
        cust_name[rid] = (r.get("name") or "").strip()
        cust_addr[rid] = (r.get("address") or "").strip()
        ph = re.sub(r"\D", "", r.get("phone") or "")
        if ph:
            phone_groups.setdefault(ph, []).append(rid)
        found = legacy(st, key)
        if found is not None:
            cust_store[rid] = found
            bump("skipped", "stores_existing")
            continue
        lat, lng = r.get("latitude"), r.get("longitude")
        map_url = f"https://maps.google.com/?q={float(lat)},{float(lng)}"[:300] if (lat is not None and lng is not None) else ""
        sid = tc.execute(insert(m.Store.__table__).values(
            name=(cust_name[rid] or "Noma'lum")[:120],
            phone=(r.get("phone") or "")[:40],
            address=cust_addr[rid][:240],
            map_url=map_url,
            is_active=bool(r["is_active"]) if r.get("is_active") is not None else True,
        ).returning(m.Store.__table__.c.id)).scalar_one()
        remember(st, key, "stores", sid)
        cust_store[rid] = sid
        bump("inserted", "stores")
    rep["issues"]["duplicate_phone_groups"] = [v for v in phone_groups.values() if len(v) > 1]

    # 1b) orders & order_items -> orders & order_items
    order_map: dict[int, int] = {}
    if "orders" in S:
        used_order_codes = set()
        for r in rows("orders"):
            rid, key, st = r["id"], legacy_key(r), "erp.orders"
            found = legacy(st, key)
            if found is not None:
                order_map[int(rid)] = int(found)
                bump("skipped", "orders_existing")
                continue
            code_raw = r.get("order_code")
            num = waybill_number(code_raw)
            if num is None:
                rep["issues"].setdefault("no_order_number", []).append({"erp_id": rid, "code": code_raw})
                archive_row(st, key, r)
                continue
            taken = tc.execute(select(m.Order.__table__.c.id).where(m.Order.__table__.c.code == num)).first()
            if num in used_order_codes or taken is not None:
                rep["issues"].setdefault("order_number_conflict", []).append(
                    {"erp_id": rid, "code": code_raw, "number": num})
                archive_row(st, key, r)
                continue
            cid = r.get("customer_id")
            cname = (r.get("customer_name") or r.get("partner_name") or (cust_name.get(cid) if cid is not None else "") or "Mijoz").strip()
            addr = (cust_addr.get(cid, "") if cid is not None else "")
            note_parts = [f"ERP {code_raw}"]
            if r.get("note"):
                note_parts.append(str(r["note"]))
            if r.get("admin_note"):
                note_parts.append(f"Admin: {r['admin_note']}")
            raw_status = str(r.get("status") or "yangi").strip().lower()
            o_vals = dict(
                code=num,
                customer_name=cname[:120],
                phone=(r.get("phone") or "")[:40],
                address=addr[:300],
                note=" · ".join(note_parts),
                total=money(r.get("total_amount")),
                status=ORDER_STATUS_MAP.get(raw_status, raw_status[:30]),
                access_token_hash=None,
            )
            odt = utc_naive(r.get("ordered_at")) or utc_naive(r.get("created_at"))
            if odt is not None:
                o_vals["created_at"] = odt
            oid = tc.execute(insert(m.Order.__table__).values(**o_vals).returning(
                m.Order.__table__.c.id)).scalar_one()
            used_order_codes.add(num)
            remember(st, key, "orders", oid)
            order_map[int(rid)] = int(oid)
            bump("inserted", "orders")

    if "order_items" in S:
        for r in rows("order_items"):
            rid, key, st = r["id"], legacy_key(r), "erp.order_items"
            parent = order_map.get(int(r["order_id"])) if r.get("order_id") is not None else None
            if parent is None:
                bump("skipped", "order_items_no_parent")
                archive_row(st, key, r)
                continue
            if legacy(st, key) is not None:
                bump("skipped", "order_items_existing")
                continue
            qty_raw = float(r.get("qty") or 0)
            if qty_raw != int(qty_raw):
                rep["issues"]["qty_not_integer"].append({"erp_order_item_id": rid, "qty": qty_raw})
            ours = None
            epid = r.get("product_id")
            if epid is not None:
                cand = prod_links.get(int(epid))
                if cand is not None and tc.execute(
                        select(m.Product.__table__.c.id).where(m.Product.__table__.c.id == cand)).first():
                    ours = cand
            oi_id = tc.execute(insert(m.OrderItem.__table__).values(
                order_id=parent,
                product_id=ours,
                name=(r.get("sku") or "")[:120],
                weight="",
                qty=int(round(qty_raw)),
                price=money(r.get("unit_price")),
                line_total=money(r.get("line_total")),
            ).returning(m.OrderItem.__table__.c.id)).scalar_one()
            remember(st, key, "order_items", oi_id)
            bump("inserted", "order_items")

    # 2) waybills -> yuk_xatlari
    yx_of, used_numbers = {}, {}
    used_source_orders: set[int] = set()
    for r in rows("waybills"):
        rid, key, st = r["id"], legacy_key(r), "erp.waybills"
        found = legacy(st, key)
        if found is not None:
            yx_of[rid] = found
            bump("skipped", "yuk_xatlari_existing")
            continue
        code = r.get("waybill_code")
        num = waybill_number(code)
        if num is None:
            rep["issues"]["no_waybill_number"].append({"erp_id": rid, "code": code})
            continue
        taken = tc.execute(select(m.YukXati.__table__.c.id).where(m.YukXati.__table__.c.number == num)).first()
        if num in used_numbers or taken is not None:
            rep["issues"]["number_conflict"].append({"erp_id": rid, "code": code, "number": num})
            continue
        sale = tashkent_date(r.get("sale_date")) or tashkent_date(r.get("created_at"))
        if sale is None:
            rep["issues"]["no_date"].append({"erp_id": rid, "code": code})
            continue
        total = money(r.get("total_amount"))
        paid = money(r.get("paid_amount"))
        erp_debt = money(r.get("debt_amount"))
        if total - paid != erp_debt:
            rep["issues"]["debt_mismatch"].append(
                {"erp_id": rid, "code": code, "total": total, "paid": paid, "erp_debt": erp_debt,
                 "computed": total - paid})
        cid = r.get("customer_id")
        store_id = cust_store.get(cid) if cid is not None else None
        if cid is not None and store_id is None:
            rep["issues"]["store_missing_for_waybill"].append({"erp_id": rid, "customer_id": cid})
        note = f"ERP {code}" + (f" · {r.get('note')}" if r.get("note") else "")
        creator_pair = None
        creator_tg = parse_tg_id(r.get("created_by_telegram_id"))
        if creator_tg is not None and creator_tg in tg_user_map:
            creator_pair = tg_user_map[creator_tg]
        elif r.get("agent_id") is not None and int(r["agent_id"]) in agent_map:
            creator_pair = agent_map[int(r["agent_id"])]
        yx_user_id = creator_pair[0] if creator_pair else None
        yx_staff_id = creator_pair[1] if creator_pair else None
        src_ord = None
        erp_oid = r.get("order_id")
        if erp_oid is not None and int(erp_oid) in order_map:
            cand_oid = order_map[int(erp_oid)]
            already = cand_oid in used_source_orders or tc.execute(
                select(m.YukXati.__table__.c.id).where(m.YukXati.__table__.c.source_order_id == cand_oid)
            ).first() is not None
            if not already:
                src_ord = cand_oid
                used_source_orders.add(cand_oid)
        yid = tc.execute(insert(m.YukXati.__table__).values(
            number=num, date=sale, store_id=store_id,
            customer_name=(cust_name.get(cid, "") if cid is not None else "")[:120],
            staff_id=yx_staff_id, created_by_user_id=yx_user_id, payment_type="naqd",
            total=total, paid=paid, paid_by_user_id=None,
            due_date=r.get("due_date") if total - paid > 0 else None,
            note=note, source_order_id=src_ord,
        ).returning(m.YukXati.__table__.c.id)).scalar_one()
        used_numbers[num] = rid
        remember(st, key, "yuk_xatlari", yid)
        yx_of[rid] = yid
        bump("inserted", "yuk_xatlari")

    # 3) waybill_items -> yuk_xati_items
    for r in rows("waybill_items"):
        rid, key, st = r["id"], legacy_key(r), "erp.waybill_items"
        parent = yx_of.get(r.get("waybill_id"))
        if parent is None:
            bump("skipped", "waybill_items_no_parent")
            continue
        if legacy(st, key) is not None:
            bump("skipped", "waybill_items_existing")
            continue
        qty_raw = float(r.get("quantity") or 0)
        if qty_raw != int(qty_raw):
            rep["issues"]["qty_not_integer"].append({"erp_id": rid, "qty": qty_raw})
        ours = None
        epid = r.get("product_id")
        if epid is not None:
            cand = prod_links.get(int(epid))
            if cand is not None and tc.execute(
                    select(m.Product.__table__.c.id).where(m.Product.__table__.c.id == cand)).first():
                ours = cand
            else:
                rep["issues"]["product_not_linked"] += 1
        iid = tc.execute(insert(m.YukXatiItem.__table__).values(
            yuk_xati_id=parent, product_id=ours, name=(r.get("product_name") or "")[:120], weight="",
            qty=int(round(qty_raw)), price=money(r.get("price")), line_total=money(r.get("subtotal")),
        ).returning(m.YukXatiItem.__table__.c.id)).scalar_one()
        remember(st, key, "yuk_xati_items", iid)
        bump("inserted", "yuk_xati_items")

    # 4) agent_debt_payments -> payments (applied=False: ERP paid_amount allaqachon hisobga olingan)
    #    To'lov usuli: agent_debt_payments da method ustuni yo'q. Usul ERP `payments` jadvalida saqlanadi.
    #    Moslik: (a) agent_debt_allocations va payment_allocations bir xil yuk xatiga bir xil summa bilan bog'langan,
    #    (b) bir xil mijoz + summa + Toshkent kuni. Faqat yagona usul topilsa ishlatiladi.
    erp_pays = rows("payments") if "payments" in S else []
    erp_pay_by_id = {int(p["id"]): p for p in erp_pays if p.get("id") is not None}
    alloc_by_wb: dict[int, list[tuple[int, int]]] = {}
    if "payment_allocations" in S:
        for a in rows("payment_allocations"):
            if a.get("waybill_id") is None or a.get("payment_id") is None:
                continue
            alloc_by_wb.setdefault(int(a["waybill_id"]), []).append((int(a["payment_id"]), money(a.get("amount"))))
    debt_alloc_by_pay: dict[int, list[tuple[int, int]]] = {}
    if "agent_debt_allocations" in S:
        for a in rows("agent_debt_allocations"):
            if a.get("debt_payment_id") is None or a.get("waybill_id") is None:
                continue
            debt_alloc_by_pay.setdefault(int(a["debt_payment_id"]), []).append(
                (int(a["waybill_id"]), money(a.get("amount"))))
    matched_erp_pay_ids: set[int] = set()
    rep["issues"].setdefault("method_from_erp_payments", 0)
    rep["issues"].setdefault("method_unknown", [])

    def debt_payment_method(r):
        if r.get("method") not in (None, ""):
            mm = norm_method(r.get("method"))
            if mm:
                return mm, set()
        rid = int(r["id"])
        cands: set[int] = set()
        for wb, amt in debt_alloc_by_pay.get(rid, []):
            for pid, a_amt in alloc_by_wb.get(wb, []):
                if a_amt == amt:
                    cands.add(pid)
        if not cands:
            d = tashkent_date(r.get("created_at"))
            amt = money(r.get("amount"))
            for p in erp_pays:
                if (p.get("customer_id") is not None and r.get("customer_id") is not None
                        and int(p["customer_id"]) == int(r["customer_id"]) and money(p.get("amount")) == amt
                        and tashkent_date(p.get("paid_at") or p.get("created_at")) == d):
                    cands.add(int(p["id"]))
        methods = {norm_method(erp_pay_by_id[c].get("method")) for c in cands if c in erp_pay_by_id}
        methods.discard(None)
        if len(methods) == 1:
            return methods.pop(), cands
        return None, cands

    for r in rows("agent_debt_payments"):
        rid, key, st = r["id"], legacy_key(r), "erp.agent_debt_payments"
        # Mos kelgan ERP payments qayta yozilmasligi uchun (takroriy ishga tushirishda ham)
        _, cands_all = debt_payment_method(r)
        matched_erp_pay_ids |= set(cands_all)
        if legacy(st, key) is not None:
            bump("skipped", "payments_existing")
            continue
        amount = money(r.get("amount"))
        if amount <= 0:
            rep["issues"]["payment_non_positive"].append({"erp_id": rid, "amount": amount})
            continue
        cid = r.get("customer_id")
        if cid is None or cust_store.get(cid) is None:
            rep["issues"]["payment_no_store"].append({"erp_id": rid, "customer_id": cid})
            continue
        when = tashkent_date(r.get("created_at"))
        if when is None:
            rep["issues"]["no_date"].append({"erp_id": rid, "payment": True})
            continue
        meth, _ = debt_payment_method(r)
        if meth:
            rep["issues"]["method_from_erp_payments"] += 1
        else:
            meth = "naqd"
            rep["issues"]["method_defaulted"] += 1
        apair = agent_map.get(int(r["agent_id"])) if r.get("agent_id") is not None else None
        pid = tc.execute(insert(m.Payment.__table__).values(
            store_id=cust_store[cid], amount=amount, method=meth, date=when,
            note=(r.get("notes") or "")[:240],
            staff_id=apair[1] if apair else None,
            user_id=apair[0] if apair else None,
            applied=False,
        ).returning(m.Payment.__table__.c.id)).scalar_one()
        remember(st, key, "payments", pid)
        bump("inserted", "payments")

    # 5) yuk_commission_withdrawals & agent_commission_withdrawals -> ulush_withdrawals
    if "yuk_commission_withdrawals" in S:
        for r in rows("yuk_commission_withdrawals"):
            rid, key, st = r["id"], legacy_key(r), "erp.yuk_commission_withdrawals"
            if legacy(st, key) is not None:
                bump("skipped", "ulush_withdrawals_existing")
                continue
            amount = money(r.get("amount"))
            if amount <= 0:
                rep["issues"].setdefault("ulush_non_positive", []).append({"erp_id": rid, "amount": amount})
                archive_row(st, key, r)
                continue
            tg_id = parse_tg_id(r.get("created_by_telegram_id"))
            pair = tg_user_map.get(tg_id) if tg_id is not None else None
            if not pair or not pair[1]:
                rep["issues"].setdefault("ulush_no_staff", []).append(
                    {"source": st, "erp_id": rid, "telegram_id": r.get("created_by_telegram_id")})
                archive_row(st, key, r)
                continue
            when = tashkent_date(r.get("taken_on")) or tashkent_date(r.get("created_at"))
            uw_vals = {"staff_id": pair[1], "amount": amount, "method": "naqd", "date": when, "user_id": pair[0]}
            wid = tc.execute(insert(m.UlushWithdrawal.__table__).values(**uw_vals).returning(
                m.UlushWithdrawal.__table__.c.id)).scalar_one()
            remember(st, key, "ulush_withdrawals", wid)
            bump("inserted", "ulush_withdrawals")

    if "agent_commission_withdrawals" in S:
        for r in rows("agent_commission_withdrawals"):
            rid, key, st = r["id"], legacy_key(r), "erp.agent_commission_withdrawals"
            if legacy(st, key) is not None:
                bump("skipped", "ulush_withdrawals_existing")
                continue
            amount = money(r.get("amount"))
            if amount <= 0:
                rep["issues"].setdefault("ulush_non_positive", []).append({"source": st, "erp_id": rid, "amount": amount})
                archive_row(st, key, r)
                continue
            aid = r.get("agent_id")
            pair = agent_map.get(int(aid)) if aid is not None else None
            if not pair or not pair[1]:
                rep["issues"].setdefault("ulush_no_staff", []).append({"source": st, "erp_id": rid, "agent_id": aid})
                archive_row(st, key, r)
                continue
            when = tashkent_date(r.get("created_at"))
            uw_vals = {"staff_id": pair[1], "amount": amount, "method": "naqd", "date": when, "user_id": pair[0]}
            wid = tc.execute(insert(m.UlushWithdrawal.__table__).values(**uw_vals).returning(
                m.UlushWithdrawal.__table__.c.id)).scalar_one()
            remember(st, key, "ulush_withdrawals", wid)
            bump("inserted", "ulush_withdrawals")

    # 6) settings -> settings (mavjud kalitlar o'zgartirilmaydi)
    if "settings" in S:
        for r in rows("settings"):
            skey = str(r.get("key") or "").strip()[:80]
            if not skey:
                continue
            exists = tc.execute(select(m.Setting.__table__.c.key).where(m.Setting.__table__.c.key == skey)).first()
            if exists is not None:
                bump("skipped", "settings_existing")
                continue
            tc.execute(insert(m.Setting.__table__).values(key=skey, value=str(r.get("value") or "")))
            bump("inserted", "settings")

    # 7) customer_order_notifications & debt_reminders -> notifications
    if "customer_order_notifications" in S:
        notif_st = {"sent": "sent", "pending": "new", "failed": "new"}
        for r in rows("customer_order_notifications"):
            rid, key, st = r["id"], legacy_key(r), "erp.customer_order_notifications"
            if legacy(st, key) is not None:
                bump("skipped", "notifications_existing")
                continue
            erp_oid = r.get("order_id")
            bd_oid = order_map.get(int(erp_oid)) if erp_oid is not None else None
            tg_id = parse_tg_id(r.get("telegram_id"))
            pair = tg_user_map.get(tg_id) if tg_id is not None else None
            vals = dict(
                kind="order",
                title=f"Buyurtma #{erp_oid}"[:200],
                body=f"Telegram {r.get('telegram_id')} · {r.get('status') or 'pending'}"
                     + (f" · {r.get('error_message')}" if r.get("error_message") else ""),
                order_id=bd_oid,
                status=notif_st.get(str(r.get("status") or "pending").lower(), "new"),
                staff_id=pair[1] if pair else None,
            )
            ndt = utc_naive(r.get("sent_at")) or utc_naive(r.get("created_at"))
            if ndt is not None:
                vals["created_at"] = ndt
            nid = tc.execute(insert(m.Notification.__table__).values(**vals).returning(
                m.Notification.__table__.c.id)).scalar_one()
            remember(st, key, "notifications", nid)
            bump("inserted", "notifications")

    if "debt_reminders" in S:
        for r in rows("debt_reminders"):
            rid, key, st = r["id"], legacy_key(r), "erp.debt_reminders"
            if legacy(st, key) is not None:
                bump("skipped", "notifications_existing")
                continue
            cid = r.get("customer_id")
            cname = cust_name.get(cid, f"Mijoz #{cid}") if cid is not None else "Mijoz"
            vals = dict(
                kind="reminder",
                title=f"Qarz eslatmasi ({r.get('kind') or 'due'}): {cname}"[:200],
                body=f"ERP yuk xati #{r.get('waybill_id')} · mijoz #{cid} · holat: {r.get('status') or 'sent'}",
                order_id=None,
                status="sent" if str(r.get("status") or "sent").lower() == "sent" else "new",
                staff_id=None,
            )
            ndt = utc_naive(r.get("sent_at"))
            if ndt is not None:
                vals["created_at"] = ndt
            nid = tc.execute(insert(m.Notification.__table__).values(**vals).returning(
                m.Notification.__table__.c.id)).scalar_one()
            remember(st, key, "notifications", nid)
            bump("inserted", "notifications")

    # 8) materials -> raw_materials
    mat_names: dict[int, tuple[str, str]] = {}
    mat_delta: dict[int, float] = {}
    if "material_movements" in S:
        for mv in rows("material_movements"):
            if mv.get("material_id") is None:
                continue
            q = float(mv.get("qty") or 0)
            sign = -1.0 if str(mv.get("movement_type") or "").strip().lower() == "out" else 1.0
            mat_delta[int(mv["material_id"])] = mat_delta.get(int(mv["material_id"]), 0.0) + sign * q
    if "materials" in S:
        for r in rows("materials"):
            rid, key, st = r["id"], legacy_key(r), "erp.materials"
            mname = (r.get("name") or f"Xomashyo {rid}").strip()
            munit = (r.get("unit") or "kg").strip()
            mat_names[int(rid)] = (mname, munit)
            if legacy(st, key) is not None:
                bump("skipped", "raw_materials_existing")
                continue
            note_parts = []
            if r.get("note"):
                note_parts.append(str(r["note"]))
            if r.get("price") and float(r["price"]) > 0:
                note_parts.append(f"Narx: {money(r['price'])}")
            # ERP qoldig'i = initial_stock + kirim − chiqim (material_movements)
            bal = float(r.get("initial_stock") or 0) + mat_delta.get(int(rid), 0.0)
            mid = tc.execute(insert(m.RawMaterial.__table__).values(
                name=mname[:120],
                qty=bal,
                unit=munit[:20],
                note=" · ".join(note_parts)[:120],
            ).returning(m.RawMaterial.__table__.c.id)).scalar_one()
            remember(st, key, "raw_materials", mid)
            bump("inserted", "raw_materials")

    # 9) recipes -> recipes (mahsulot bo'yicha jamlanadi; aniq sonli qatorlar erp_archive ga ham saqlanadi)
    if "recipes" in S:
        grouped: dict[int, list[str]] = {}
        for r in rows("recipes"):
            rid, key = r["id"], legacy_key(r)
            archive_row("erp.recipes", key, r)
            epid = r.get("product_id")
            if epid is None:
                continue
            emid = r.get("material_id")
            mname, munit = mat_names.get(int(emid), (f"Xomashyo #{emid}", "")) if emid is not None else ("Xomashyo", "")
            qty_s = f"{float(r.get('qty') or 0):g}"
            grouped.setdefault(int(epid), []).append(f"{mname}: {qty_s} {munit}".strip())
        for epid, parts in grouped.items():
            bd_pid = prod_links.get(epid)
            if bd_pid is None:
                continue
            rkey = f"product:{epid}"
            if legacy("erp.recipes_product", rkey) is not None:
                bump("skipped", "recipes_existing")
                continue
            rec_id = tc.execute(insert(m.Recipe.__table__).values(
                product_id=bd_pid,
                composition="; ".join(parts)[:240],
            ).returning(m.Recipe.__table__.c.id)).scalar_one()
            remember("erp.recipes_product", rkey, "recipes", rec_id)
            bump("inserted", "recipes")

    # 10) batches -> batches (packaging orqali mahsulotga bog'lanadi; mahsulot topilmasa arxivlanadi)
    if "batches" in S:
        batch_prod: dict[int, int] = {}
        if "packaging" in S:
            for pr in rows("packaging"):
                bid, epid = pr.get("batch_id"), pr.get("product_id")
                if bid is not None and epid is not None and int(bid) not in batch_prod:
                    if int(epid) in prod_links:
                        batch_prod[int(bid)] = prod_links[int(epid)]
        fallback_pid = next(iter(prod_links.values()), None)
        if fallback_pid is None:
            fallback_pid = tc.execute(select(m.Product.__table__.c.id).limit(1)).scalar()
        for r in rows("batches"):
            rid, key, st = r["id"], legacy_key(r), "erp.batches"
            if legacy(st, key) is not None:
                bump("skipped", "batches_existing")
                continue
            bd_pid = batch_prod.get(int(rid), fallback_pid)
            if bd_pid is None:
                archive_row(st, key, r)
                continue
            b_status = str(r.get("status") or "active").lower()
            qty_val = int(round(float(r.get("bags_count") or r.get("estimated_kg") or 0)))
            packed_val = int(round(float(r.get("packed_kg") or 0)))
            bdate = tashkent_date(r.get("created_at")) or date.today()
            bid_new = tc.execute(insert(m.Batch.__table__).values(
                code=(r.get("batch_code") or f"B-{rid}")[:20],
                date=bdate,
                product_id=bd_pid,
                qty=qty_val,
                packed=packed_val,
                status=BATCH_STATUS_MAP.get(b_status, b_status[:30]),
                note=(r.get("note") or "")[:240],
            ).returning(m.Batch.__table__.c.id)).scalar_one()
            remember(st, key, "batches", bid_new)
            bump("inserted", "batches")

    # 11) expenses -> expenses
    if "expenses" in S:
        for r in rows("expenses"):
            rid, key, st = r["id"], legacy_key(r), "erp.expenses"
            if legacy(st, key) is not None:
                bump("skipped", "expenses_existing")
                continue
            edate = tashkent_date(r.get("expense_date")) or tashkent_date(r.get("created_at")) or date.today()
            cat = (r.get("category") or "Boshqa").strip()
            title = (r.get("note") or cat).strip()
            eid = tc.execute(insert(m.Expense.__table__).values(
                date=edate,
                category=cat[:60],
                title=title[:160],
                amount=money(r.get("amount")),
            ).returning(m.Expense.__table__.c.id)).scalar_one()
            remember(st, key, "expenses", eid)
            bump("inserted", "expenses")

    # 11b) ERP payments (usuli bor: cash/card) -> payments tarixiy yozuv (applied=False).
    #      agent_debt_payments bilan mos kelganlari (yuqorida) qayta yozilmaydi — ikki marta hisoblanmaydi.
    #      Qaytarish (reversal), musbat bo'lmagan, do'koni aniqlanmagan (masalan faqat partner/diler) to'lovlar
    #      faqat erp_archive da qoladi.
    if erp_pays:
        alloc_cust_by_pay: dict[int, set[int]] = {}
        if "payment_allocations" in S and "waybills" in S:
            wb_cust = {int(w["id"]): w.get("customer_id") for w in rows("waybills")}
            for a in rows("payment_allocations"):
                if a.get("payment_id") is None or a.get("waybill_id") is None:
                    continue
                cid_ = wb_cust.get(int(a["waybill_id"]))
                if cid_ is not None:
                    alloc_cust_by_pay.setdefault(int(a["payment_id"]), set()).add(int(cid_))
        reversed_ids = {int(p["reverses_payment_id"]) for p in erp_pays if p.get("reverses_payment_id") is not None}
        adp_rows = rows("agent_debt_payments")
        for p in erp_pays:
            pid_erp = int(p["id"])
            key, st = legacy_key(p), "erp.payments"
            if legacy(st, key) is not None:
                bump("skipped", "erp_payments_existing")
                continue
            if pid_erp in matched_erp_pay_ids:
                bump("skipped", "erp_payments_same_as_debt_payment")
                continue
            kind = str(p.get("kind") or "collection").lower()
            amount = money(p.get("amount"))
            if amount <= 0 or p.get("reverses_payment_id") is not None or kind == "reversal" or pid_erp in reversed_ids:
                bump("skipped", "erp_payments_reversal_or_non_positive_archive_only")
                continue
            cid = p.get("customer_id")
            if cid is None:
                cs = alloc_cust_by_pay.get(pid_erp, set())
                cid = next(iter(cs)) if len(cs) == 1 else None
            if cid is None and p.get("order_id") is not None and "orders" in S:
                for o in rows("orders"):
                    if int(o["id"]) == int(p["order_id"]):
                        cid = o.get("customer_id")
                        break
            if cid is None or cust_store.get(int(cid)) is None:
                bump("skipped", "erp_payments_no_store_archive_only")
                continue
            when = tashkent_date(p.get("paid_at")) or tashkent_date(p.get("created_at"))
            if when is None:
                bump("skipped", "erp_payments_no_date_archive_only")
                continue
            # Ehtimoliy dublikat: bir xil mijoz, summa va kun bo'yicha agent_debt_payments bor, lekin moslik aniqlanmagan
            dup = any(a.get("customer_id") is not None and int(a["customer_id"]) == int(cid)
                      and money(a.get("amount")) == amount and tashkent_date(a.get("created_at")) == when
                      for a in adp_rows)
            if dup:
                bump("skipped", "erp_payments_possible_duplicate_archive_only")
                rep["issues"].setdefault("erp_payment_possible_duplicate", []).append({"erp_id": pid_erp})
                continue
            meth = norm_method(p.get("method"))
            if meth is None:
                meth = "naqd"
                rep["issues"]["method_unknown"].append({"erp_payment_id": pid_erp, "method": p.get("method")})
            tg = parse_tg_id(p.get("created_by_telegram_id"))
            pair = tg_user_map.get(tg) if tg is not None else None
            note = (f"ERP to'lov #{pid_erp}" + (f" · {p.get('note')}" if p.get("note") else ""))[:240]
            new_id = tc.execute(insert(m.Payment.__table__).values(
                store_id=cust_store[int(cid)], amount=amount, method=meth, date=when, note=note,
                staff_id=pair[1] if pair else None, user_id=pair[0] if pair else None, applied=False,
            ).returning(m.Payment.__table__.c.id)).scalar_one()
            remember(st, key, "payments", new_id)
            bump("inserted", "erp_payments_history")

    # 12) To'g'ridan-to'g'ri jadvali bo'lmagan ERP jadvallari -> erp_archive (100% saqlanadi)
    for tname in archive_list:
        for idx, r in enumerate(rows(tname), start=1):
            if "id" in r or r.get("legacy_id") not in (None, ""):
                akey = legacy_key(r)
            elif "key" in r:
                akey = f"key:{r['key']}"
            else:
                akey = f"row:{idx}"
            archive_row(f"erp.{tname}", akey, r)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Briket ERP -> Black Diamond (sukut: dry-run, to'liq ko'chirish; faqat nusxa baza)")
    ap.add_argument("--source", required=True, help="ERP nusxasi (faqat o'qiladi)")
    ap.add_argument("--target", required=True, help="Black Diamond nusxasi (nomi copy/test/tmp so'zi bilan)")
    ap.add_argument("--apply", action="store_true", help="haqiqatan yozish (sukut: dry-run)")
    ap.add_argument("--links", help='JSON: {"products": {"<erp id>": <bd id>}}')
    ap.add_argument("--accept-debt-as-stored", action="store_true",
                    help="ERP debt_amount farq qilsa ham paid_amount saqlanadi; qarz = jami − to'langan")
    ap.add_argument("--report", help="JSON hisobot yo'li")
    ap.add_argument("--include-extended", action="store_true", default=True,
                    help="to'liq ko'chirish va arxivlash (sukut bo'yicha yoqilgan)")
    ap.add_argument("--core-only", action="store_true",
                    help="faqat 4 asosiy jadvalni ko'chirish (customers, waybills, waybill_items, agent_debt_payments)")
    a = ap.parse_args(argv)
    links = json.loads(Path(a.links).read_text(encoding="utf-8")) if a.links else None
    rep = run(a.source, a.target, apply=a.apply, links=links, accept_debt=a.accept_debt_as_stored,
              report_path=a.report, include_extended=not a.core_only)
    print(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    return 2 if (rep["blocked"] and a.apply) else 0


if __name__ == "__main__":
    sys.exit(main())
