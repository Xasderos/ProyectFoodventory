// Estado global del inventario (Svelte 5 runes). Los componentes leen `inventory` y llaman a sus
// acciones; nunca llaman a la API directamente. Las acciones actualizan el estado local al instante
// (optimista) y revierten si el servidor falla. Tras cada cambio se recarga la lista de la compra,
// porque el backend puede haber añadido/retirado entradas automáticas ("queda poco"); tras altas
// y ediciones, también el catálogo (el backend guarda ahí la versión más reciente del producto).
// Lotes: varios Items con el mismo nombre son el mismo producto (cada uno con su fecha de compra).
import { api } from './api';
import { catalog } from './catalog.svelte';
import { consumeOrder, formatQty, pluralLots, productKey, unitLabel } from './labels';
import { shopping } from './shopping.svelte';
import { toast } from './toast.svelte';
import type { Item, ItemCreateInput, ItemInput, ShoppingEntry } from './types';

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
      this.error = null;
    } catch (e) {
      this.error = (e as Error).message;
    } finally {
      this.loading = false;
    }
  }

  async create(data: ItemCreateInput) {
    const item = await api.createItem(data);
    this.items.push(item);
    shopping.load();
    catalog.load(); // el alta actualiza el catálogo de productos
    return item;
  }

  async update(id: number, data: Partial<ItemInput>) {
    const item = await api.updateItem(id, data);
    this.replace(item);
    shopping.load();
    catalog.load();
    return item;
  }

  async adjust(item: Item, delta: number) {
    const prev = item.quantity;
    item.quantity = Math.max(0, +(prev + delta).toFixed(3));
    try {
      this.replace(await api.adjustItem(item.id, delta));
      shopping.load();
    } catch (e) {
      item.quantity = prev;
      toast.show(`No se pudo actualizar: ${(e as Error).message}`);
    }
  }

  /** Lote al que va un + en un producto agrupado: deshace el último − (rellena el lote que se está
   * gastando o, si está lleno, el anterior ya gastado); si nada se ha gastado, el más reciente. */
  refillTarget(lots: Item[]): Item {
    const order = consumeOrder(lots);
    const i = order.findIndex((l) => l.quantity > 0);
    if (i >= 0 && order[i].quantity < order[i].full_quantity) return order[i];
    if (i !== 0) return order[(i < 0 ? order.length : i) - 1];
    return lots.reduce((a, b) => (b.id > a.id ? b : a));
  }

  /** +/− sobre varios lotes del mismo producto. − gasta primero lo que caduca antes (FEFO) y, si no
   * basta, sigue con el siguiente lote; + va a refillTarget(). Si el − toca varios lotes, ofrece
   * «Deshacer» (devuelve a cada lote lo que se le quitó). */
  async consume(lots: Item[], delta: number) {
    if (delta > 0) return this.adjust(this.refillTarget(lots), delta);
    let left = -delta;
    const taken: [Item, number][] = [];
    for (const lot of consumeOrder(lots)) {
      if (left <= 0) break;
      const take = Math.min(lot.quantity, left);
      if (take <= 0) continue;
      left = +(left - take).toFixed(3);
      taken.push([lot, take]);
    }
    await Promise.all(taken.map(([lot, take]) => this.adjust(lot, -take)));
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
