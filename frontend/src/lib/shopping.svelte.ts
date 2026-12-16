// Estado de la lista de la compra. Las reglas automáticas (añadir/retirar por "queda poco") las
// aplica el backend; aquí solo recargamos tras cualquier cambio del inventario (inventory.svelte.ts).
import { api } from './api';
import { inventory } from './inventory.svelte';
import { formatQty, plural, productKey, unitLabel } from './labels';
import { toast } from './toast.svelte';
import type { Item, PurchaseOut, ShoppingEntry, Suggestion } from './types';

class Shopping {
  entries = $state<ShoppingEntry[]>([]);
  /** Compras sugeridas (media semanal de consumo): aparte, el usuario decide si añadirlas. */
  suggestions = $state<Suggestion[]>([]);
  loaded = $state(false);

  /** clave de producto (nombre) → entrada: marca en inventario/catálogo qué está ya en la lista
   * (vale para todos los lotes y también para entradas de texto libre con el mismo nombre). */
  byKey = $derived(new Map(this.entries.map((e) => [productKey(e.name), e])));

  has(name: string): boolean {
    return this.byKey.has(productKey(name));
  }

  async load() {
    try {
      const [entries, suggestions] = await Promise.all([
        api.listShopping(),
        api.listSuggestions().catch(() => this.suggestions),
      ]);
      this.entries = entries;
      this.suggestions = suggestions;
      this.loaded = true;
    } catch {
      /* el error de conexión ya lo muestra la vista de inventario */
    }
  }

  /** Alta por texto (si coincide con un producto, el backend la vincula). */
  async addByName(name: string) {
    const entry = await api.addShopping({ name });
    this.upsert(entry);
    return entry;
  }

  /** Desde el catálogo: por nombre (se vincula al inventario si existe), con Deshacer. */
  async addProduct(name: string) {
    if (this.has(name)) return toast.show(`«${name}» ya está en la lista de la compra`, null, 2500);
    try {
      const entry = await this.addByName(name);
      toast.show(`«${name}» añadido a la compra`, {
        label: 'Deshacer',
        run: async () => {
          await api.deleteShopping(entry.id);
          await this.load();
        },
      });
    } catch (e) {
      toast.show(`No se pudo añadir: ${(e as Error).message}`);
    }
  }

  async addItem(item: Item) {
    this.upsert(await api.addShopping({ name: item.name, item_id: item.id }));
    toast.show(`«${item.name}» añadido a la compra`, null, 2500);
  }

  async setQuantity(entry: ShoppingEntry, quantity: number) {
    const prev = entry.quantity;
    entry.quantity = quantity;
    try {
      this.upsert(await api.updateShopping(entry.id, quantity));
    } catch (e) {
      entry.quantity = prev;
      toast.show(`No se pudo actualizar: ${(e as Error).message}`);
    }
  }

  /** Aceptar sugerencias: entran en la lista con su cantidad. Un solo Deshacer. */
  async acceptSuggestions(list: Suggestion[]) {
    const names = new Set(list.map((s) => s.name));
    this.suggestions = this.suggestions.filter((s) => !names.has(s.name));
    const added: ShoppingEntry[] = [];
    try {
      for (const s of list) {
        const entry = await api.addShopping({ name: s.name, quantity: s.quantity });
        added.push(entry);
        this.upsert(entry);
      }
    } catch (e) {
      toast.show(`No se pudo añadir: ${(e as Error).message}`);
    }
    await this.load();
    if (!added.length) return;
    toast.show(
      added.length === 1
        ? `«${added[0].name}» añadido a la compra`
        : `${plural(added.length, 'sugerencia añadida', 'sugerencias añadidas')} a la compra`,
      {
        label: 'Deshacer',
        run: async () => {
          for (const e of added) await api.deleteShopping(e.id);
          await this.load();
        },
      },
    );
  }

