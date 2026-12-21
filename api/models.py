"""Black Diamond — ORM modellari (yangi sxema).

Eslatma: jadval nomlari (stores, yuk_xatlari, ...) topshiriqdagi nomlarga mos.
Vaqtlar UTC (naive) saqlanadi; sanalar Toshkent kuni bo'yicha (config.py ga qarang).
"""
from datetime import date as Day
from datetime import datetime

from sqlalchemy import (
    false,
    func,
    BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from config import tashkent_today, utc_now
from database import Base


class Product(Base):
    """Umumiy mahsulot. Narx va ombor qoldig'ini faqat egasi o'zgartiradi."""
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    weight: Mapped[str] = mapped_column(String(20))          # "1 kg", "1,5 kg"
    weight_kg: Mapped[float] = mapped_column(Float, default=1)
    description: Mapped[str] = mapped_column(Text, default="")
    base_price: Mapped[int] = mapped_column(Integer, default=0)    # mijozlar katalogi — asosiy
    optom_price: Mapped[int] = mapped_column(Integer, default=0)   # mijozlar katalogi — optom
    stock: Mapped[int] = mapped_column(Integer, default=0)
    min_stock: Mapped[int] = mapped_column(Integer, default=100)
    image: Mapped[str] = mapped_column(String(200), default="/img/b1.jpg")
    # Galereya: JSON massiv (matn), masalan ["/img/1kg-umumiy.jpg", ...]. image = image_urls[0].
    image_urls: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Store(Base):
    __tablename__ = "stores"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(String(240), default="")
    map_url: Mapped[str] = mapped_column(String(300), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    yukxati: Mapped[list["YukXati"]] = relationship(back_populates="store")


class Staff(Base):
    """Xodim yozuvi (savdo, ulush va narxlar shunga bog'lanadi)."""
    __tablename__ = "staff"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(60), default="Sotuvchi")
    share_pct: Mapped[float] = mapped_column(Float, default=5)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AppUser(Base):
    """Telegram orqali tasdiqlangan foydalanuvchi (egasi yoki xodim)."""
    __tablename__ = "yuk_allowed_users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    full_name: Mapped[str] = mapped_column(String(160), default="")
    role: Mapped[str] = mapped_column(String(20), default="xodim")      # egasi | xodim
    status: Mapped[str] = mapped_column(String(30), default="faol")     # faol | olib_tashlangan
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("yuk_allowed_users.id"), nullable=True)
    staff: Mapped["Staff | None"] = relationship()


class AccessRequest(Base):
    """Kirish so'rovi. Holat: kutilmoqda | tasdiqlangan | rad_etilgan."""
    __tablename__ = "yuk_access_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    full_name: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(20), default="kutilmoqda")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("yuk_allowed_users.id"), nullable=True)
    owner_notified: Mapped[bool] = mapped_column(Boolean, default=False)


class Order(Base):
    """Mijoz buyurtmasi. Mijoz egalik belgisi: access_token_hash (SHA-256 of token)."""
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[int] = mapped_column(Integer, unique=True, index=True)     # 1024, 1025...
    customer_name: Mapped[str] = mapped_column(String(120), default="Mijoz")
    phone: Mapped[str] = mapped_column(String(40))
    address: Mapped[str] = mapped_column(String(300), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    total: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="yangi")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    access_token_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    # Buyurtma bergan tasdiqlangan Telegram mijozi (customers.telegram_id)
    customer_telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    # Mijoz xaritada belgilagan joylashuv (OpenStreetMap havolasi + koordinatalar)
    map_url: Mapped[str] = mapped_column(String(500), default="", server_default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class Customer(Base):
    """Telegram raqamini tasdiqlagan mijoz (/mijoz katalogi). Telefon — Telegram yuborgan haqiqiy raqam."""
    __tablename__ = "customers"
    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), default="", server_default="")
    username: Mapped[str] = mapped_column(String(64), default="", server_default="")
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    blocked_reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now,
                                                  server_default=func.current_timestamp())
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, server_default=func.current_timestamp())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now,
                                                 server_default=func.current_timestamp())


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    weight: Mapped[str] = mapped_column(String(20), default="")
    qty: Mapped[int] = mapped_column(Integer, default=1)
    price: Mapped[int] = mapped_column(Integer, default=0)
    line_total: Mapped[int] = mapped_column(Integer, default=0)
    order: Mapped["Order"] = relationship(back_populates="items")


