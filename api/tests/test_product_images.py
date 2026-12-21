"""Mahsulot rasmlari: asl Drive rasmlarining standart 4:3 nusxalari, statik fayllar va migratsiya moslashuvi."""
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "migration"))

import migrate_erp_to_yuk as mig  # noqa: E402

IMG_DIR = ROOT / "web" / "public" / "img"

REAL = [
    "1kg-umumiy.jpg", "1kg-old.jpg", "1kg-orqa.jpg", "1kg-oddiy.jpg",
    "1-5kg-umumiy.jpg", "1-5kg-old.jpg", "1-5kg-orqa.jpg",
    "2kg-umumiy.jpg", "2kg-old.jpg", "2kg-orqa.jpg", "2kg-oddiy.jpg",
    "ochiq-quti.jpg", "piramida-briket.jpg", "qadoqlangan-quti.jpg",
]
LEGACY = {"b1.jpg": "1kg-umumiy.jpg", "b2.jpg": "1-5kg-umumiy.jpg", "b3.jpg": "2kg-umumiy.jpg"}
ALL = REAL + list(LEGACY)


def _jpeg_size(path):
    data = path.read_bytes()
    assert data[:2] == b"\xff\xd8", "JPEG emas"
    i = 2
    while i < len(data):
        assert data[i] == 0xFF
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        seg = struct.unpack(">H", data[i + 2:i + 4])[0]
        i += 2 + seg
    raise AssertionError("o'lcham topilmadi")


def test_standard_images_exist_and_are_4x3():
    for name in ALL:
        p = IMG_DIR / name
        assert p.exists(), name
        w, h = _jpeg_size(p)
        assert (w, h) == (1200, 900), (name, w, h)
        assert abs(w / h - 4 / 3) < 1e-6


def test_legacy_defaults_are_real_photos():
    for old, real in LEGACY.items():
        assert (IMG_DIR / old).read_bytes() == (IMG_DIR / real).read_bytes(), old


def test_standard_images_have_no_black_edges():
    try:
        from PIL import Image
    except ImportError:
        return
    for name in ALL:
        im = Image.open(IMG_DIR / name).convert("RGB")
        w, h = im.size
        edges = [im.getpixel((x, 0)) for x in range(0, w, 20)] + [im.getpixel((x, h - 1)) for x in range(0, w, 20)]
        edges += [im.getpixel((0, y)) for y in range(0, h, 20)] + [im.getpixel((w - 1, y)) for y in range(0, h, 20)]
        assert all(min(px) > 200 for px in edges), name


def test_standard_images_served(client):
    for name in ALL:
        r = client.get(f"/img/{name}")
        assert r.status_code == 200, (name, r.status_code)
        assert r.headers["content-type"].startswith("image/")


def test_seed_products_use_standard_images(client, demo):
    items = client.get("/api/catalog").json()
    items = items.get("products", items) if isinstance(items, dict) else items
    imgs = {p["image"] for p in items}
    assert imgs <= {"/img/" + n for n in ALL}


def test_migration_maps_weights_to_standard_images():
    assert mig.standard_product_image(1.0) == "/img/1kg-umumiy.jpg"
    assert mig.standard_product_image(1.5) == "/img/1-5kg-umumiy.jpg"
    assert mig.standard_product_image(2.0) == "/img/2kg-umumiy.jpg"
    assert mig.standard_product_image(0, "2kg Starter") == "/img/2kg-umumiy.jpg"
    assert mig.standard_product_image(None, "1,5 kg") == "/img/1-5kg-umumiy.jpg"
    assert mig.standard_product_image(1.0, "1kg Oddiy") == "/img/1kg-oddiy.jpg"
    assert mig.standard_product_image(1.0, "1kg Starter") == "/img/1kg-umumiy.jpg"
    assert mig.standard_product_image(1.0, "1kg Aktivator") == "/img/1kg-umumiy.jpg"
    assert mig.standard_product_image(1.5, "1.5kg Aktivator") == "/img/1-5kg-umumiy.jpg"
    assert mig.standard_product_image(2.0, "2kg Oddiy") == "/img/2kg-oddiy.jpg"
    assert mig.standard_product_image(16.0, "16kg Pech briket") == "/img/ochiq-quti.jpg"
    assert mig.standard_product_image(0, "Pech briket") == "/img/ochiq-quti.jpg"


