// Espejo de backend/app/schemas.py. Mantener sincronizado al cambiar el contrato de la API.

export type Location =
  | 'fridge'
  | 'freezer'
  | 'cupboard'
  | 'other'
  // Hogar (no comida): inventario aparte, misma lista de la compra
  | 'kitchen'
  | 'bathroom'
  | 'cleaning'
  | 'storage';
/** Inventario al que pertenece un lote: lo decide su ubicación (labels.ts kindOf). */
export type Kind = 'food' | 'home';
export type Unit = 'unit' | 'g' | 'kg' | 'ml' | 'l';
/** Aviso "queda poco" en % del stock completo. 0 = al agotarse. */
export type LowAlert = 0 | 25 | 50 | 75;

export interface ItemInput {
  name: string;
  quantity: number;
  unit: Unit;
  location: Location;
  category: string | null;
  expiry_date: string | null; // ISO yyyy-mm-dd
  low_alert: LowAlert | null; // null = sin aviso; al saltar entra solo en la lista de la compra
  notes: string | null;
}

/** Alta: full_quantity y added_on solo para "Deshacer" un borrado. */
export type ItemCreateInput = ItemInput & {
  full_quantity?: number;
  added_on?: string;
  opened_on?: string | null;
  frozen_on?: string | null;
};

export interface Item extends ItemInput {
  id: number;
  full_quantity: number; // 100 % del aviso; lo gestiona el backend
  added_on: string; // fecha de compra del lote (ISO). Mismo nombre = lotes del mismo producto
  expired_qty: number | null; // != null: dado por agotado al caducar (aviso «Caducado»)
  opened_on: string | null; // abierto desde (ISO); null = cerrado
  frozen_on: string | null; // congelado desde (ISO; «Congelar»); null = no
  created_at: string;
  updated_at: string;
}

/** Abrir/cerrar: lotes cambiados (abrir 1 ud de varias la separa; cerrar la junta) y borrados. */
export interface OpenOut {
  items: Item[];
  removed: number[];
}

/** «+» como compra: lote que la recibe y, si corrigió un − de hoy, el lote corregido. */
export interface ItemAddOut {
  item: Item | null;
  added: number;
  created: boolean; // lote nuevo (deshacer = borrarlo)
  fixed: Item | null;
  corrected: number;
}

/** Entrada de la lista de la compra. Con item_id está vinculada al inventario. */
export interface ShoppingEntry {
  id: number;
  name: string;
  item_id: number | null;
  quantity: number | null; // en la unidad del producto vinculado
  auto: boolean; // creada por "queda poco"; se retira sola al reponer
  created_at: string;
}

export interface ShoppingInput {
  name: string;
  item_id?: number | null;
  quantity?: number | null;
}

/** Compra sugerida por la media semanal de consumo: no está en la lista hasta que se acepta. */
export interface Suggestion {
  name: string;
  quantity: number; // lo que falta para una semana (redondeado ↑, envases del catálogo)
  unit: Unit;
  weekly: number; // media gastada por semana
  stock: number; // lo que queda en casa
  active_weeks: number;
}

export interface PurchaseOut {
  entry: ShoppingEntry; // la entrada tal como estaba (para deshacer)
  item: Item | null;
  added: number;
  created: boolean; // true = lote nuevo (deshacer = borrarlo)
}

export interface AuthStatus {
  required: boolean;
  authenticated: boolean;
}

/** Modelo de producto del catálogo: propiedades por defecto al volver a añadirlo. */
export interface ProductInput {
  name: string;
  quantity: number; // cantidad habitual al añadir
  unit: Unit;
  location: Location;
  category: string | null;
  low_alert: LowAlert | null;
  expiry_days: number | null; // vida útil en días desde el alta; null = sin fecha
  open_days: number | null; // días que aguanta abierto fijados a mano; null = reglas (`openLimit`)
  aliases: string[]; // otros nombres del mismo producto (ticket…): cuentan como el nombre
}

export interface Product extends ProductInput {
  id: number;
  builtin: boolean; // del catálogo predeterminado y sin tocar (se puede quitar en bloque)
  updated_at: string;
}

/** voice = gastar por voz · button = − de las tarjetas · waste = «Tirado» (caducado). */
export type ConsumptionSource = 'voice' | 'button' | 'waste';

/** Registro del historial de consumo (lo gastado o tirado de un lote). */
export interface Consumption {
  id: number;
  item_id: number | null;
  name: string;
  quantity: number;
  unit: Unit;
  source: ConsumptionSource;
  consumed_on: string; // ISO
  created_at: string;
}

export interface ConsumeOut {
  items: Item[];
  entries: Consumption[];
}

/** Ingrediente de receta. quantity null = básico «al gusto» (no cuenta como que falta). */
export interface RecipeIngredient {
  name: string;
  alts: string[]; // alternativas válidas («Leche entera» por «Leche semidesnatada»)
  quantity: number | null;
  unit: Unit | null;
}

export interface Recipe {
  id: number;
  name: string;
  servings: number; // raciones de las cantidades
  minutes: number | null;
  category: string | null;
  ingredients: RecipeIngredient[];
  steps: string[];
  favorite: boolean;
  builtin: boolean;
  hidden: boolean; // predeterminada borrada (se puede restaurar)
}

/** Alta / edición completa de una receta propia (editar una predeterminada la hace propia). */
export interface RecipeInput {
  name: string;
  servings: number;
  minutes: number | null;
  category: string | null;
  ingredients: RecipeIngredient[];
  steps: string[];
  favorite?: boolean; // solo al crear (Deshacer un borrado)
}

/** Línea interpretada de un ticket (OCR); el usuario la revisa antes de añadir. */
export interface ReceiptLine {
  name: string;
  quantity: number | null;
  unit: Unit | null;
  raw: string;
  price: number | null; // importe (€)
  match: string | null; // producto del catálogo que casa (servidor: abreviaturas, errores de OCR)
}

export interface ReceiptOut {
  lines: ReceiptLine[];
  text: string;
  store: string | null;
  total: number | null; // TOTAL leído
  sum: number | null; // suma de importes leídos; ≠ total ⇒ falta o sobra algo
}