class YukXati(Base):
    """Yuk xati (nakladnoy). staff_id — sotgan xodim; created_by_user_id — yozgan foydalanuvchi."""
    __tablename__ = "yuk_xatlari"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(Integer, unique=True, index=True)   # 142 -> "0142"
    date: Mapped[Day] = mapped_column(Date, default=tashkent_today)
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id"), nullable=True)
    customer_name: Mapped[str] = mapped_column(String(120), default="")
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("yuk_allowed_users.id"), nullable=True)
    payment_type: Mapped[str] = mapped_column(String(10), default="naqd")   # naqd|karta
    total: Mapped[int] = mapped_column(Integer, default=0)
    paid: Mapped[int] = mapped_column(Integer, default=0)
    paid_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("yuk_allowed_users.id"), nullable=True)
    due_date: Mapped[Day | None] = mapped_column(Date, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    # Bitta buyurtmadan faqat bitta yuk xati — DB darajasida kafolat
    source_order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    store: Mapped["Store | None"] = relationship(back_populates="yukxati")
    source_order: Mapped["Order | None"] = relationship(foreign_keys=[source_order_id])
    items: Mapped[list["YukXatiItem"]] = relationship(back_populates="yuk_xati", cascade="all, delete-orphan")


class YukXatiItem(Base):
    __tablename__ = "yuk_xati_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    yuk_xati_id: Mapped[int] = mapped_column(ForeignKey("yuk_xatlari.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    weight: Mapped[str] = mapped_column(String(20), default="")
    qty: Mapped[int] = mapped_column(Integer, default=1)
    price: Mapped[int] = mapped_column(Integer, default=0)
    line_total: Mapped[int] = mapped_column(Integer, default=0)
    yuk_xati: Mapped["YukXati"] = relationship(back_populates="items")


class Payment(Base):
    """Qarz to'lovi. staff_id / user_id — to'lovni qabul qilgan xodim va foydalanuvchi."""
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    amount: Mapped[int] = mapped_column(Integer, default=0)
    method: Mapped[str] = mapped_column(String(10), default="naqd")
    date: Mapped[Day] = mapped_column(Date, default=tashkent_today)
    note: Mapped[str] = mapped_column(String(240), default="")
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("yuk_allowed_users.id"), nullable=True)
    applied: Mapped[bool] = mapped_column(Boolean, default=True)   # False = tarixiy (ERP'dan), qarzga qayta qo'llanmaydi
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class UlushWithdrawal(Base):
    """Ulush olish. Faqat egasi yozadi; staff_id — ulushi olingan xodim."""
    __tablename__ = "ulush_withdrawals"
    id: Mapped[int] = mapped_column(primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"))
    amount: Mapped[int] = mapped_column(Integer, default=0)
    method: Mapped[str] = mapped_column(String(10), default="naqd")
    date: Mapped[Day] = mapped_column(Date, default=tashkent_today)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("yuk_allowed_users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class Notification(Base):
    """Bildirishnoma. staff_id = None → barcha tasdiqlangan xodimlarga; aks holda faqat o'shanga."""
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), default="order")      # order|reminder|system
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new")      # new|accepted|cancelled|sent
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class StaffPrice(Base):
    """Xodimning o'z sotish narxi (har bir mahsulot uchun). NULL → admin narxi ishlatiladi."""
    __tablename__ = "staff_prices"
    __table_args__ = (UniqueConstraint("staff_id", "product_id", name="uq_staff_product_price"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    base_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    optom_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class Counter(Base):
    """Atomik raqam hisoblagich (yuk xati va buyurtma raqamlari takrorlanmasin)."""
    __tablename__ = "counters"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, default=0)


class LegacyMap(Base):
    """Ko'chirish jurnali: eski yozuv → yangi yozuv. Qayta ishga tushirishda dublikat oldini oladi."""
    __tablename__ = "legacy_map"
    __table_args__ = (UniqueConstraint("source_table", "source_key", name="uq_legacy_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_table: Mapped[str] = mapped_column(String(60))
    source_key: Mapped[str] = mapped_column(String(120))
    target_table: Mapped[str] = mapped_column(String(60))
    target_id: Mapped[int] = mapped_column(Integer)


class RawMaterial(Base):
    __tablename__ = "raw_materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    qty: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(20), default="kg")
    note: Mapped[str] = mapped_column(String(120), default="")


class Recipe(Base):
    __tablename__ = "recipes"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    composition: Mapped[str] = mapped_column(String(240), default="")


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20))
    date: Mapped[Day] = mapped_column(Date, default=tashkent_today)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    qty: Mapped[int] = mapped_column(Integer, default=0)
    packed: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="tayyorlashda")
    note: Mapped[str] = mapped_column(String(240), default="")


class Expense(Base):
    __tablename__ = "expenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[Day] = mapped_column(Date, default=tashkent_today)
    category: Mapped[str] = mapped_column(String(60), default="Boshqa")
    title: Mapped[str] = mapped_column(String(160), default="")
    amount: Mapped[int] = mapped_column(Integer, default=0)
class ErpArchive(Base):
    """Ko'chirishda to'g'ridan-to'g'ri jadvali bo'lmagan ERP yozuvlari arxivi (ma'lumot yo'qotmaslik uchun)."""
    __tablename__ = "erp_archive"
    __table_args__ = (UniqueConstraint("source_table", "source_key", name="uq_erp_archive_source"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_table: Mapped[str] = mapped_column(String(80), index=True)
    source_key: Mapped[str] = mapped_column(String(120))
    payload: Mapped[str] = mapped_column(Text, default="{}")
    migrated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
