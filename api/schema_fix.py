"""Mavjud (eski) bazaga yangi ustunlarni xavfsiz qo'shish.

Jadvalni qayta yaratmaydi, ma'lumotni o'chirmaydi: faqat yetishmayotgan ustunlarni
ALTER TABLE ... ADD COLUMN bilan qo'shadi. Yangi o'rnatishda jadvallar allaqachon
to'liq sxema bilan yaratiladi (Base.metadata.create_all).
"""
from sqlalchemy import inspect, text

# orders: mijoz xaritada belgilagan joylashuv (OpenStreetMap havolasi + lat/lon)
ORDER_COLUMNS: dict[str, str] = {
    "map_url": "VARCHAR(500) DEFAULT ''",
    "lat": "FLOAT",
    "lon": "FLOAT",
}


def _add_missing(engine, table: str, columns: dict[str, str]) -> list[str]:
    """Yetishmayotgan ustunlarni qo'shadi; qo'shilganlar nomini qaytaradi."""
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return []
    have = {c["name"] for c in insp.get_columns(table)}
    missing = [name for name in columns if name not in have]
    if not missing:
        return []
    with engine.begin() as conn:
        for name in missing:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {columns[name]}"))
    return missing


def ensure_order_columns(engine) -> list[str]:
    return _add_missing(engine, "orders", ORDER_COLUMNS)


def ensure_customer_schema(engine) -> list[str]:
    """customers jadvali (bo'lmasa yaratiladi) va orders.customer_telegram_id ustuni.

    Idempotent: har startda xavfsiz ishlaydi (PostgreSQL/Neon va SQLite). Ma'lumot o'chirilmaydi.
    Production'da AUTO_CREATE_SCHEMA o'chiq bo'lgani uchun yangi jadval shu yerda yaratiladi.
    """
    import models as m

    done: list[str] = []
    insp = inspect(engine)
    if "customers" not in insp.get_table_names():
        m.Customer.__table__.create(bind=engine, checkfirst=True)
        done.append("customers")
    done += [f"orders.{c}" for c in _add_missing(engine, "orders", {"customer_telegram_id": "BIGINT"})]
    insp = inspect(engine)
    if "orders" in insp.get_table_names():
        idx = {i["name"] for i in insp.get_indexes("orders")}
        if "ix_orders_customer_telegram_id" not in idx:
            with engine.begin() as conn:
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS ix_orders_customer_telegram_id ON orders (customer_telegram_id)"))
    return done
