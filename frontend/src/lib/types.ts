// Espejo de backend/app/schemas.py. Mantener sincronizado al cambiar el contrato de la API.

export type Location = 'pantry' | 'fridge' | 'freezer';
export type Unit = 'unit' | 'g' | 'kg' | 'ml' | 'l';

export interface ItemInput {
  name: string;
  quantity: number;
  unit: Unit;
  location: Location;
  category: string | null;
  expiry_date: string | null; // ISO yyyy-mm-dd
  min_quantity: number | null;
  notes: string | null;
}

export interface Item extends ItemInput {
  id: number;
  created_at: string;
  updated_at: string;
}
