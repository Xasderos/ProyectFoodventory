// Textos de UI y reglas de presentación. Centralizado para no repetir literales.
import type { IconName } from './icons';
import type { Item, Kind, LowAlert, Location, Unit } from './types';

// Orden = orden de las pestañas. Mismo orden que el enum Location del backend.
type LocationInfo = { value: Location; label: string; icon: IconName; kind: Kind };
export const LOCATIONS: LocationInfo[] = [
  { value: 'fridge', label: 'Frigorífico', icon: 'fridge', kind: 'food' },
  { value: 'freezer', label: 'Congelador', icon: 'snowflake', kind: 'food' },
  { value: 'cupboard', label: 'Armario', icon: 'cupboard', kind: 'food' },
  { value: 'other', label: 'Otros', icon: 'package', kind: 'food' },
  { value: 'kitchen', label: 'Cocina', icon: 'utensils', kind: 'home' },
  { value: 'bathroom', label: 'Baño', icon: 'bath', kind: 'home' },
  { value: 'cleaning', label: 'Limpieza', icon: 'spray', kind: 'home' },
  { value: 'storage', label: 'Trastero', icon: 'warehouse', kind: 'home' },
];

/** Inventarios separados (la lista de la compra es única). La ubicación decide a cuál va. */
export const KINDS: { value: Kind; label: string; icon: IconName }[] = [
  { value: 'food', label: 'Alimentos', icon: 'apple' },
  { value: 'home', label: 'Hogar', icon: 'sofa' },
];
export const kindOf = (l: Location): Kind => LOCATIONS.find((x) => x.value === l)?.kind ?? 'food';
export const locationsOf = (k: Kind) => LOCATIONS.filter((l) => l.kind === k);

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
export const STEP: Record<Unit, number> = {
  unit: 1,
  g: 100,
  ml: 100,
  kg: 0.5,
  l: 0.5,
};

export const formatQty = (q: number) =>
  new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 }).format(q);

// ---- Aviso "queda poco" (misma regla que backend services/shopping.py is_low) ----
export const LOW_ALERTS: { value: LowAlert | null; label: string }[] = [
  { value: null, label: 'Sin aviso' },
  { value: 0, label: 'Agotado' },
  { value: 25, label: '25 %' },
  { value: 50, label: '50 %' },
  { value: 75, label: '75 %' },
];

/** Cantidad a la que salta el aviso (null = sin aviso). */
export const lowThreshold = (alert: LowAlert | null, full: number) =>
  alert === null ? null : +((full * alert) / 100).toFixed(3);

type Stock = Pick<Item, 'quantity' | 'low_alert' | 'full_quantity'>;

/** "Queda poco" de un producto con todos sus lotes (ordenados por antigüedad). Espejo de
 * backend services/shopping.py is_low: Σ cantidades <= máx(100 %) · aviso del lote más reciente. */
export function isLow(lots: Stock[]): boolean {
  if (!lots.length) return false;
  const full = Math.max(...lots.map((l) => l.full_quantity));
  const t = lowThreshold(lots[lots.length - 1].low_alert, full);
  return t !== null && +lots.reduce((sum, l) => sum + l.quantity, 0).toFixed(3) <= t;
}

/** Orden de consumo de los lotes: primero lo abierto (el más antiguo), luego FEFO: el que caduca
 * antes (sin fecha al final) y el comprado antes. El − de un producto agrupado gasta en este orden. */
export function consumeOrder<
  T extends Pick<Item, 'id' | 'expiry_date' | 'added_on'> & { opened_on?: string | null },
>(lots: T[]): T[] {
  return [...lots].sort(
    (a, b) =>
      (a.opened_on ?? '9999').localeCompare(b.opened_on ?? '9999') ||
      (a.expiry_date ?? '9999').localeCompare(b.expiry_date ?? '9999') ||
      a.added_on.localeCompare(b.added_on) ||
      a.id - b.id,
  );
}