def test_migration_maps_drive_ids_to_exact_images():
    for fid, local in mig.DRIVE_IMAGE_MAP.items():
        url = f"https://drive.google.com/uc?id={fid}"
        assert mig.standard_product_image(1.0, "boshqa", url) == local
        assert mig.standard_product_image(1.0, "boshqa", [url]) == local
        assert mig.standard_product_image(1.0, "boshqa", '["' + url + '"]') == local
        assert (IMG_DIR / local.rsplit("/", 1)[1]).exists(), local
    assert len(mig.DRIVE_IMAGE_MAP) == 14
    first = '["https://drive.google.com/uc?id=17uL1FRl6Siuk_iB5NHNDMLLavMfUgvjA", "https://drive.google.com/uc?id=1e0uKlUJAMzEhYi_ELqoZaAQjnTydLriJ"]'
    assert mig.standard_product_image(2.0, "2kg Starter", first) == "/img/2kg-orqa.jpg"
    assert mig.standard_product_image(2.0, "2kg Oddiy", "https://example.com/x.jpg") == "/img/2kg-oddiy.jpg"


# ------------------------------------------------------------------ galereya (image_urls)
from sqlalchemy import create_engine, inspect, text  # noqa: E402

from product_images import ensure_product_columns, parse_image_list  # noqa: E402

