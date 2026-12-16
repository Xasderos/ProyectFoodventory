// Resumen de avisos del inventario (campana de la navegación), uno por producto con su aviso más
// urgente. Prioridad: caducado > abierto pasado de margen > caduca ≤1 día > ≤3 días > agotado >
// ≤7 días > queda poco. Lo abierto cuenta con su caducidad efectiva (`effectiveExpiry`).
import { inventory } from './inventory.svelte';
import {
  consumeOrder,
  daysUntil,
  effectiveExpiry,
  isLow,
  kindOf,
  lotUrgency,
  openLimit,
  openLot,
  openOverdue,
  shortDate,
} from './labels';
import { shopping } from './shopping.svelte';
import type { Item, Kind } from './types';

export type AlertLevel = 'expired' | 'opened' | 'red' | 'orange' | 'empty' | 'yellow' | 'low';

export const ALERT_ORDER: AlertLevel[] = [
  'expired',
  'opened',
  'red',
  'orange',
  'empty',
  'yellow',
  'low',
];

export interface Alert {
  key: string; // clave de producto
  kind: Kind; // inventario donde está (alimentos/hogar)
  name: string;
  level: AlertLevel;
  text: string;
  more: string[]; // otros avisos del mismo producto
  inList: boolean;
  expiredLot?: Item; // lote marcado como caducado (para ir a su aviso)
}

class Alerts {
  list = $derived.by(() => {
    const out: Alert[] = [];
    for (const [key, lots] of inventory.lots) {
      const name = lots[lots.length - 1].name;
      const found: { level: AlertLevel; text: string }[] = [];
      const flagged = lots.find((l) => l.expired_qty !== null);
      if (flagged)
        found.push({
          level: 'expired',
          text: `Caducado el ${shortDate(flagged.expiry_date!)}`,
        });
      // Abierto pasado de su margen (catálogo o reglas): revisar si sigue bueno.
      const open = openLot(lots);
      const over = open && openOverdue(open)! > 0;
      if (over)
        found.push({
          level: 'opened',
          text: `Abierto hace ${-daysUntil(open.opened_on)!} días (aguanta ${openLimit(open)})`,
        });
      const next = consumeOrder(lots.filter((l) => l.quantity > 0))[0];
      const e = next && lotUrgency(next); // abierto ≥⅓ del margen sube progresivamente
      // Si ya avisa como pasado de margen, no repite el mismo lote por apertura.
      const dup = over && next === open && effectiveExpiry(next).byOpen;
      if (e && !dup && ['expired', 'red', 'orange', 'yellow'].includes(e.state))
        found.push({ level: e.state as AlertLevel, text: e.text });
      if (isLow(lots)) {
        const empty = lots.every((l) => l.quantity <= 0);
        found.push({ level: empty ? 'empty' : 'low', text: empty ? 'Agotado' : 'Queda poco' });
      }
      if (!found.length) continue;
      found.sort((a, b) => ALERT_ORDER.indexOf(a.level) - ALERT_ORDER.indexOf(b.level));
      out.push({
        key,
        kind: kindOf(lots[lots.length - 1].location),
        name,
        level: found[0].level,
        text: found[0].text,
        more: found.slice(1).map((f) => f.text),
        inList: shopping.byKey.has(key),
        expiredLot: flagged,
      });
    }
    return out.sort(
      (a, b) =>
        ALERT_ORDER.indexOf(a.level) - ALERT_ORDER.indexOf(b.level) ||
        a.name.localeCompare(b.name, 'es'),
    );
  });

  /** Nivel más grave (color de la campana). */
  top = $derived(this.list[0]?.level ?? null);
}

export const alerts = new Alerts();
