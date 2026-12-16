"""Esquemas Pydantic = contrato de la API. El frontend replica estos tipos en src/lib/types.ts."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import Location, Unit

# Aviso "queda poco" en % del stock completo. 0 = al agotarse. None = sin aviso.
LowAlert = Literal[0, 25, 50, 75]


class _Normalize(BaseModel):
    @field_validator("name", "category", "notes", mode="before", check_fields=False)
    @classmethod
    def _strip(cls, v):
        # Normaliza espacios y convierte cadenas vacías en None (evita "" en BD).
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class ItemBase(_Normalize):
    name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(default=1, ge=0)
    unit: Unit = Unit.unit
    location: Location = Location.fridge
    category: str | None = Field(default=None, max_length=60)
    expiry_date: date | None = None
    low_alert: LowAlert | None = 0
    notes: str | None = None


class ItemCreate(ItemBase):
    # Solo para "Deshacer" un borrado; si se omiten: full = quantity, fecha de compra = hoy.
    full_quantity: float | None = Field(default=None, ge=0)
    added_on: date | None = None
    opened_on: date | None = None
    frozen_on: date | None = None


class ItemUpdate(_Normalize):
    """PATCH parcial: solo se aplican los campos enviados (exclude_unset)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    quantity: float | None = Field(default=None, ge=0)
    unit: Unit | None = None
    location: Location | None = None
    category: str | None = Field(default=None, max_length=60)
    expiry_date: date | None = None
    low_alert: LowAlert | None = None
    notes: str | None = None
    # False = solo este lote (el catálogo conserva la versión anterior del producto).
    update_catalog: bool = True

    @model_validator(mode="after")
    def _required_not_null(self):
        # Campos obligatorios en BD: se pueden omitir, pero no enviar como null.
        for f in ("name", "quantity", "unit", "location"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"'{f}' no puede ser null")
        return self


class ExpiredResolve(BaseModel):
    """Aviso «Caducado»: keep=True «sigue bueno» (recupera la cantidad y quita la fecha);
    keep=False «tirado» (solo quita el aviso; el lote queda agotado en el histórico)."""

    keep: bool = False


class ExpiredRestore(BaseModel):
    """«Deshacer» de «Tirado»/«Sigue bueno»: vuelve a dejar el lote agotado con su aviso."""

    expired_qty: float = Field(gt=0)
    expiry_date: date


class QuantityAdjust(BaseModel):
    """Ajuste relativo (+1 / -1 ...) para los botones rápidos. La cantidad nunca baja de 0.
    track: − se apunta como consumo (y + descuenta el de hoy); False en deshacer una compra."""

    delta: float
    track: bool = True


class ItemOpen(BaseModel):
    """Marcar un lote como abierto (fecha) o cerrado (null)."""

    opened_on: date | None


class ItemMove(BaseModel):
    """Congelar/descongelar o colocar un lote recién comprado: ubicación y caducidad tal cual
    (la regla de días la decide el cliente). No toca el catálogo: es una acción puntual."""

    location: Location
    expiry_date: date | None
    # Si se omite: hoy al entrar en el congelador, None al salir. Explícito solo para deshacer.
    frozen_on: date | None = None