G1 = ["/img/1kg-umumiy.jpg", "/img/1kg-old.jpg", "/img/1kg-orqa.jpg"]
G15 = ["/img/1-5kg-umumiy.jpg", "/img/1-5kg-old.jpg", "/img/1-5kg-orqa.jpg"]
G2 = ["/img/2kg-umumiy.jpg", "/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]


def _drive(fid):
    return f"https://drive.google.com/uc?id={fid}"


def test_seed_products_have_three_photo_gallery(client, demo):
    items = client.get("/api/catalog").json()["products"]
    assert [p["image_urls"] for p in items] == [G1, G15, G2]
    for p in items:
        assert p["image"] == p["image_urls"][0]


def test_gallery_round_trip_create_and_patch(client, demo):
    from conftest import OWNER
    r = client.post("/api/products", headers=OWNER, json={
        "name": "2kg Starter", "weight": "2 kg", "weight_kg": 2,
        "image_urls": ["/img/2kg-umumiy.jpg", "/img/2kg-old.jpg", "/img/2kg-orqa.jpg"],
    })
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["image"] == "/img/2kg-umumiy.jpg" and p["image_urls"] == G2
    pid = p["id"]

    # Tartibni o'zgartirish: birinchi rasm asosiy bo'ladi
    r = client.patch(f"/api/products/{pid}", headers=OWNER,
                     json={"image_urls": ["/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]})
    assert r.status_code == 200, r.text
    assert r.json()["image"] == "/img/2kg-old.jpg"
    assert r.json()["image_urls"] == ["/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]

    got = {x["id"]: x for x in client.get("/api/products", headers=OWNER).json()["products"]}[pid]
    assert got["image_urls"] == ["/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]
    rek = {x["id"]: x for x in client.get("/api/reklama", headers=OWNER).json()["products"]}[pid]
    assert rek["image_urls"] == ["/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]


def test_backward_compatible_single_image(client, demo):
    from conftest import OWNER
    # Eski mijoz faqat image yuboradi
    r = client.post("/api/products", headers=OWNER, json={"name": "Eski", "image": "/img/1kg-oddiy.jpg"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["image"] == "/img/1kg-oddiy.jpg" and p["image_urls"] == ["/img/1kg-oddiy.jpg"]
    pid = p["id"]
    # image_url nomi ham qabul qilinadi
    r = client.post("/api/products", headers=OWNER, json={"name": "Eski2", "image_url": "/img/2kg-oddiy.jpg"})
    assert r.json()["image_urls"] == ["/img/2kg-oddiy.jpg"]

    # Galereyali mahsulotda faqat image o'zgartirilsa (o'sha rasm) qolganlari saqlanadi
    first = client.get("/api/catalog").json()["products"][0]
    r = client.patch(f"/api/products/{first['id']}", headers=OWNER, json={"image": first["image"]})
    assert r.json()["image_urls"] == G1
    # Narx o'zgarishi rasmlarga tegmaydi
    r = client.patch(f"/api/products/{first['id']}", headers=OWNER, json={"base_price": 4600})
    assert r.json()["image_urls"] == G1
    # Boshqa bitta rasm berilsa — galereya shu bitta rasm
    r = client.patch(f"/api/products/{pid}", headers=OWNER, json={"image": "/img/1kg-orqa.jpg"})
    assert r.json()["image"] == "/img/1kg-orqa.jpg" and r.json()["image_urls"] == ["/img/1kg-orqa.jpg"]


def test_worker_cannot_change_gallery(client, demo):
    from conftest import approve_worker
    w = approve_worker(client, 900000555)
    r = client.patch("/api/products/1", headers=w, json={"image_urls": ["/img/1kg-old.jpg"]})
    assert r.status_code == 403


def test_parse_image_list_formats():
    assert parse_image_list('["a", "b"]') == ["a", "b"]
    assert parse_image_list("a, b") == ["a", "b"]
    assert parse_image_list(["a", "b", "a"]) == ["a", "b"]
    assert parse_image_list("{/img/x.jpg,/img/y.jpg}") == ["/img/x.jpg", "/img/y.jpg"]
    assert parse_image_list(None) == []


def test_upgrade_existing_db_adds_image_urls(tmp_path):
    db = tmp_path / "old_copy.db"
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE products (id INTEGER PRIMARY KEY, name VARCHAR(120), weight VARCHAR(20),"
                          " weight_kg FLOAT, image VARCHAR(200))")
        c.exec_driver_sql("INSERT INTO products VALUES (1,'Klassik briket','1 kg',1,'/img/b1.jpg'),"
                          "(2,'1kg Oddiy','1 kg',1,'/img/1kg-oddiy.jpg'),"
                          "(3,'16kg Pech briket','16 kg',16,'/img/ochiq-quti.jpg'),"
                          "(4,'Maxsus','1 kg',1,'https://example.com/a.jpg')")
    assert ensure_product_columns(eng) == ["image_urls"]
    assert ensure_product_columns(eng) == []  # takroriy ishga tushirish xavfsiz
    assert "image_urls" in {c["name"] for c in inspect(eng).get_columns("products")}
    with eng.connect() as c:
        rows = {r[0]: (r[1], parse_image_list(r[2])) for r in c.execute(text("SELECT id, image, image_urls FROM products"))}
    assert rows[1] == ("/img/b1.jpg", ["/img/b1.jpg", "/img/1kg-old.jpg", "/img/1kg-orqa.jpg"])
    assert rows[2][1] == ["/img/1kg-oddiy.jpg", "/img/1kg-old.jpg", "/img/1kg-orqa.jpg"]
    assert rows[3][1] == ["/img/ochiq-quti.jpg", "/img/piramida-briket.jpg", "/img/qadoqlangan-quti.jpg"]
    assert rows[4][1] == ["https://example.com/a.jpg"]
    eng.dispose()


def test_migration_gallery_sets():
    g = mig.standard_product_gallery
    assert g(1.0, "1kg Starter") == G1
    assert g(2.0, "2kg Starter") == G2
    assert g(1.5, "1.5kg Aktivator") == G15
    assert g(1.0, "1kg Oddiy") == ["/img/1kg-oddiy.jpg", "/img/1kg-old.jpg", "/img/1kg-orqa.jpg"]
    assert g(2.0, "2kg Oddiy") == ["/img/2kg-oddiy.jpg", "/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]
    assert g(16.0, "16kg Pech briket") == ["/img/ochiq-quti.jpg", "/img/piramida-briket.jpg", "/img/qadoqlangan-quti.jpg"]
    assert g(1.0, "1kg Aktivator") == G1


def test_migration_maps_all_drive_ids_in_list():
    ids_2kg = ["191fpYVmOD5WEYc9F1XHw_3z5ASiobKfT", "1e0uKlUJAMzEhYi_ELqoZaAQjnTydLriJ", "17uL1FRl6Siuk_iB5NHNDMLLavMfUgvjA"]
    urls = [_drive(i) for i in ids_2kg]
    assert mig.drive_images_to_local_list(urls) == G2                     # Postgres TEXT[] -> list
    assert mig.drive_images_to_local_list(__import__("json").dumps(urls)) == G2   # JSON matn
    assert mig.drive_images_to_local_list(", ".join(urls)) == G2          # vergul bilan
    assert mig.drive_images_to_local_list("{" + ",".join(urls) + "}") == G2  # Postgres massiv matni
    assert mig.standard_product_gallery(2.0, "2kg Starter", urls) == G2
    # Manbada faqat bitta rasm bo'lsa ham to'liq to'plam
    assert mig.standard_product_gallery(2.0, "2kg Starter", [urls[2]]) == ["/img/2kg-orqa.jpg", "/img/2kg-umumiy.jpg", "/img/2kg-old.jpg"]
    pech = [_drive("1A-Gf1FOkl1jYFyTTIpiXDRg1QscSZSSr"), _drive("1Khue64UNGgKpXUG4wihTTk28tvmW4bxZ")]
    assert mig.standard_product_gallery(16.0, "16kg Pech briket", pech) == [
        "/img/qadoqlangan-quti.jpg", "/img/ochiq-quti.jpg", "/img/piramida-briket.jpg"]
    # Noma'lum tashqi havola — nom/og'irlik bo'yicha standart to'plam
    assert mig.standard_product_gallery(2.0, "2kg Oddiy", "https://example.com/x.jpg") == [
        "/img/2kg-oddiy.jpg", "/img/2kg-old.jpg", "/img/2kg-orqa.jpg"]
