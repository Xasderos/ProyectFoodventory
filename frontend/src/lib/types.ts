// Espejo de backend/app/schemas.py. Mantener sincronizado al cambiar el contrato de la API.

export type Location = 'fridge' | 'freezer' | 'cupboard' | 'other';
export type Unit = 'unit' | 'g' | 'kg' | 'ml' | 'l';

export interface ItemInput {
  name: string;
  quantity: number;
  unit: Unit;
  location: Location;
  category: string | null;
  expiry_date: string | null; // ISO yyyy-mm-dd
  min_quantity: number | null; // umbral "queda poco" → entra solo en la lista de la compra
  notes: string | null;
}

export interface Item extends ItemInput {
  id: number;
  created_at: string;
  updated_at: string;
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

export interface PurchaseOut {
  item: Item | null;
  added: number;
}

export interface AuthStatus {
  required: boolean;
  authenticated: boolean;
}