class ItemRead(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_quantity: float
    added_on: date  # fecha de compra del lote (varios Items con el mismo nombre = lotes)
    expired_qty: float | None = None  # != None: dado por agotado al caducar (aviso «Caducado»)
    opened_on: date | None = None  # abierto desde (None = cerrado)
    frozen_on: date | None = None  # congelado desde (None = no congelado con «Congelar»)
    created_at: datetime
    updated_at: datetime


# ---- Lista de la compra ----


class OpenOut(BaseModel):
    """Lotes cambiados (abrir una unidad de un lote de varias la separa en un lote propio; cerrarla
    la vuelve a juntar con su lote) y los borrados por esa fusión."""

    items: list[ItemRead]
    removed: list[int] = []


class ItemAdd(BaseModel):
    """«+» de la tarjeta / añadir desde Consumo: como una compra. quantity omitida = cantidad
    habitual (catálogo o 100 % del lote). correct: un − de hoy se corrige primero."""

    quantity: float | None = Field(default=None, gt=0)
    correct: bool = True


class ItemAddOut(BaseModel):
    item: ItemRead | None  # lote que recibe la compra (None si todo fue corrección)
    added: float  # añadido como compra
    created: bool  # lote nuevo (deshacer = borrarlo)
    fixed: ItemRead | None = None  # lote al que se devolvió un − de hoy
    corrected: float = 0


class ShoppingCreate(_Normalize):
    """Alta por nombre (texto libre o coincide con un producto) o por item_id."""

    name: str = Field(min_length=1, max_length=120)
    item_id: int | None = None
    quantity: float | None = Field(default=None, gt=0)


class ShoppingUpdate(BaseModel):
    quantity: float | None = Field(default=None, gt=0)


class ShoppingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    item_id: int | None
    quantity: float | None
    auto: bool
    created_at: datetime


class PurchaseIn(BaseModel):
    """Cantidad realmente comprada; si se omite se usa la de la entrada."""

    quantity: float | None = Field(default=None, ge=0)


class PurchaseOut(BaseModel):
    entry: ShoppingRead  # la entrada tal como estaba (para deshacer)
    item: ItemRead | None  # producto actualizado (None si la entrada era texto libre)
    added: float  # cantidad añadida al inventario (para poder deshacer)
    created: bool = False  # True = se creó un lote nuevo (deshacer = borrarlo)


class PurchaseAllOut(BaseModel):
    results: list[PurchaseOut]


# ---- Catálogo de productos ----


class ProductBase(_Normalize):
    name: str = Field(min_length=1, max_length=120)
    quantity: float = Field(default=1, ge=0)
    unit: Unit = Unit.unit
    location: Location = Location.fridge
    category: str | None = Field(default=None, max_length=60)
    low_alert: LowAlert | None = 0
    expiry_days: int | None = Field(default=None, ge=0, le=3650)
    open_days: int | None = Field(default=None, ge=1, le=365)
    aliases: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def _clean_aliases(self):
        self.aliases = clean_aliases(self.aliases, self.name)
        return self


def clean_aliases(aliases: list[str] | None, name: str | None = None) -> list[str]:
    """Sin vacíos, sin repetidos (sin mayúsculas) y sin el propio nombre."""
    seen = {name.strip().casefold()} if name else set()
    out = []
    for a in aliases or []:
        a = " ".join(a.split())[:120]
        if a and a.casefold() not in seen:
            seen.add(a.casefold())
            out.append(a)
    return out


class ProductCreate(ProductBase):
    pass


class ProductUpdate(_Normalize):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    quantity: float | None = Field(default=None, ge=0)
    unit: Unit | None = None
    location: Location | None = None
    category: str | None = Field(default=None, max_length=60)
    low_alert: LowAlert | None = None
    expiry_days: int | None = Field(default=None, ge=0, le=3650)
    open_days: int | None = Field(default=None, ge=1, le=365)
    aliases: list[str] | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def _required_not_null(self):
        if self.aliases is not None:
            self.aliases = clean_aliases(self.aliases, self.name)
        for f in ("name", "quantity", "unit", "location", "aliases"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"'{f}' no puede ser null")
        return self


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    builtin: bool = False  # del catálogo predeterminado y sin tocar (se puede quitar en bloque)
    updated_at: datetime


class DefaultsLoaded(BaseModel):
    ids: list[int]  # productos añadidos (para deshacer)


class DefaultsRemove(BaseModel):
    """Quitar predeterminados sin tocar: los de `ids` (deshacer una carga) o todos si se omite."""

    ids: list[int] | None = None


class DefaultsRemoved(BaseModel):
    removed: int


# ---- Historial de consumo ----


class SuggestionRead(BaseModel):
    """Compra sugerida por la media semanal de consumo (no está en la lista)."""

    name: str
    quantity: float  # lo que falta para una semana, redondeado ↑ (envases del catálogo)
    unit: Unit
    weekly: float  # media gastada por semana
    stock: float  # lo que queda en casa
    active_weeks: int


class SuggestionDismiss(_Normalize):
    name: str = Field(min_length=1, max_length=120)


class ConsumeLot(BaseModel):
    item_id: int
    quantity: float = Field(gt=0)


class ConsumeIn(BaseModel):
    """Gastar de varios lotes a la vez (el reparto FEFO lo hace el cliente) y guardarlo."""

    lots: list[ConsumeLot] = Field(min_length=1, max_length=200)
    source: Literal["voice"] = "voice"


class ConsumptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int | None
    name: str
    quantity: float
    unit: Unit
    source: str
    consumed_on: date
    created_at: datetime


class ConsumeOut(BaseModel):
    items: list[ItemRead]
    entries: list[ConsumptionRead]


class ConsumeUndo(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


# ---- Recetas ----


class RecipeIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    alts: list[str] = Field(default_factory=list)  # alternativas («Leche entera» por «… semi»)
    quantity: float | None = Field(default=None, gt=0)  # None = básico «al gusto»
    unit: Unit | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("alts", mode="before")
    @classmethod
    def _clean_alts(cls, v):
        return (
            [a.strip() for a in v if isinstance(a, str) and a.strip()] if isinstance(v, list) else v
        )

    @model_validator(mode="after")
    def _qty_unit(self):
        # Cantidad y unidad van juntas: sin cantidad = básico; cantidad sin unidad = uds.
        if self.quantity is None:
            self.unit = None
        elif self.unit is None:
            self.unit = Unit.unit
        return self


class RecipeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    servings: int
    minutes: int | None
    category: str | None
    ingredients: list[RecipeIngredient]
    steps: list[str]
    favorite: bool
    builtin: bool
    hidden: bool  # predeterminada borrada (se puede restaurar)


class RecipeUpdate(BaseModel):
    favorite: bool


class RecipeInput(_Normalize):
    """Alta / edición completa de una receta propia (PUT reemplaza)."""

    name: str = Field(min_length=1, max_length=120)
    servings: int = Field(default=4, ge=1, le=50)
    minutes: int | None = Field(default=None, ge=1, le=1440)
    category: str | None = Field(default=None, max_length=60)
    ingredients: list[RecipeIngredient] = Field(min_length=1)
    steps: list[str] = Field(default_factory=list)
    favorite: bool = False  # solo al crear (Deshacer un borrado); en PUT se ignora

    @field_validator("steps", mode="before")
    @classmethod
    def _clean_steps(cls, v):
        return (
            [x.strip() for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else v
        )


# ---- Tickets ----


class ReceiptLine(BaseModel):
    name: str
    quantity: float | None
    unit: Unit | None
    raw: str  # línea original del OCR (para revisar)
    price: float | None = None  # importe de la línea (€)
    match: str | None = None  # producto del catálogo que casa (abreviaturas, errores de OCR)


class ReceiptOut(BaseModel):
    lines: list[ReceiptLine]
    text: str  # texto completo del OCR
    store: str | None = None
    total: float | None = None  # TOTAL leído del ticket
    sum: float | None = None  # suma de importes leídos (con descuentos); ≠ total ⇒ falta algo
