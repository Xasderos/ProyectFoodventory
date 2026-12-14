// Estado global del inventario (Svelte 5 runes). Los componentes leen `inventory` y llaman a sus
// acciones; nunca llaman a la API directamente. Las acciones actualizan el estado local al instante
// (optimista) y revierten si el servidor falla. Tras cada cambio se recarga la lista de la compra,
// porque el backend puede haber añadido/retirado entradas automáticas ("queda poco"); tras altas
// y ediciones, también el catálogo (el backend guarda ahí la versión más reciente del producto).
// Lotes: varios Items con el mismo nombre son el mismo producto (cada uno con su fecha de compra).
import { api } from './api';
import { catalog } from './catalog.svelte';
import {
  consumeOrder,
  formatQty,
  frozenExpiry,
  thawedExpiry,
  isoInDays,
  MAX_EMPTY_LOTS,
  pluralLots,
  productKey,
  unitLabel,
} from './labels';
import { shopping } from './shopping.svelte';
import { toast } from './toast.svelte';
import type {
  Item,
  ItemAddOut,
  ItemCreateInput,
  ItemInput,
  Location,
  OpenOut,
  Product,
  ShoppingEntry,
} from './types';

class Inventory {
  items = $state<Item[]>([]);
  loading = $state(true);
  error = $state<string | null>(null);

  /** Categorías ya usadas, para autocompletar. */
  categories = $derived(
    [...new Set(this.items.map((i) => i.category).filter((c): c is string => !!c))].sort((a, b) =>
      a.localeCompare(b, 'es'),
    ),
  );

  /** clave de producto → lotes, del más antiguo al más reciente. */
  lots = $derived.by(() => {
    const map = new Map<string, Item[]>();
    for (const i of [...this.items].sort((a, b) => a.id - b.id)) {
      const k = productKey(i.name);
      map.set(k, [...(map.get(k) ?? []), i]);
    }
    return map;
  });

  lotsOf(item: Pick<Item, 'name'>): Item[] {
    return this.lots.get(productKey(item.name)) ?? [];
  }

  async load() {
    this.loading = true;
    try {
      this.items = await api.listItems();
      this.loadedAt = Date.now();
      this.error = null;
    } catch (e) {
      this.error = (e as Error).message;
    } finally {
      this.loading = false;
    }
  }

  /** Lotes dados por agotado al caducar, pendientes de revisar (aviso «Caducado»). */
  expired = $derived(this.items.filter((i) => i.expired_qty !== null));

  private loadedAt = 0;

  /** Recarga sin pantalla de «Cargando…» (volver a la app, lotes borrados por el servidor). */
  async refresh() {
    try {
      this.items = await api.listItems();
      this.loadedAt = Date.now();
    } catch {
      /* se reintentará en la siguiente carga */
    }
  }

  /** Al volver a la app tras un rato: datos frescos (otro dispositivo, caducados de hoy). */
  refreshIfStale(ms = 60_000) {
    if (Date.now() - this.loadedAt > ms) return this.refresh();
  }

  /** El backend guarda como mucho MAX_EMPTY_LOTS lotes agotados por producto y borra los más
   * antiguos: si aquí hay más, es que ha borrado alguno → recargar. */
  private checkPruned(name: string) {
    if (this.lotsOf({ name }).filter((l) => l.quantity <= 0).length > MAX_EMPTY_LOTS)
      this.refresh();
  }

  /** Aviso «Caducado»: keep = «Sigue bueno» (recupera la cantidad, sin fecha) · si no, «Tirado». */
  async resolveExpired(item: Item, keep: boolean) {
    const { id, expired_qty: qty, expiry_date: date } = item;
    try {
      this.replace(await api.resolveExpired(id, keep));
      this.checkPruned(item.name);
      shopping.load();
      toast.show(
        keep
          ? `«${item.name}»: recuperado ${formatQty(qty ?? 0)} ${unitLabel(item.unit)} (sin fecha)`
          : `«${item.name}» tirado`,
        qty && date
          ? {
              label: 'Deshacer',
              run: async () => {
                try {
                  this.replace(await api.restoreExpired(id, qty, date));
                } catch {
                  await this.refresh(); // p. ej. ya borrado del histórico
                }
                shopping.load();
              },
            }
          : null,
      );
    } catch (e) {
      toast.show(`No se pudo actualizar: ${(e as Error).message}`);
    }
  }

