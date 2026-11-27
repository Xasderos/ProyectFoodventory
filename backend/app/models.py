"""Modelos ORM. Cualquier cambio aquí requiere una migración Alembic (ver context.md)."""

import enum
from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, Enum, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Location(enum.StrEnum):
    pantry = "pantry"  # Despensa
    fridge = "fridge"  # Nevera
    freezer = "freezer"  # Congelador


class Unit(enum.StrEnum):
    unit = "unit"  # Unidades
    g = "g"
    kg = "kg"
    ml = "ml"
    l = "l"  # noqa: E741


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    quantity: Mapped[float] = mapped_column(Float, default=1)
    unit: Mapped[Unit] = mapped_column(Enum(Unit, native_enum=False, length=10), default=Unit.unit)
    location: Mapped[Location] = mapped_column(
        Enum(Location, native_enum=False, length=20), default=Location.pantry, index=True
    )
    category: Mapped[str | None] = mapped_column(String(60))
    expiry_date: Mapped[date | None] = mapped_column(Date, index=True)
    # Umbral para futuras alertas / lista de la compra. None = sin aviso.
    min_quantity: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
