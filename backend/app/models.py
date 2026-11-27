"""Modelos ORM. Cualquier cambio aquí requiere una migración Alembic (ver context.md)."""

import enum
from datetime import UTC, date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Location(enum.StrEnum):
    # El orden de declaración es el orden en la UI.
    fridge = "fridge"  # Frigorífico
    freezer = "freezer"  # Congelador
    cupboard = "cupboard"  # Armario
    other = "other"  # Otros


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
        Enum(Location, native_enum=False, length=20), default=Location.fridge, index=True
    )
    category: Mapped[str | None] = mapped_column(String(60))
    expiry_date: Mapped[date | None] = mapped_column(Date, index=True)
    # Umbral "queda poco": si quantity <= min_quantity el producto entra solo en la lista de la
    # compra (ver services/shopping.py). None = sin aviso.
    min_quantity: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class ShoppingItem(Base):
    """Entrada de la lista de la compra. Puede estar vinculada a un producto del inventario
    (item_id) — entonces al comprarla se repone su cantidad — o ser texto libre."""

    __tablename__ = "shopping_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # unique: como mucho una entrada por producto (varios NULL sí están permitidos).
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), unique=True
    )
    # Cantidad a comprar (en la unidad del producto vinculado). None en texto libre.
    quantity: Mapped[float | None] = mapped_column(Float)
    # True = creada automáticamente por "queda poco"; se retira sola si se repone el stock.
    auto: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
