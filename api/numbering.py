"""Atomik raqam hisoblagich: yuk xati va buyurtma raqamlari bir vaqtda takrorlanmaydi.

Har bir chaqiruv bitta UPDATE ... RETURNING bilan qiymatni oshiradi. Shu sababli ikki so'rov
bir xil raqamni ololmaydi (Postgres'da qator qulfi, SQLite'da yozish navbati).
`floor` — hozirgi eng katta raqam (migratsiyadan keyin ham to'g'ri davom etadi).
"""
from sqlalchemy import case, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

import models as m


def allocate_number(db: Session, name: str, floor: int) -> int:
    """Keyingi raqamni qaytaradi: max(counter, floor) + 1. Tranzaksiya ichida chaqiring."""
    dialect = db.get_bind().dialect.name
    insert_fn = sqlite.insert if dialect == "sqlite" else postgresql.insert
    db.execute(
        insert_fn(m.Counter)
        .values(name=name, value=floor)
        .on_conflict_do_nothing(index_elements=[m.Counter.name])
    )
    value = db.execute(
        update(m.Counter)
        .where(m.Counter.name == name)
        .values(value=case((m.Counter.value < floor, floor + 1), else_=m.Counter.value + 1))
        .returning(m.Counter.value)
    ).scalar_one()
    return int(value)
