"""Mahsulot rasmlari galereyasi (image_urls) uchun umumiy yordamchilar.

- products.image — asosiy (birinchi) rasm, eski mijozlar uchun saqlanadi.
- products.image_urls — JSON matn: barcha rasmlar ro'yxati (suriladigan galereya).
- image har doim image_urls[0] bilan sinxron.
"""
import json
import re

from sqlalchemy import inspect, text

MAX_GALLERY = 12
MAX_URL_LEN = 500

LEGACY_DEFAULTS = {"/img/b1.jpg": "/img/1kg-umumiy.jpg", "/img/b2.jpg": "/img/1-5kg-umumiy.jpg",
                   "/img/b3.jpg": "/img/2kg-umumiy.jpg"}

G_1KG = ["/img/1kg-umumiy.jpg", "/img/1kg-old.jpg", "/img/1kg-orqa.jpg"]
G_1KG_ODDIY = ["/img/1kg-oddiy.jpg", "/img/1kg-old.jpg", "/img/1kg-orqa.jpg"]
G_15KG = ["/img/1-5kg-umumiy.jpg", "/img/1-5kg-old.jpg", "/img/1-5kg-orqa.jpg"]
G_2KG = ["/img/2kg-umumiy.jpg", "/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]
G_2KG_ODDIY = ["/img/2kg-oddiy.jpg", "/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]
G_PECH = ["/img/ochiq-quti.jpg", "/img/piramida-briket.jpg", "/img/qadoqlangan-quti.jpg"]
STANDARD_IMAGES = set(G_1KG + G_1KG_ODDIY + G_15KG + G_2KG + G_2KG_ODDIY + G_PECH) | set(LEGACY_DEFAULTS)


def standard_gallery(weight_kg, name="") -> list[str]:
    """SKU/nom va og'irlik bo'yicha standart 3 rasmli galereya (umumiy/old/orqa)."""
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
        return list(G_PECH)
    oddiy = "oddiy" in label
    if w >= 1.75:
        return list(G_2KG_ODDIY if oddiy else G_2KG)
    if w >= 1.25:
        return list(G_15KG)
    return list(G_1KG_ODDIY if oddiy else G_1KG)


def parse_image_list(value) -> list[str]:
    """JSON massiv, vergul bilan ajratilgan matn, Postgres massiv ko'rinishi yoki ro'yxat -> URL lar ro'yxati."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = [str(u) for u in value]
    else:
        s = str(value).strip()
        if not s:
            return []
        items = None
        if s[0] in "[{":
            try:
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    items = [str(u) for u in parsed]
            except (ValueError, TypeError):
                pass
            if items is None and s[0] == "{" and s[-1] == "}":
                # Postgres TEXT[] matn ko'rinishi: {a,b}
                items = [x.strip().strip('"') for x in s[1:-1].split(",")]
        if items is None:
            items = [x for x in re.split(r"[,\n;]+", s)]
    out = []
    for u in items:
        u = (u or "").strip()
        if u and u not in out:
            out.append(u[:MAX_URL_LEN])
    return out[:MAX_GALLERY]


def dump_image_list(urls) -> str:
    return json.dumps(list(urls), ensure_ascii=False)


def product_gallery(p) -> list[str]:
    """Mahsulot galereyasi: image_urls bo'lsa u, aks holda [image]. Birinchi element = image."""
    urls = parse_image_list(getattr(p, "image_urls", None))
    img = (p.image or "").strip()
    if not urls:
        return [img] if img else []
    if img and urls[0] != img:
        urls = [img] + [u for u in urls if u != img]
    return urls


def resolve_images(image=None, image_urls=None, default="/img/b1.jpg") -> tuple[str, list[str]]:
    """Yaratish/tahrirlashda (image, image_urls) ni sinxronlaydi."""
    urls = parse_image_list(image_urls) if image_urls is not None else []
    img = (image or "").strip()
    if urls:
        if img and img != urls[0] and image is not None and image_urls is None:
            urls = [img]
        return urls[0], urls
    img = img or default
    return img, [img]


def ensure_product_columns(engine) -> list[str]:
    """Mavjud bazani xavfsiz yangilaydi: products.image_urls ustuni bo'lmasa qo'shadi va to'ldiradi.

    SQLite va PostgreSQL da ishlaydi; mavjud yozuvlar o'chirilmaydi. Qo'shilgan ustunlar nomini qaytaradi.
    """
    added = []
    insp = inspect(engine)
    if not insp.has_table("products"):
        return added
    cols = {c["name"] for c in insp.get_columns("products")}
    if "image_urls" not in cols:
        with engine.begin() as conn:
            try:
                conn.execute(text("ALTER TABLE products ADD COLUMN image_urls TEXT"))
                added.append("image_urls")
            except Exception:  # parallel ishga tushishda ustun allaqachon qo'shilgan bo'lishi mumkin
                cols2 = {c["name"] for c in inspect(engine).get_columns("products")}
                if "image_urls" not in cols2:
                    raise
    backfill_galleries(engine)
    return added


def backfill_galleries(engine) -> int:
    """image_urls bo'sh mahsulotlarga galereya yozadi.

    Standart (eski loyihadan olingan) rasmli mahsulotlarga SKU/og'irlik bo'yicha 3 rasmli to'plam,
    boshqa (admin bergan) rasmga esa faqat [image]. Mavjud image o'zgarmaydi.
    """
    n = 0
    with engine.begin() as conn:
        rows = conn.execute(text(
            "SELECT id, name, weight, weight_kg, image, image_urls FROM products")).mappings().all()
        for r in rows:
            if parse_image_list(r["image_urls"]):
                continue
            img = (r["image"] or "").strip()
            canon = LEGACY_DEFAULTS.get(img, img)
            gallery = standard_gallery(r["weight_kg"], f"{r['name'] or ''} {r['weight'] or ''}")
            if canon in gallery:
                urls = [img] + [u for u in gallery if u != canon]
            elif img:
                urls = [img]
            else:
                urls = gallery
            conn.execute(text("UPDATE products SET image_urls = :u WHERE id = :id"),
                         {"u": dump_image_list(urls), "id": r["id"]})
            n += 1
    return n
