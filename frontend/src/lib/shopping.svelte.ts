// Estado de la lista de la compra. Las reglas automáticas (añadir/retirar por "queda poco") las
// aplica el backend; aquí solo recargamos tras cualquier cambio del inventario (inventory.svelte.ts).
import { api } from './api';
import { inventory } from './inventory.svelte';
import { formatQty, unitLabel } from './labels';
import { toast } from './toast.svelte';
import type { Item, ShoppingEntry } from './types';

class Shopping {
  entries = $state<ShoppingEntry[]>([]);
  loaded = $state(false);

  /** item_id → entrada, para marcar en el inventario qué está ya en la lista. */
  byItem = $derived(
    new Map(this.entries.filter((e) => e.item_id !== null).map((e) => [e.item_id!, e])),
  );

  async load() {
    try {
      this.entries = await api.listShopping();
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

  /** Marcar como comprado: si está vinculado, suma la cantidad al inventario. */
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
    if (out.item) inventory.replace(out.item);
    await this.load(); // puede haber vuelto a entrar si sigue "bajo"
    const msg =
      out.item && out.added
        ? `${out.item.name}: +${formatQty(out.added)} ${unitLabel(out.item.unit)} al inventario`
        : `«${entry.name}» comprado`;
    toast.show(msg, {
      label: 'Deshacer',
      run: async () => {
        if (out.item && out.added) inventory.replace(await api.adjustItem(out.item.id, -out.added));
        await this.restore(entry);
      },
    });
  }

  private async restore(entry: ShoppingEntry) {
    await api.addShopping({ name: entry.name, item_id: entry.item_id, quantity: entry.quantity });
    await this.load();
  }

  private upsert(entry: ShoppingEntry) {
    const i = this.entries.findIndex((e) => e.id === entry.id);
    if (i >= 0) this.entries[i] = entry;
    else this.entries.push(entry);
  }
}

export const shopping = new Shopping();
