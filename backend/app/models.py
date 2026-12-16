"""Modelos ORM. Cualquier cambio aquí requiere una migración Alembic (ver context.md)."""

import enum
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.config import today
from app.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Location(enum.StrEnum):
    # El orden de declaración es el orden en la UI.
    fridge = "fridge"  # Frigorífico
    freezer = "freezer"  # Congelador
    cupboard = "cupboard"  # Armario
    other = "other"  # Otros
    # Hogar (no comida: papel, limpieza, higiene…): inventario aparte en la UI, misma compra.
    # Columna VARCHAR sin CHECK: añadir valores no necesita migración.
    kitchen = "kitchen"  # Cocina
    bathroom = "bathroom"  # Baño
    cleaning = "cleaning"  # Limpieza
    storage = "storage"  # Trastero


HOME_LOCATIONS = frozenset(
    {Location.kitchen, Location.bathroom, Location.cleaning, Location.storage}
)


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
    # Aviso "queda poco" en % del stock completo: 0 (agotado, por defecto) | 25 | 50 | 75.
    # None = sin aviso. Al saltar, el producto entra solo en la compra (services/shopping.py).
    low_alert: Mapped[int | None] = mapped_column(
        Integer
    )  # defecto 0 en schemas (None = sin aviso)
    # Referencia del 100 %: cantidad al dar de alta/editar; sube sola si la cantidad la supera.
    full_quantity: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    # Fecha de compra/alta del lote. Varios Items con el mismo nombre = lotes del mismo producto.
    added_on: Mapped[date] = mapped_column(Date, default=today)
    # Cantidad que tenía al darse por agotado por caducidad (services/shopping.expire_lots).
    # Mientras no sea None se muestra el aviso «Caducado»; se limpia al tocar la cantidad.
    expired_qty: Mapped[float | None] = mapped_column(Float)
    # Fecha en que se abrió el lote (botón «Abrir»). None = cerrado. Se limpia al reponerlo.
    opened_on: Mapped[date | None] = mapped_column(Date)
    # Fecha en que se congeló (POST /move al congelador). None = no congelado aquí (o comprado
    # congelado). Se limpia al sacarlo del congelador o al reponer el lote.
    frozen_on: Mapped[date | None] = mapped_column(Date)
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


class Product(Base):
    """Catálogo persistente de productos ("modelos"): recuerda las propiedades de cada producto
    aunque se borre del inventario, para precargarlas al volver a añadirlo. Se actualiza solo con
    cada alta/edición de un Item (services/catalog.py) y también se edita a mano (/api/products)."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # Clave única = nombre normalizado (casefold): "Leche" y "leche" son el mismo producto.
    key: Mapped[str] = mapped_column(String(120), unique=True)
    quantity: Mapped[float] = mapped_column(Float, default=1)  # cantidad habitual al añadir
    unit: Mapped[Unit] = mapped_column(Enum(Unit, native_enum=False, length=10), default=Unit.unit)
    location: Mapped[Location] = mapped_column(
        Enum(Location, native_enum=False, length=20), default=Location.fridge
    )
    category: Mapped[str | None] = mapped_column(String(60))
    low_alert: Mapped[int | None] = mapped_column(Integer)  # defecto 0 en schemas
    # Vida útil: días desde el alta hasta la caducidad. None = sin fecha.
    expiry_days: Mapped[int | None] = mapped_column(Integer)
    # Días que aguanta abierto fijados a mano. None = reglas por categoría/nombre (frontend).
    open_days: Mapped[int | None] = mapped_column(Integer)
    # Otros nombres del mismo producto (p. ej. cómo sale en el ticket). Se tratan igual que el
    # nombre: al dar de alta/comprar con un alias se usa el producto (services/catalog.find).
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    # True = viene del catálogo predeterminado (app/data/catalog_es.txt) y no se ha tocado: se puede
    # quitar en bloque. Pasa a False al editarlo o al darlo de alta en el inventario.
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class ConsumptionSource(enum.StrEnum):
    voice = "voice"  # gastar por voz (POST /api/consumption)
    button = "button"  # − de las tarjetas (adjust); + el mismo día lo descuenta
    waste = "waste"  # «Tirado» (caducado)


class Consumption(Base):
    """Historial de consumo: lo gastado (o tirado) de cada lote. Base de la vista Consumo y de las
    futuras compras sugeridas. El nombre y la unidad se copian: el lote puede borrarse."""

    __tablename__ = "consumption"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(120), index=True)
    quantity: Mapped[float] = mapped_column(Float)
    unit: Mapped[Unit] = mapped_column(Enum(Unit, native_enum=False, length=10))
    source: Mapped[str] = mapped_column(String(20), default="voice")  # ConsumptionSource
    consumed_on: Mapped[date] = mapped_column(Date, default=today, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Recipe(Base):
    """Receta. Las predeterminadas (app/content/recipes_es.txt, builtin) se sincronizan al arrancar
    (services/recipes.py) conservando `favorite`. Ingredientes: lista JSON de
    {name, alts, quantity, unit}; quantity None = básico «al gusto» (no cuenta como que falta)."""

    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    servings: Mapped[int] = mapped_column(Integer, default=4)
    minutes: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(60))
    ingredients: Mapped[list[dict]] = mapped_column(JSON, default=list)
    steps: Mapped[list[str]] = mapped_column(JSON, default=list)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    # Predeterminada «borrada»: se oculta (si se borrase, la sincronía la volvería a crear).
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class Meta(Base):
    """Clave/valor interno (p. ej. si ya se sembró el catálogo predeterminado)."""

    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class SuggestionDismissal(Base):
    """Compra sugerida descartada («Ahora no»): no se vuelve a sugerir hasta `until` (incluido).
    Clave = nombre del producto en minúsculas (casefold), como Product.key."""

    __tablename__ = "suggestion_dismissals"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    until: Mapped[date] = mapped_column(Date)