/** % de stock restante respecto al 100 % (full_quantity), para la barra de la tarjeta. */
export function stockPercent(item: Pick<Item, 'quantity' | 'full_quantity'>): number {
  if (item.full_quantity <= 0) return item.quantity > 0 ? 100 : 0;
  return Math.min(100, Math.round((item.quantity / item.full_quantity) * 100));
}

/** Histórico: lotes agotados que se guardan por producto (el backend borra los más antiguos). */
export const MAX_EMPTY_LOTS = 3;

/** Pulsación larga en +/− = este múltiplo del paso (p. ej. +10 ud de golpe). */
export const LONG_PRESS_FACTOR = 10;

// ---- Caducidad ----
/**
 * Nivel de aviso, siempre automático: amarillo ≤7 días, naranja ≤3, rojo ≤1, caducado.
 * 'ok' = con fecha pero lejana; 'none' = sin fecha.
 */
export type ExpiryState = 'expired' | 'red' | 'orange' | 'yellow' | 'ok' | 'none';

const EXPIRY_LEVELS: { maxDays: number; state: ExpiryState }[] = [
  { maxDays: 1, state: 'red' },
  { maxDays: 3, state: 'orange' },
  { maxDays: 7, state: 'yellow' },
];

/**
 * Atajos de caducidad del formulario. Conservadores: restan margen para que la fecha calculada
 * nunca sea posterior a la real ("1 mes" = 28 días). Luego se puede ajustar a mano.
 */
export const EXPIRY_PRESETS: { label: string; days: number }[] = [
  { label: '3 días', days: 3 },
  { label: '1 semana', days: 6 },
  { label: '2 semanas', days: 13 },
  { label: '1 mes', days: 28 },
  { label: '3 meses', days: 85 },
  { label: '6 meses', days: 175 },
  { label: '1 año', days: 355 },
];

/** Fecha local de hoy + n días en ISO yyyy-mm-dd. */
export function isoInDays(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() + n);
  const p = (x: number) => String(x).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Días hasta la caducidad (negativo = caducado). Se compara en fecha local, sin horas. */
export function daysUntil(iso: string | null): number | null {
  if (!iso) return null;
  const [y, m, d] = iso.split('-').map(Number);
  const today = new Date();
  const t0 = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((Date.UTC(y, m - 1, d) - t0) / 86_400_000);
}

export const formatDate = (iso: string) =>
  new Date(iso + 'T00:00:00').toLocaleDateString('es-ES', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });

/** Fecha corta para el identificador de lote: "27 nov" (con año si no es el actual). */
export function shortDate(iso: string): string {
  const d = new Date(iso + 'T00:00:00');
  return d.toLocaleDateString('es-ES', {
    day: 'numeric',
    month: 'short',
    year: d.getFullYear() === new Date().getFullYear() ? undefined : '2-digit',
  });
}

export function expiryInfo(iso: string | null): {
  state: ExpiryState;
  text: string;
} {
  const n = daysUntil(iso);
  if (n === null || !iso) return { state: 'none', text: '' };
  if (n < 0)
    return {
      state: 'expired',
      text: n === -1 ? 'Caducó ayer' : `Caducó hace ${-n} días`,
    };
  const state = EXPIRY_LEVELS.find((l) => n <= l.maxDays)?.state ?? 'ok';
  if (n === 0) return { state, text: 'Caduca hoy' };
  if (n === 1) return { state, text: 'Caduca mañana' };
  if (state !== 'ok') return { state, text: `Caduca en ${n} días` };
  const date = new Date(iso + 'T00:00:00').toLocaleDateString('es-ES', {
    day: 'numeric',
    month: 'short',
  });
  return { state, text: `Cad. ${date}` };
}

// ---- Congelar ----
/** Caducidad al congelar: conservadora (un congelador doméstico aguanta más). Carne, pescado,
 * verdura y fruta 3 meses; el resto (pan, cocinados, embutido, lácteos…) 2 meses. Nunca la acorta. */
const freezeDays = (category: string | null) =>
  /carne|pescado|marisco|verdura|fruta|ave\b/.test(norm(category ?? '')) ? 85 : 56;