  /** «Ahora no»: deja de sugerirse unos días (en el servidor: igual en todos los dispositivos). */
  async dismissSuggestion(s: Suggestion) {
    this.suggestions = this.suggestions.filter((x) => x !== s);
    try {
      await api.dismissSuggestion(s.name);
    } catch (e) {
      this.suggestions.push(s);
      toast.show(`No se pudo descartar: ${(e as Error).message}`);
      return;
    }
    toast.show(`«${s.name}» no se sugerirá esta semana`, {
      label: 'Deshacer',
      run: async () => {
        await api.undismissSuggestion(s.name);
        await this.load();
      },
    });
  }

  /** Quitar de la lista sin comprar. */
  async remove(entry: ShoppingEntry) {
    this.entries = this.entries.filter((e) => e.id !== entry.id);
    try {
      await api.deleteShopping(entry.id);
    } catch (e) {
      this.entries.push(entry);
      toast.show(`No se pudo quitar: ${(e as Error).message}`);
      return;
    }
    toast.show(`«${entry.name}» quitado de la lista`, {
      label: 'Deshacer',
      run: () => this.restore(entry),
    });
  }

  /** Marcar como comprado: si está vinculado, entra en el inventario (lote nuevo con la fecha de
   * hoy si aún quedaba, o repone el lote agotado). */
  async purchase(entry: ShoppingEntry) {
    this.entries = this.entries.filter((e) => e.id !== entry.id);
    let out;
    try {
      out = await api.purchase(entry.id);
    } catch (e) {
      this.entries.push(entry);
      toast.show(`No se pudo marcar: ${(e as Error).message}`);
      return;
    }
    const { item, added, created } = out;
    if (item) inventory.replace(item);
    await this.load(); // puede haber vuelto a entrar si sigue "bajo"
    const msg =
      item && added
        ? `${item.name}: +${formatQty(added)} ${unitLabel(item.unit)} ${created ? '(lote nuevo)' : 'al inventario'}`
        : `«${entry.name}» comprado`;
    toast.show(msg, { label: 'Deshacer', run: () => this.undoPurchase(out) });
  }

  /** «Comprar todo» (al volver del súper): todo de una vez en el servidor, un solo Deshacer. */
  async purchaseAll() {
    const before = this.entries;
    this.entries = [];
    let results: PurchaseOut[];
    try {
      ({ results } = await api.purchaseAll());
    } catch (e) {
      this.entries = before;
      toast.show(`No se pudo marcar: ${(e as Error).message}`);
      return;
    }
    for (const { item } of results) if (item) inventory.replace(item);
    await this.load();
    const n = results.filter((r) => r.added).length;
    toast.show(
      `${plural(results.length, 'producto comprado', 'productos comprados')}` +
        (n ? ` · ${n} al inventario` : ''),
      {
        label: 'Deshacer',
        run: async () => {
          for (const r of [...results].reverse()) await this.undoPurchase(r, false);
          await this.load();
        },
      },
      8000,
    );
  }

  /** Deshace una compra: quita el lote nuevo (o lo añadido) y vuelve a poner la entrada. */
  async undoPurchase({ entry, item, added, created }: PurchaseOut, reload = true) {
    if (item && created) {
      await api.deleteItem(item.id);
      inventory.drop(item.id);
    } else if (item && added) inventory.replace(await api.adjustItem(item.id, -added, false));
    await api.addShopping({ name: entry.name, item_id: entry.item_id, quantity: entry.quantity });
    if (reload) await this.load();
  }

  private async restore(entry: ShoppingEntry) {
    await api.addShopping({
      name: entry.name,
      item_id: entry.item_id,
      quantity: entry.quantity,
    });
    await this.load();
  }

  private upsert(entry: ShoppingEntry) {
    const i = this.entries.findIndex((e) => e.id === entry.id);
    if (i >= 0) this.entries[i] = entry;
    else this.entries.push(entry);
  }
}

export const shopping = new Shopping();