  async create(data: ItemCreateInput) {
    const item = await api.createItem(data);
    this.items.push(item);
    shopping.load();
    catalog.load(); // el alta actualiza el catálogo de productos
    return item;
  }

  /** updateCatalog false = el cambio queda solo en este lote (el catálogo no se toca). */
  async update(id: number, data: Partial<ItemInput>, updateCatalog = true) {
    const item = await api.updateItem(id, { ...data, update_catalog: updateCatalog });
    this.replace(item);
    shopping.load();
    if (updateCatalog) catalog.load();
    return item;
  }

  async adjust(item: Item, delta: number) {
    const prev = item.quantity;
    item.quantity = Math.max(0, +(prev + delta).toFixed(3));
    try {
      this.replace(await api.adjustItem(item.id, delta));
      this.checkPruned(item.name);
      shopping.load();
    } catch (e) {
      item.quantity = prev;
      toast.show(`No se pudo actualizar: ${(e as Error).message}`);
    }
  }

  /** +/− sobre varios lotes del mismo producto. − gasta primero lo que caduca antes (FEFO) y, si no
   * basta, sigue con el siguiente lote; + es una compra (addPurchase sobre el lote más reciente).
   * Si el − toca varios lotes, ofrece «Deshacer» (devuelve a cada lote lo que se le quitó). */
  async consume(lots: Item[], delta: number) {
    if (delta > 0) return this.addPurchase(newest(lots), delta);
    const taken = await this.spend(lots, -delta);
    if (taken.length < 2) return;
    const total = +taken.reduce((s, [, t]) => s + t, 0).toFixed(3);
    const { name, unit } = taken[0][0];
    toast.show(`${name}: −${formatQty(total)} ${unitLabel(unit)} de ${pluralLots(taken.length)}`, {
      label: 'Deshacer',
      run: async () => {
        // Por id: el objeto del lote puede haberse reemplazado al responder el servidor.
        for (const [lot, take] of taken) {
          const cur = this.items.find((i) => i.id === lot.id);
          if (cur) await this.adjust(cur, take);
        }
      },
    });
  }

  /** Gasta `amount` de los lotes en orden FEFO (sin toast). Devuelve [lote, cantidad quitada]. */
  async spend(lots: Item[], amount: number): Promise<[Item, number][]> {
    const taken = fefo(lots, amount);
    await Promise.all(taken.map(([lot, take]) => this.adjust(lot, -take)));
    return taken;
  }

  /** Botón «Abrir»: abre hoy el lote que se gastaría primero; si tiene varias unidades, solo una
   * (el servidor la separa en un lote propio). Deshacer = cerrarla (vuelve a su lote). */
  async open(lots: Item[]) {
    const lot = consumeOrder(lots.filter((l) => l.quantity > 0))[0];
    if (!lot) return;
    const out = await this.setOpened(lot, isoInDays(0));
    const piece = out?.items[0];
    if (piece)
      toast.show(`«${lot.name}» abierto${piece.id !== lot.id ? ' (1 ud)' : ''}`, {
        label: 'Deshacer',
        run: () => this.setOpened(piece, null),
      });
  }

  /** «Cerrar» un lote abierto (vuelve a juntarse con su lote si se separó al abrir), con Deshacer
   * (lo vuelve a abrir con su fecha). Devuelve si el lote ha dejado de existir (fusionado). */
  async close(lot: Item): Promise<boolean> {
    const date = lot.opened_on;
    const out = await this.setOpened(lot, null);
    if (!out) return false;
    const target = out.items[0];
    toast.show(`«${lot.name}» cerrado`, {
      label: 'Deshacer',
      run: () => this.setOpened(target, date),
    });
    return out.removed.includes(lot.id);
  }