export function frozenExpiry(expiry: string | null, category: string | null): string {
  const d = isoInDays(freezeDays(category));
  return expiry && expiry > d ? expiry : d;
}

/** Al descongelar va al frigorífico y hay que gastarlo pronto: 1 día carne/pescado, 2 el resto. */
export function thawedExpiry(expiry: string | null, category: string | null): string {
  const d = isoInDays(/carne|pescado|marisco|ave\b/.test(norm(category ?? '')) ? 1 : 2);
  return expiry && expiry < d ? expiry : d;
}

/** «Congelado hace 3 semanas»: tiempo en el congelador (sin color: no es urgente). */
export function frozenInfo(iso: string | null): string | null {
  const n = daysUntil(iso);
  if (n === null) return null;
  const d = Math.max(0, -n);
  if (d === 0) return 'Congelado hoy';
  if (d === 1) return 'Congelado ayer';
  if (d < 14) return `Congelado hace ${d} días`;
  if (d < 60) return `Congelado hace ${Math.floor(d / 7)} semanas`;
  return `Congelado hace ${Math.floor(d / 30)} meses`;
}

// ---- Abierto ----
/** Días que aguanta abierto según categoría y nombre (primera regla que coincide; por defecto
 * OPEN_DAYS). Conservador: la leche menos que la mermelada; lo seco casi no cuenta. */
export const OPEN_DAYS = 6;
const OPEN_LIMITS: [RegExp, number][] = [
  [/carne|pescado|marisco|\bave\b|pollo|cocinad|sobras|guiso/, 2],
  [/leche|nata|caldo|gazpacho|zumo|hummus|fiambre|loncha|\bpan\b/, 4],
  [/yogur|postre|tofu|verdura|fruta|ensalada/, 4],
  [/salsa|tomate frito|pesto|bebida vegetal/, 7],
  [/queso|embutido|chorizo|salchichon|jamon|mantequilla/, 14],
  [/mermelada|confitura|ketchup|mostaza|mayonesa|encurtido|aceituna|pepinillo|miel/, 30],
  [
    /cereal|galleta|harina|arroz|pasta|legumbre|cafe|cacao|infusion|\bte\b|azucar|\bsal\b|especia|aceite|vinagre|frutos secos|chocolate/,
    60,
  ],
];
type OpenLot = Pick<Item, 'expiry_date' | 'opened_on'> & Partial<Pick<Item, 'name' | 'category'>>;

/** Margen según las reglas (sin mirar el catálogo). */
export function openLimitByRules(lot: Partial<Pick<Item, 'name' | 'category'>>): number {
  const text = norm(`${lot.category ?? ''} ${lot.name ?? ''}`);
  return OPEN_LIMITS.find(([re]) => re.test(text))?.[1] ?? OPEN_DAYS;
}

/** Margen fijado a mano en el catálogo (lo registra `catalog`; leerlo es reactivo). */
let openOverride: (name: string) => number | null | undefined = () => null;
export function setOpenOverride(fn: typeof openOverride) {
  openOverride = fn;
}

export function openLimit(lot: Partial<Pick<Item, 'name' | 'category'>>): number {
  return (lot.name && openOverride(lot.name)) || openLimitByRules(lot);
}

/** Días abierto pasado el margen (>0 = hay que revisarlo), o null si no está abierto. */
export function openOverdue(lot: OpenLot): number | null {
  const n = daysUntil(lot.opened_on ?? null);
  return n === null ? null : -n - openLimit(lot);
}

/** Prioridad progresiva de lo abierto: el primer tercio del margen no cambia nada; desde ahí cuenta
 * como si caducara en margen − días abierto (6 d: 2 → 4, 3 → 3, 4 → 2, 5 → 1, ≥6 → hoy; nunca
 * «caducado»). Criterio único de orden, avisos 🔔, «Aprovecha» y color del badge 📭. */
