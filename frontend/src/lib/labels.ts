// Textos de UI y reglas de presentación. Centralizado para no repetir literales.
import type { Location, Unit } from './types';

export const LOCATIONS: { value: Location; label: string; icon: string }[] = [
  { value: 'pantry', label: 'Despensa', icon: '🥫' },
  { value: 'fridge', label: 'Nevera', icon: '🧊' },
  { value: 'freezer', label: 'Congelador', icon: '❄️' },
];

export const UNITS: { value: Unit; label: string }[] = [
  { value: 'unit', label: 'ud' },
  { value: 'g', label: 'g' },
  { value: 'kg', label: 'kg' },
  { value: 'ml', label: 'ml' },
  { value: 'l', label: 'l' },
];

export const locationLabel = (l: Location) => LOCATIONS.find((x) => x.value === l)?.label ?? l;
export const unitLabel = (u: Unit) => UNITS.find((x) => x.value === u)?.label ?? u;

/** Paso de los botones rápidos +/- según la unidad. */
export const STEP: Record<Unit, number> = { unit: 1, g: 100, ml: 100, kg: 0.5, l: 0.5 };

export const formatQty = (q: number) =>
  new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 }).format(q);

// ---- Caducidad ----
/** Días a partir de los cuales se avisa de "caduca pronto". */
export const EXPIRY_WARNING_DAYS = 3;

export type ExpiryState = 'expired' | 'soon' | 'ok' | 'none';

/** Días hasta la caducidad (negativo = caducado). Se compara en fecha local, sin horas. */
export function daysUntil(iso: string | null): number | null {
  if (!iso) return null;
  const [y, m, d] = iso.split('-').map(Number);
  const today = new Date();
  const t0 = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((Date.UTC(y, m - 1, d) - t0) / 86_400_000);
}

export function expiryInfo(iso: string | null): { state: ExpiryState; text: string } {
  const n = daysUntil(iso);
  if (n === null) return { state: 'none', text: '' };
  if (n < 0) return { state: 'expired', text: n === -1 ? 'Caducó ayer' : `Caducó hace ${-n} días` };
  if (n === 0) return { state: 'soon', text: 'Caduca hoy' };
  if (n === 1) return { state: 'soon', text: 'Caduca mañana' };
  if (n <= EXPIRY_WARNING_DAYS) return { state: 'soon', text: `Caduca en ${n} días` };
  const date = new Date(iso + 'T00:00:00').toLocaleDateString('es-ES', { day: 'numeric', month: 'short' });
  return { state: 'ok', text: `Cad. ${date}` };
}