  /** Abierto desde `date` (null = cerrado). Abrir un lote cerrado de varias ud separa una; cerrar
   * puede fusionarla de nuevo: se aplican los lotes que devuelve el servidor. */
  async setOpened(lot: Item, date: string | null): Promise<OpenOut | null> {
    const cur = this.items.find((i) => i.id === lot.id);
    if (!cur) return null;
    try {
      const out = await api.openItem(lot.id, date);
      out.removed.forEach((id) => this.drop(id));
      out.items.forEach((i) => this.replace(i));
      if (out.removed.length || out.items.length > 1) shopping.load();
      return out;
    } catch (e) {
      toast.show(`No se pudo actualizar: ${(e as Error).message}`);
      return null;
    }
  }

  /** «+» como compra de hoy: corrige antes un − de hoy (salvo correct=false); lo demás va al lote
   * comprado hoy o a uno nuevo (caducidad = hoy + vida útil). Sin cantidad = la habitual. Deshacer
   * si ha entrado algo como compra. */
  async addPurchase(lot: Item, quantity?: number, correct = true) {
    let out: ItemAddOut;
    try {
      out = await api.addToItem(lot.id, quantity, correct);
    } catch (e) {
      toast.show(`No se pudo añadir: ${(e as Error).message}`);
      return;
    }
    const { item, added, created, fixed, corrected } = out;
    if (fixed) this.replace(fixed);
    if (item) this.replace(item);
    this.checkPruned(lot.name);
    shopping.load();
    if (!item || !added) return;
    toast.show(
      `${item.name}: +${formatQty(added)} ${unitLabel(item.unit)} ${created ? '(lote nuevo de hoy)' : 'al lote de hoy'}`,
      {
        label: 'Deshacer',
        run: async () => {
          if (created) {
            await api.deleteItem(item.id);
            this.drop(item.id);
          } else this.replace(await api.adjustItem(item.id, -added, false));
          if (fixed && corrected) this.replace(await api.adjustItem(fixed.id, -corrected));
          shopping.load();
        },
      },
    );
  }

  /** Comprado (desde Consumo): lote nuevo con la cantidad habitual. Con lotes en casa, como el +
   * (sin corregir el − de hoy); si no, alta con los datos del catálogo. */
  async addByName(name: string) {
    const lots = this.lotsOf({ name });
    if (lots.length) return this.addPurchase(newest(lots), undefined, false);
    const p = catalog.find(name);
    if (p) return this.addFromCatalog(p);
    toast.show(`«${name}» ya no está en el inventario ni en el catálogo`);
  }

  /** Alta directa en el inventario con los datos del catálogo, con Deshacer. */
  async addFromCatalog(p: Product) {
    const isLot = this.lotsOf(p).length > 0;
    try {
      const item = await this.create({
        name: p.name,
        quantity: p.quantity,
        unit: p.unit,
        location: p.location,
        category: p.category,
        low_alert: p.low_alert,
        expiry_date: p.expiry_days === null ? null : isoInDays(p.expiry_days),
        notes: null,
      });
      toast.show(`«${p.name}» añadido al inventario${isLot ? ' (lote nuevo)' : ''}`, {
        label: 'Deshacer',
        run: () => this.remove(item),
      });
    } catch (err) {
      toast.show(`No se pudo añadir: ${(err as Error).message}`);
    }
  }

  /** Congelar (→ congelador, caducidad ampliada) o descongelar (→ frigorífico, gastar pronto)
   * esos lotes. No toca el catálogo. Optimista, 1 Deshacer para todos. */
  async freeze(lots: Item[], frozen: boolean) {
    const done: { lot: Item; prev: Pick<Item, 'location' | 'expiry_date' | 'frozen_on'> }[] = [];
    for (const lot of lots) {
      const cur = this.items.find((i) => i.id === lot.id);
      if (!cur) continue;
      const prev = {
        location: cur.location,
        expiry_date: cur.expiry_date,
        frozen_on: cur.frozen_on,
      };
      const expiry = (frozen ? frozenExpiry : thawedExpiry)(cur.expiry_date, cur.category);
      if (await this.move(cur, frozen ? 'freezer' : 'fridge', expiry))
        done.push({ lot: cur, prev });
    }
    if (!done.length) return;
    const names = [...new Set(done.map((d) => d.lot.name))].join(', ');
    toast.show(frozen ? `Congelado: ${names}` : `Descongelado (al frigorífico): ${names}`, {
      label: 'Deshacer',
      run: async () => {
        for (const { lot, prev } of done)
          await this.move(lot, prev.location, prev.expiry_date, prev.frozen_on);
      },
    });
  }

