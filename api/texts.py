"""Matn shablonlari: nakladnoy, bildirishnoma, reklama matni."""
from datetime import date


def fmt(n) -> str:
    return f"{int(round(n)):,}".replace(",", " ")


def som(n) -> str:
    return f"{fmt(n)} so'm"


def dmy(d) -> str:
    return d.strftime("%d.%m.%Y") if isinstance(d, date) else str(d)


def dm(d) -> str:
    return d.strftime("%d.%m") if isinstance(d, date) else str(d)


def order_text(code, name, phone, address, items, total, note="", map_url=""):
    lines = [
        f"🛒 Mijozdan buyurtma — № {code}",
        "",
        f"👤 Mijoz: {name}",
        f"📞 Telefon: {phone}",
        f"📍 Manzil: {address}",
    ]
    if map_url:
        lines.append(f"🗺 Xarita: {map_url}")
    lines += [
        "",
        "📦 Mahsulotlar:",
    ]
    for i, it in enumerate(items, 1):
        lines.append(f"{i}) {it['name']} {it['weight']} × {it['qty']} — {fmt(it['line_total'])} so'm")
    lines += ["", f"💰 Jami: {fmt(total)} so'm"]
    if note:
        lines.append(f"📝 Izoh: {note}")
    return "\n".join(lines)


def nakladnoy_text(number, yx_date, buyer, payment_type, items, total, paid, debt, due_date=None, map_url=""):
    rec = ""
    if debt > 0:
        rec = "QARZ"
    head = f"🧾 BLACK DIAMOND — YUK XATI № {number:04d}" if not rec else f"🧾 BLACK DIAMOND — YUK XATI № {number:04d} (qarz)"
    lines = [
        head,
        f"Sana: {dmy(yx_date)}",
        f"Xaridor: {buyer}",
    ]
    if map_url:
        lines.append(f"Xarita: {map_url}")
    lines += [
        f"To'lov turi: {payment_type.capitalize()}",
        "",
    ]
    for i, it in enumerate(items, 1):
        lines.append(
            f"{i}) {it['name']} {it['weight']} — {it['qty']} dona × {fmt(it['price'])} = {fmt(it['line_total'])} so'm"
        )
    lines += ["", f"Jami: {fmt(total)} so'm", f"To'landi: {fmt(paid)} so'm"]
    if debt > 0:
        lines.append(f"Qarz: {fmt(debt)} so'm")
        if due_date:
            lines.append(f"Qaytarish muddati: {dmy(due_date)}")
    return "\n".join(lines)


def _src_tag(p, key: str) -> str:
    """Admin narxi bo'lsa (xodim o'z narxini belgilamagan) aniq belgi qo'yiladi (F3)."""
    return " (admin narxi)" if p.get(key) == "admin" else ""


def ad_text(p, threshold: int) -> str:
    return (
        "🔥 BLACK DIAMOND — briket ko'mir\n\n"
        f"{p['name']}, {p['weight']}\n"
        f"• Asosiy narx: {fmt(p['base_price'])} so'm{_src_tag(p, 'base_source')}\n"
        f"• Optom ({threshold}+ dona): {fmt(p['optom_price'])} so'm{_src_tag(p, 'optom_source')}\n\n"
        "✅ Uzoq yonadi · ✅ Kam kul qoldiradi\n"
        "🚚 Toshkent bo'ylab yetkazib beramiz\n\n"
        "🛒 Buyurtma: @briket_mijoz_bot → Katalog"
    )


def all_ad_text(products, threshold: int) -> str:
    lines = ["🔥 BLACK DIAMOND — briket ko'mir narxlari", ""]
    for i, p in enumerate(products, 1):
        lines.append(
            f"{i}) {p['name']} · {p['weight']} — {fmt(p['base_price'])} so'm{_src_tag(p, 'base_source')} "
            f"(optom {threshold}+ dona: {fmt(p['optom_price'])} so'm{_src_tag(p, 'optom_source')})"
        )
    lines += [
        "",
        "✅ Uzoq yonadi · ✅ Kam kul qoldiradi",
        "🚚 Yetkazib beramiz · 🛒 Buyurtma: @briket_mijoz_bot → Katalog",
    ]
    return "\n".join(lines)
