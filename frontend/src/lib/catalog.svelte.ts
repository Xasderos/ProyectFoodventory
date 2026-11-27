// Catálogo de productos ("modelos"). El backend lo actualiza solo con cada alta/edición del
// inventario; aquí se lista, se usa para precargar el formulario de alta y se edita a mano.
import { api } from './api';
import { productKey } from './labels';
import { toast } from './toast.svelte';
import type { Product, ProductInput } from './types';

class Catalog {
  products = $state<Product[]>([]);
  loaded = $state(false);

  /** clave (nombre sin mayúsculas) → producto. */
  byKey = $derived(new Map(this.products.map((p) => [productKey(p.name), p])));

  find(name: string): Product | undefined {
    return name.trim() ? this.byKey.get(productKey(name)) : undefined;
  }

  async load() {
    try {
      this.products = await api.listProducts();
      this.loaded = true;
    } catch {
      /* el error de conexión ya lo muestra la vista de inventario */
    }
  }

  async create(data: ProductInput) {
    const p = await api.createProduct(data);
    await this.load();
    return p;
  }

  async update(id: number, data: Partial<ProductInput>) {
    const p = await api.updateProduct(id, data);
    await this.load();
    return p;
  }

  /** Borra del catálogo (no toca el inventario) y ofrece "Deshacer". */
  async remove(product: Product) {
    this.products = this.products.filter((p) => p.id !== product.id);
    try {
      await api.deleteProduct(product.id);
    } catch (e) {
      await this.load();
      toast.show(`No se pudo borrar: ${(e as Error).message}`);
      return;
    }
    const { id: _id, updated_at: _u, ...data } = product;
    toast.show(`«${product.name}» quitado del catálogo`, {
      label: 'Deshacer',
      run: () => this.create(data),
    });
  }
}

export const catalog = new Catalog();
