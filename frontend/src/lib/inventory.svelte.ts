// Estado global del inventario (Svelte 5 runes). Los componentes leen `inventory` y llaman a sus
// acciones; nunca llaman a la API directamente. Las acciones actualizan el estado local al instante
// (optimista) y revierten si el servidor falla.
import { api } from './api';
import { toast } from './toast.svelte';
import type { Item, ItemInput } from './types';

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

  async create(data: ItemInput) {
    const item = await api.createItem(data);
    this.items.push(item);
    return item;
  }

  async update(id: number, data: Partial<ItemInput>) {
    const item = await api.updateItem(id, data);
    this.replace(item);
    return item;
  }

  async adjust(item: Item, delta: number) {
    const prev = item.quantity;
    item.quantity = Math.max(0, +(prev + delta).toFixed(3));
    try {
      this.replace(await api.adjustItem(item.id, delta));
    } catch (e) {
      item.quantity = prev;
      toast.show(`No se pudo actualizar: ${(e as Error).message}`);
    }
  }

  /** Borra y ofrece "Deshacer" (recrea el producto con los mismos datos). */
  async remove(item: Item) {
    this.items = this.items.filter((i) => i.id !== item.id);
    try {
      await api.deleteItem(item.id);
    } catch (e) {
      this.items.push(item);
      toast.show(`No se pudo borrar: ${(e as Error).message}`);
      return;
    }
    const { id: _id, created_at: _c, updated_at: _u, ...data } = item;
    toast.show(`«${item.name}» eliminado`, {
      label: 'Deshacer',
      run: () => this.create(data),
    });
  }

  private replace(item: Item) {
    const i = this.items.findIndex((x) => x.id === item.id);
    if (i >= 0) this.items[i] = item;
  }
}

export const inventory = new Inventory();
