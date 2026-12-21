"""Boshqaruv buyruqlari.

  python cli.py init-db          — jadvallarni yaratish (mavjud yozuvlarga tegmaydi)
  python cli.py seed-demo        — namunaviy ma'lumot (faqat lokal; productionda rad etiladi)
  python cli.py make-initdata N  — lokal sinov uchun initData (TELEGRAM_BOT_TOKEN_STAFF kerak)
"""
import argparse
import sys

import config
import models  # noqa: F401  — jadvallarni ro'yxatga oladi
from database import Base, SessionLocal, engine
from product_images import ensure_product_columns
from schema_fix import ensure_customer_schema, ensure_order_columns
from devtools import make_init_data
from seed import seed_demo


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="cli.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    sub.add_parser("seed-demo")
    mi = sub.add_parser("make-initdata")
    mi.add_argument("telegram_id", type=int)
    mi.add_argument("--name", default="Sinov")
    args = p.parse_args(argv)

    if args.cmd == "init-db":
        Base.metadata.create_all(bind=engine)
        ensure_product_columns(engine)
        ensure_order_columns(engine)
        ensure_customer_schema(engine)
        print("Jadvallar tayyor (mavjud yozuvlarga tegilmadi).")
        return 0
    if args.cmd == "seed-demo":
        if config.is_production():
            print("Rad etildi: APP_ENV=production da namunaviy ma'lumot yozilmaydi.", file=sys.stderr)
            return 2
        Base.metadata.create_all(bind=engine)
        ensure_product_columns(engine)
        ensure_order_columns(engine)
        ensure_customer_schema(engine)
        with SessionLocal() as db:
            done = seed_demo(db)
        print("Namunaviy ma'lumot yozildi." if done else "Baza bo'sh emas — o'tkazib yuborildi.")
        return 0
    if args.cmd == "make-initdata":
        token = config.staff_bot_token()
        if not token:
            print("TELEGRAM_BOT_TOKEN_STAFF muhit o'zgaruvchisi kerak.", file=sys.stderr)
            return 2
        user = {"id": args.telegram_id, "first_name": args.name, "username": f"user{args.telegram_id}"}
        print(make_init_data(token, user))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
