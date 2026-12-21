"""Demo ma'lumotlar (faqat lokal sinov). Dizayndagi raqamlar bilan izchil; sanalar bugundan hisoblanadi.

Productionda rad etiladi (config.is_production). Xodimlar nomi namunaviy: «Namunaviy sotuvchi A» va h.k.
Telegram ID lar (900000001..) haqiqiy emas — faqat lokal kirish sinovi uchun.
"""
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

import config
import models as m
from config import tashkent_today, utc_now
from product_images import dump_image_list, standard_gallery
from texts import order_text

DEMO_TG_IDS = {"sotuvchi_a": 900000001, "sotuvchi_b": 900000002, "ishlab_chiqarish": 900000003}


def seed_demo(db: Session) -> bool:
    if config.is_production():
        raise RuntimeError("Productionda namunaviy ma'lumot yozilmaydi.")
    if db.scalar(select(m.Product).limit(1)):
        return False

    today = tashkent_today()
    now = utc_now()
    d = lambda off: today + timedelta(days=off)

    products = [
        m.Product(name="Klassik briket", weight="1 kg", weight_kg=1.0,
                  description="Presslangan ko'mir briket. Bir tekis va uzoq yonadi, kam kul qoldiradi. Gulxan, mangal va tandir uchun qulay o'lcham.",
                  base_price=4500, optom_price=3900, stock=240, min_stock=100, image="/img/1kg-umumiy.jpg",
                  image_urls=dump_image_list(standard_gallery(1.0, "Klassik briket"))),
        m.Product(name="Standart briket", weight="1,5 kg", weight_kg=1.5,
                  description="Zich presslangan briket. Uzoq issiq saqlaydi, katta hajmda tejamkor.",
                  base_price=6500, optom_price=5700, stock=180, min_stock=100, image="/img/1-5kg-umumiy.jpg",
                  image_urls=dump_image_list(standard_gallery(1.5, "Standart briket"))),
        m.Product(name="Premium briket", weight="2 kg", weight_kg=2.0,
                  description="Yirik o'lchamli premium briket. Gulxan, tandir va uzoq yonish uchun.",
                  base_price=8500, optom_price=7500, stock=96, min_stock=100, image="/img/2kg-umumiy.jpg",
                  image_urls=dump_image_list(standard_gallery(2.0, "Premium briket"))),
    ]
    db.add_all(products)
    db.flush()
    P = products

    def store(name, phone, address):
        return m.Store(name=name, phone=phone, address=address,
                       map_url="https://maps.google.com/?q=" + quote(address))

    stores = [
        store("Guliston Market", "+998 91 555 44 33", "Yunusobod, 4-kvartal, 17-uy"),
        store("Chorsu Do'kon", "+998 93 222 11 00", "Oloy bozori, 3-qator"),
        store("Yangi Bozor №4", "+998 90 777 66 55", "Sergeli, Yangi bozor"),
        store("UzAuto Market", "+998 71 205 44 11", "Yashnobod, Temur ko'chasi, 5-uy"),
        store("Olmazor Savdo", "+998 95 810 20 20", "Olmazor, Beruniy ko'chasi, 32-uy"),
        store("Farg'ona Baza", "+998 73 244 77 88", "Farg'ona sh., Mustaqillik ko'chasi, 8-uy"),
    ]
    db.add_all(stores)
    db.flush()
    GUL, CHO, YAB, UZA, OLM, FAR = stores

    # Namunaviy xodimlar — haqiqiy shaxslar emas. Kirish uchun AppUser (faol) bog'langan.
    staff = [
        m.Staff(name="Namunaviy sotuvchi A", role="Sotuvchi", share_pct=5),
        m.Staff(name="Namunaviy sotuvchi B", role="Sotuvchi", share_pct=5),
        m.Staff(name="Namunaviy ishlab chiqarish", role="Ishlab chiqarish", share_pct=0),
    ]
    db.add_all(staff)
    db.flush()
    S1, S2, S3 = staff
    for key, s in zip(("sotuvchi_a", "sotuvchi_b", "ishlab_chiqarish"), staff):
        db.add(m.AppUser(telegram_id=DEMO_TG_IDS[key], username=f"namuna_{key}",
                         full_name=s.name, role="xodim", status="faol", staff_id=s.id,
                         approved_at=now))

    settings = {
        "company_name": "Black Diamond MChJ",
        "company_phone": "+998 71 200 00 00",
        "company_telegram": "@blackdiamond_uz",
        "company_address": "Toshkent sh., Sergeli tumani, 14-uy",
        "hours_week": "Dush–Shan: 8:00–18:00",
        "hours_sun": "Yakshanba: 9:00–15:00",
        "map_url": "https://maps.google.com/?q=Toshkent+Sergeli+14",
        "card_type": "Humo",
        "card_number": "8600 0000 0000 0000",
        "card_holder": "Namuna karta egasi",
        "optom_threshold": "100",
        "reminder_time": "09:00",
        "catalog_url": "",
        "bot_customer": "@briket_mijoz_bot",
        "bot_staff": "@briketborbot",
    }
    db.add_all([m.Setting(key=k, value=v) for k, v in settings.items()])

    def add_yx(number, yx_date, store_, items, paid, due_off, pay, staff_, note=""):
        total = sum(q * pr for _, q, pr in items)
        yx = m.YukXati(number=number, date=yx_date, store_id=store_.id, staff_id=staff_.id,
                       payment_type=pay, total=total, paid=paid,
                       due_date=d(due_off) if due_off is not None else None, note=note)
        db.add(yx)
        db.flush()
        for pi, q, pr in items:
            p = P[pi]
            db.add(m.YukXatiItem(yuk_xati_id=yx.id, product_id=p.id, name=p.name, weight=p.weight,
                                 qty=q, price=pr, line_total=q * pr))
        return yx

    # Guliston Market — jami 4 250 000 / to'langan 3 100 000 / qarz 1 150 000
    add_yx(109, d(-53), GUL, [(0, 100, 4000), (2, 50, 8000)], 800000, None, "naqd", S1)
    add_yx(116, d(-40), GUL, [(1, 100, 6200)], 620000, None, "naqd", S1)
    add_yx(122, d(-31), GUL, [(2, 100, 8500), (0, 84, 4500)], 350000, 5, "naqd", S1)
    add_yx(133, d(-17), GUL, [(0, 100, 4100)], 410000, None, "karta", S1)
    add_yx(138, d(-8), GUL, [(2, 40, 8500), (0, 40, 4500)], 520000, None, "naqd", S1)
    add_yx(142, d(-1), GUL, [(0, 120, 3900), (2, 24, 8500)], 400000, 5, "naqd", S1,
           note="Optom narx 100+ dona uchun qo'llandi")
    # Chorsu Do'kon — qarzsiz
    add_yx(111, d(-48), CHO, [(2, 80, 8500), (1, 70, 6000)], 1100000, None, "karta", S1)
    add_yx(124, d(-28), CHO, [(2, 80, 8500), (0, 60, 5000)], 980000, None, "naqd", S1)
    add_yx(130, d(-11), CHO, [(0, 70, 5000)], 350000, None, "naqd", S1)
    add_yx(141, d(-1), CHO, [(0, 82, 5000)], 410000, None, "naqd", S2)
    # Yangi Bozor №4 — muddati o'tgan qarz
    add_yx(118, d(-36), YAB, [(1, 100, 6200)], 620000, None, "karta", S1)
    add_yx(126, d(-24), YAB, [(2, 80, 8500)], 680000, None, "naqd", S1)
    add_yx(139, d(-4), YAB, [(1, 100, 5700), (0, 20, 4500)], 0, -2, "naqd", S1)
    # UzAuto Market
    add_yx(140, d(-2), UZA, [(2, 120, 8500), (0, 44, 5000)], 900000, 2, "karta", S1)
    # Olmazor Savdo
    add_yx(123, d(-33), OLM, [(2, 200, 8500), (1, 100, 7000)], 2400000, None, "karta", S1)
    add_yx(135, d(-3), OLM, [(2, 400, 8500), (1, 100, 6000)], 0, 7, "naqd", S1)
    # Farg'ona Baza
    add_yx(128, d(-10), FAR, [(0, 600, 5000)], 3000000, None, "karta", S1)
    add_yx(136, d(-5), FAR, [(2, 600, 8500), (1, 200, 7500)], 0, 16, "karta", S1)
    add_yx(143, d(0), FAR, [(2, 500, 8500)], 4250000, None, "karta", S1, note="Bugungi sotuv")

    threshold_v = 100

    def add_order(code, name, phone, address, note, pairs, status, created):
        order = m.Order(code=code, customer_name=name, phone=phone, address=address, note=note,
                        status=status, created_at=created, total=0)
        db.add(order)
        db.flush()
        rows, total = [], 0
        for pi, q in pairs:
            p = P[pi]
            price = p.optom_price if q >= threshold_v else p.base_price
            lt = q * price
            total += lt
            db.add(m.OrderItem(order_id=order.id, product_id=p.id, name=p.name, weight=p.weight,
                               qty=q, price=price, line_total=lt))
            rows.append(dict(name=p.name, weight=p.weight, qty=q, price=price, line_total=lt))
        order.total = total
        return order, rows

    o1024, r1024 = add_order(1024, "Namuna mijoz 1", "+998 90 000 00 01", "Namuna manzil, 1-uy",
                             "Ertalab 10:00 gacha yetkazib bering", [(0, 40), (2, 12)], "yangi",
                             now - timedelta(hours=2))
    add_order(1023, "Namuna mijoz 2", "+998 90 000 00 02", "Namuna manzil, 2-uy", "",
              [(0, 30)], "qabul_qilindi", now - timedelta(days=2))
    add_order(1022, "Namuna mijoz 3", "+998 90 000 00 03", "Namuna manzil, 3-uy", "",
              [(1, 60)], "yetkazilmoqda", now - timedelta(days=5))
    add_order(1021, "Namuna mijoz 4", "+998 90 000 00 04", "Namuna manzil, 4-uy", "",
              [(1, 60), (0, 12)], "yetkazildi", now - timedelta(days=8))
    add_order(1018, "Namuna mijoz 5", "+998 90 000 00 05", "Namuna manzil, 5-uy", "",
              [(2, 10)], "bekor", now - timedelta(days=15))

    db.add(m.Notification(
        kind="order", title=f"🛒 Mijozdan buyurtma — № {o1024.code}",
        body=order_text(o1024.code, o1024.customer_name, o1024.phone, o1024.address, r1024, o1024.total, o1024.note),
        order_id=o1024.id, status="new", created_at=now - timedelta(hours=2)))

    db.add_all([
        m.UlushWithdrawal(staff_id=S1.id, amount=600000, method="naqd", date=d(-6)),
        m.UlushWithdrawal(staff_id=S1.id, amount=600000, method="karta", date=d(-19)),
    ])

    db.add_all([
        m.RawMaterial(name="Ko'mir kukuni", qty=12.4, unit="t"),
        m.RawMaterial(name="Bog'lovchi (kraxmal)", qty=1.2, unit="t"),
        m.RawMaterial(name="Suv", qty=None, unit="l", note="Yetarli"),
        m.RawMaterial(name="Qadoq materiali", qty=4500, unit="dona"),
    ])
    db.add_all([
        m.Recipe(product_id=P[0].id, composition="0,90 kg kukuni + 0,08 kg bog'lovchi"),
        m.Recipe(product_id=P[1].id, composition="1,35 kg kukuni + 0,12 kg bog'lovchi"),
        m.Recipe(product_id=P[2].id, composition="1,80 kg kukuni + 0,16 kg bog'lovchi"),
    ])
    db.add_all([
        m.Batch(code="B-234", date=d(-1), product_id=P[0].id, qty=2000, packed=1200,
                status="qadoqlashda", note="Qolgan 800 dona · taxminan bugun 17:00"),
        m.Batch(code="B-233", date=d(-3), product_id=P[2].id, qty=800, packed=800, status="tayyor"),
        m.Batch(code="B-232", date=d(-5), product_id=P[1].id, qty=1500, packed=1500, status="tayyor"),
    ])

    month_start = today.replace(day=1)

    def md(off):
        return min(month_start + timedelta(days=off), today)

    db.add_all([
        m.Expense(date=md(0), category="Xomashyo", title="Ko'mir kukuni va bog'lovchi xaridi", amount=5500000),
        m.Expense(date=md(2), category="Oylik", title="Xodimlar oyligi (avans)", amount=1800000),
        m.Expense(date=md(3), category="Yetkazib berish", title="Transport xarajatlari", amount=1100000),
        m.Expense(date=md(4), category="Boshqa", title="Qadoq va mayda xarajatlar", amount=600000),
    ])
    db.commit()
    return True
