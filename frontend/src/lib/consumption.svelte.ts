// Vista Consumo: historial de lo gastado (−, voz) y tirado (caducado), por producto y por semana.
// Las cantidades se suman en unidad base (g, ml, ud) por producto y tipo de unidad; semanas de
// lunes a domingo (0 = la actual). Base de las futuras compras sugeridas (media semanal).
import { api } from './api';
import { formatQty, productKey } from './labels';
import type { Consumption, Unit } from './types';

export type Family = 'unit' | 'mass' | 'volume';
const BASE: Record<Unit, [Family, number]> = {
  unit: ['unit', 1],
  g: ['mass', 1],
  kg: ['mass', 1000],
  ml: ['volume', 1],
  l: ['volume', 1000],
};

/** Cantidad en unidad base → texto legible ("1,2 kg", "300 g", "3 ud"). */
export function formatAmount(q: number, family: Family): string {
  if (family === 'unit') return `${formatQty(q)} ud`;
  const [small, big] = family === 'mass' ? ['g', 'kg'] : ['ml', 'l'];
  return q >= 1000 ? `${formatQty(q / 1000)} ${big}` : `${formatQty(Math.round(q))} ${small}`;
}

export interface Usage {
  key: string; // producto + tipo de unidad
  name: string;
  family: Family;
  used: number;
  wasted: number;
}

export interface ProductUsage extends Usage {
  perWeek: number[]; // gastado por semana, de la más antigua a la actual
  activeWeeks: number; // semanas con consumo
  avg: number; // media semanal desde la primera semana con datos
}

const DAY = 86_400_000;

/** Lunes (medianoche local, en ms) de la semana de una fecha ISO o de hoy. */
function mondayOf(iso?: string): number {
  const d = iso ? new Date(iso + 'T00:00:00') : new Date();
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d.getTime();
}

/** Semanas atrás (0 = esta semana). */
const weekIndex = (iso: string) => Math.round((mondayOf() - mondayOf(iso)) / (7 * DAY));

export function weekLabel(i: number): string {
  if (i === 0) return 'Esta semana';
  if (i === 1) return 'Semana pasada';
  const d = new Date(mondayOf() - i * 7 * DAY);
  return `Semana del ${d.toLocaleDateString('es-ES', { day: 'numeric', month: 'short' })}`;
}

export const PERIODS = [
  { weeks: 4, label: '4 semanas' },
  { weeks: 12, label: '3 meses' },
  { weeks: 52, label: '1 año' },
];

function add(map: Map<string, Usage>, c: Consumption): Usage {
  const [family, f] = BASE[c.unit];
  const key = `${productKey(c.name)}|${family}`;
  let u = map.get(key);
  if (!u) map.set(key, (u = { key, name: c.name, family, used: 0, wasted: 0 }));
  if (c.source === 'waste') u.wasted += c.quantity * f;
  else u.used += c.quantity * f;
  return u;
}

class ConsumptionStore {
  entries = $state<Consumption[]>([]);
  weeks = $state(12);
  mode = $state<'product' | 'week'>('product');
  loaded = $state(false);
  error = $state<string | null>(null);

  async load() {
    // Desde el lunes de hace (weeks − 1) semanas hasta hoy.
    const days = Math.floor((Date.now() - mondayOf()) / DAY) + 1 + (this.weeks - 1) * 7;
    try {
      this.entries = await api.listConsumption(days);
      this.error = null;
    } catch (e) {
      this.error = (e as Error).message;
    } finally {
      this.loaded = true;
    }
  }

  setWeeks(weeks: number) {
    this.weeks = weeks;
    this.load();
  }

  /** Por producto: más frecuente primero (semanas con consumo), luego más cantidad. */
  byProduct = $derived.by(() => {
    const map = new Map<string, Usage>();
    const weeks = new Map<string, number[]>();
    let oldest = 0;
    for (const c of this.entries) {
      const u = add(map, c);
      const i = weekIndex(c.consumed_on);
      if (i >= this.weeks) continue;
      oldest = Math.max(oldest, i);
      if (c.source === 'waste') continue;
      const arr = weeks.get(u.key) ?? Array(this.weeks).fill(0);
      arr[this.weeks - 1 - i] += c.quantity * BASE[c.unit][1];
      weeks.set(u.key, arr);
    }
    return [...map.values()]
      .map((u): ProductUsage => {
        const perWeek = weeks.get(u.key) ?? Array(this.weeks).fill(0);
        return {
          ...u,
          perWeek,
          activeWeeks: perWeek.filter((q) => q > 0).length,
          avg: u.used / (oldest + 1),
        };
      })
      .sort((a, b) => b.activeWeeks - a.activeWeeks || b.used - a.used);
  });

  /** Por semana (la actual primero), con lo gastado/tirado de cada producto. */
  byWeek = $derived.by(() => {
    const out = new Map<number, Map<string, Usage>>();
    for (const c of this.entries) {
      const i = weekIndex(c.consumed_on);
      if (!out.has(i)) out.set(i, new Map());
      add(out.get(i)!, c);
    }
    return [...out.entries()]
      .sort(([a], [b]) => a - b)
      .map(([i, m]) => ({
        index: i,
        rows: [...m.values()].sort((a, b) => a.name.localeCompare(b.name, 'es')),
      }));
  });
}

export const consumption = new ConsumptionStore();
