// Catálogo de productos ("modelos"). El backend lo actualiza solo con cada alta/edición del
// inventario; aquí se lista, se usa para precargar el formulario de alta y se edita a mano.
import { api } from './api';
import { plural, productKey, setOpenOverride } from './labels';
import { toast } from './toast.svelte';
import type { Product, ProductInput } from './types';

class Catalog {
  products = $state<Product[]>([]);
  loaded = $state(false);

  /** clave (nombre o alias sin mayúsculas) → producto. El nombre gana a un alias. */
  byKey = $derived(
    new Map([
      ...this.products.flatMap((p) => p.aliases.map((a) => [productKey(a), p] as const)),
      ...this.products.map((p) => [productKey(p.name), p] as const),
    ]),
  );

  constructor() {
    setOpenOverride((name) => this.find(name)?.open_days);
  }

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

  /** Aprende otros nombres de un producto (p. ej. cómo sale en el ticket). Un alias identifica un
   * solo producto: si era alias de otro, se le quita a ese (si es el nombre de otro, no se aprende).
   * Devuelve cómo deshacerlo si ha cambiado algo. */
  async learnAliases(product: Product, names: string[]): Promise<(() => Promise<void>) | null> {
    const owners = new Map<Product, Set<string>>(); // producto que lo tenía como alias → lo que pierde
    const add: string[] = [];
    for (const n of new Set(names.map((n) => n.trim()))) {
      const k = productKey(n);
      const owner = this.byKey.get(k);
      if (!n || k === productKey(product.name) || owner?.id === product.id) continue;
      if (owner && productKey(owner.name) === k) continue;
      if (owner) owners.set(owner, (owners.get(owner) ?? new Set()).add(k));
      add.push(n);
    }
    if (!add.length) return null;
    const prev = product.aliases;
    for (const [o, keys] of owners)
      await api.updateProduct(o.id, {
        aliases: o.aliases.filter((a) => !keys.has(productKey(a))),
      });
    await api.updateProduct(product.id, { aliases: [...prev, ...add] });
    return async () => {
      await api.updateProduct(product.id, { aliases: prev });
      for (const o of owners.keys()) await api.updateProduct(o.id, { aliases: o.aliases });
    };
  }

  /** Carga el catálogo predeterminado (solo lo que falta) con Deshacer. */
  async loadDefaults() {
    try {
      const { ids } = await api.loadDefaults();
      await this.load();
      if (!ids.length)
        return toast.show('El catálogo predeterminado ya estaba cargado', null, 2500);
      toast.show(`${plural(ids.length, 'producto añadido', 'productos añadidos')} al catálogo`, {
        label: 'Deshacer',
        run: async () => {
          await api.removeDefaults(ids);
          await this.load();
        },
      });
    } catch (e) {
      toast.show(`No se pudo cargar: ${(e as Error).message}`);
    }
  }

  /** Quita los predeterminados que no se han tocado (los tuyos se quedan). Deshacer = recargar. */
  async removeDefaults() {
    try {
      const { removed } = await api.removeDefaults();
      await this.load();
      toast.show(`${plural(removed, 'producto quitado', 'productos quitados')} del catálogo`, {
        label: 'Deshacer',
        run: async () => {
          await api.loadDefaults();
          await this.load();
        },
      });
    } catch (e) {
      toast.show(`No se pudo quitar: ${(e as Error).message}`);
    }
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
    const { id: _id, updated_at: _u, builtin: _b, ...data } = product;
    toast.show(`«${product.name}» quitado del catálogo`, {
      label: 'Deshacer',
      run: () => this.create(data),
    });
  }
}

export const catalog = new Catalog();
