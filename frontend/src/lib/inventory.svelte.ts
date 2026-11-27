// Estado global del inventario (Svelte 5 runes). Los componentes leen `inventory` y llaman a sus
// acciones; nunca llaman a la API directamente. Las acciones actualizan el estado local al instante
// (optimista) y revierten si el servidor falla. Tras cada cambio se recarga la lista de la compra,
// porque el backend puede haber añadido/retirado entradas automáticas ("queda poco"); tras altas
// y ediciones, también el catálogo (el backend guarda ahí la versión más reciente del producto).
import { api } from './api';
import { catalog } from './catalog.svelte';
import { shopping } from './shopping.svelte';
import { toast } from './toast.svelte';
import type { Item, ItemCreateInput, ItemInput } from './types';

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

  /** Borra y ofrece "Deshacer" (recrea el producto con los mismos datos). */
  async remove(item: Item) {
    this.items = this.items.filter((i) => i.id !== item.id);
    try {
      await api.deleteItem(item.id);
      shopping.load();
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

  replace(item: Item) {
    const i = this.items.findIndex((x) => x.id === item.id);
    if (i >= 0) this.items[i] = item;
  }
}

export const inventory = new Inventory();