function openExpiry(lot: OpenLot): string | null {
  const n = daysUntil(lot.opened_on ?? null);
  if (n === null) return null;
  const days = Math.max(0, -n);
  const limit = openLimit(lot);
  return days < Math.max(1, Math.round(limit / 3)) ? null : isoInDays(Math.max(0, limit - days));
}

export function effectiveExpiry(lot: OpenLot): { date: string | null; byOpen: boolean } {
  const real = lot.expiry_date;
  const open = openExpiry(lot);
  return open && !(real && real <= open)
    ? { date: open, byOpen: true }
    : { date: real, byOpen: false };
}

/** Badge 📭: texto por días abierto; color = urgencia de su caducidad por apertura (la misma que
 * usa el aviso), verde mientras no cuenta. */
export type OpenState = 'fresh' | 'yellow' | 'orange' | 'red' | 'over';

export function openedInfo(
  lot: OpenLot | null | undefined,
): { state: OpenState; text: string; limit: number } | null {
  const n = daysUntil(lot?.opened_on ?? null);
  if (!lot || n === null) return null;
  const days = Math.max(0, -n);
  const s = expiryInfo(openExpiry(lot)).state;
  return {
    state:
      openOverdue(lot)! > 0
        ? 'over'
        : s === 'yellow' || s === 'orange' || s === 'red'
          ? s
          : 'fresh',
    text: days === 0 ? 'Abierto hoy' : days === 1 ? 'Abierto ayer' : `Abierto hace ${days} días`,
    limit: openLimit(lot),
  };
}

/** Urgencia de un lote (color de caducidad) con el texto de lo que la provoca. */
export function lotUrgency(lot: OpenLot): { state: ExpiryState; text: string } {
  const e = effectiveExpiry(lot);
  const info = expiryInfo(e.date);
  return e.byOpen ? { state: info.state, text: openedInfo(lot)!.text } : info;
}

/** Lote abierto (con existencias) de un producto: el que lleva más tiempo abierto. */
export const openLot = <T extends Pick<Item, 'quantity' | 'opened_on'>>(lots: T[]): T | undefined =>
  lots
    .filter((l) => l.quantity > 0 && l.opened_on)
    .sort((a, b) => a.opened_on!.localeCompare(b.opened_on!))[0];

/** Vida útil del catálogo en texto: nombre del atajo si coincide ("1 mes"), si no "N días". */
export function shelfLifeLabel(days: number | null): string {
  if (days === null) return '';
  return (
    EXPIRY_PRESETS.find((p) => p.days === days)?.label ?? (days === 1 ? '1 día' : `${days} días`)
  );
}

/** Normaliza para buscar: sin mayúsculas ni tildes ("platano" encuentra "Plátano"). */
export const norm = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

/** Clave de producto del catálogo (misma idea que backend catalog.key_of: sin mayúsculas). */
export const productKey = (name: string) => name.trim().toLocaleLowerCase('es');

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** 8.73 → «8,73 €». */
export const formatEuros = (v: number) =>
  `${v.toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;

export const pluralLots = (n: number) => (n === 1 ? '1 lote' : `${n} lotes`);

/** Motivo por el que no hay dictado del navegador (se muestra en la hoja de voz). */
export type VoiceIssue = 'unsupported' | 'insecure' | 'policy' | 'denied' | 'service';
export const VOICE_ISSUES: Record<VoiceIssue, string> = {
  unsupported:
    'Este navegador no trae reconocimiento de voz (p. ej. Firefox o Brave). Usa Chrome/Safari o el micrófono del teclado.',
  insecure: 'El dictado necesita HTTPS. Abre la app por su dirección https://.',
  policy:
    'El servidor bloquea el micrófono (cabecera Permissions-Policy). Revisa el proxy: microphone=(self).',
  denied:
    'Permiso de micrófono denegado. Actívalo en los ajustes del sitio (candado de la barra de direcciones) y vuelve a abrir.',
  service:
    'El servicio de voz del sistema no está disponible. En iPhone activa Ajustes › General › Teclado › Dictado; en Android, la app Google.',
};