  private async move(
    lot: Item,
    location: Location,
    expiry: string | null,
    frozenOn?: string | null,
  ): Promise<boolean> {
    const cur = this.items.find((i) => i.id === lot.id);
    if (!cur) return false;
    const prev = { location: cur.location, expiry_date: cur.expiry_date, frozen_on: cur.frozen_on };
    const frozen_on =
      frozenOn !== undefined
        ? frozenOn
        : location !== 'freezer'
          ? null
          : cur.location === 'freezer'
            ? cur.frozen_on
            : isoInDays(0);
    Object.assign(cur, { location, expiry_date: expiry, frozen_on });
    try {
      this.replace(await api.moveItem(lot.id, location, expiry, frozenOn));
      shopping.load();
      return true;
    } catch (e) {
      Object.assign(cur, prev);
      toast.show(`No se pudo mover: ${(e as Error).message}`);
      return false;
    }
  }

  /** Borra y ofrece "Deshacer" (recrea el lote con los mismos datos y fecha).
   * toShopping: además lo apunta en la compra (texto libre; deshacer lo quita). */
  async remove(item: Item, { toShopping = false } = {}) {
    this.drop(item.id);
    let entry: ShoppingEntry | undefined;
    try {
      await api.deleteItem(item.id);
      if (toShopping) entry = await api.addShopping({ name: item.name });
    } catch (e) {
      await this.load();
      toast.show(`No se pudo borrar: ${(e as Error).message}`);
      return;
    } finally {
      shopping.load();
    }
    const { id: _id, created_at: _c, updated_at: _u, ...data } = item;
    toast.show(entry ? `«${item.name}» eliminado y en la compra` : `«${item.name}» eliminado`, {
      label: 'Deshacer',
      run: async () => {
        if (entry) await api.deleteShopping(entry.id).catch(() => {}); // ya quitada: da igual
        await this.create(data);
      },
    });
  }

  /** Cambio que viene del servidor (p. ej. una compra): actualiza o añade el lote. */
  replace(item: Item) {
    const i = this.items.findIndex((x) => x.id === item.id);
    if (i >= 0) this.items[i] = item;
    else this.items.push(item);
  }

  /** Quita un lote del estado local (sin llamar a la API). */
  drop(id: number) {
    this.items = this.items.filter((i) => i.id !== id);
  }
}

export const inventory = new Inventory();

/** Lote más reciente (el último comprado). */
export const newest = (lots: Item[]) => lots.reduce((a, b) => (b.id > a.id ? b : a));

/** Lote a congelar (el que se gastará el último) o a descongelar (el que se gastará primero). */
export function freezeTarget(lots: Item[], frozen: boolean): Item | undefined {
  const c = consumeOrder(
    lots.filter((l) => l.quantity > 0 && (l.location === 'freezer') !== frozen),
  );
  return frozen ? c[c.length - 1] : c[0];
}

/** Reparto FEFO de `amount` entre los lotes: [lote, cantidad a quitar]. `stock` = lo disponible de
 * cada lote (por defecto su cantidad; al gastar varias filas seguidas, lo que queda tras las previas). */
export function fefo(
  lots: Item[],
  amount: number,
  stock: (l: Item) => number = (l) => l.quantity,
): [Item, number][] {
  let left = amount;
  const taken: [Item, number][] = [];
  for (const lot of consumeOrder(lots)) {
    if (left <= 0) break;
    const take = +Math.min(stock(lot), left).toFixed(3);
    if (take <= 0) continue;
    left = +(left - take).toFixed(3);
    taken.push([lot, take]);
  }
  return taken;
}
