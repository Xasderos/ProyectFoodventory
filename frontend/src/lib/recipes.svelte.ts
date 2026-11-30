// Recetas: qué se puede cocinar con lo que hay. Las recetas vienen del backend; la disponibilidad
// se calcula aquí con el inventario (lotes con existencias) y el catálogo (alias, unidad de compra).
// - Ingrediente = nombre + alternativas; vale la primera que haya en casa.
// - Unidades compatibles (g↔kg, ml↔l) se comparan; si no (receta en g, en casa «1 ud» de bolsa),
//   basta con tener algo. Básicos (sin cantidad) nunca faltan.
// - Comprar: lo que falta en la unidad del producto (inventario > catálogo > receta), redondeado
//   hacia arriba; sin forma de medirlo, un envase (1 ud o la cantidad habitual del catálogo).
import { api } from './api';
import { catalog } from './catalog.svelte';
import { inventory } from './inventory.svelte';
import { consumeOrder, expiryInfo, openedInfo, plural, productKey } from './labels';
import { convert, matchExact } from './parse';
import { shopping } from './shopping.svelte';
import { toast } from './toast.svelte';
import type { Item, Recipe, RecipeIngredient, RecipeInput, Unit } from './types';

const SERVINGS_KEY = 'fv:servings';
/** Como mucho faltan tantos ingredientes para salir en «Sugeridas». */
export const MAX_MISSING = 2;

export type IngState = 'ok' | 'some' | 'missing' | 'basic';

export interface IngStatus {
  ing: RecipeIngredient;
  state: IngState;
  need: number | null; // en la unidad de la receta, ya escalado
  have: number | null; // en la unidad de la receta (null = no comparable)
  stock: { name: string; unit: Unit; qty: number } | null; // lo que hay en casa
  buy: { name: string; quantity: number | null; unit: Unit | null } | null;
  urgent: string | null; // «abierto hace 3 días» / «caduca mañana»: conviene usarlo
}

export interface RecipeStatus {
  recipe: Recipe;
  servings: number;
  ings: IngStatus[];
  missing: number; // ingredientes (no básicos) que faltan o no llegan
  have: number; // ingredientes (no básicos) que hay
  total: number;
  urgent: string[]; // nombres de lo que conviene gastar ya
}

function read(): number | null {
  try {
    const n = Number(localStorage.getItem(SERVINGS_KEY));
    return n >= 1 && n <= 20 ? n : null;
  } catch {
    return null;
  }
}

/** Redondeo hacia arriba a algo que se pueda comprar. */
function roundBuy(q: number, unit: Unit): number {
  if (unit === 'unit') return Math.max(1, Math.ceil(q - 1e-9));
  const step = unit === 'g' || unit === 'ml' ? 50 : 0.1;
  return +(Math.ceil(q / step - 1e-9) * step).toFixed(3);
}

/** Cantidad de la receta escalada, con un redondeo amable (½ ud, 5 g). */
function scaled(q: number, unit: Unit | null, f: number): number {
  const x = q * f;
  if (unit === 'unit') return Math.ceil(x * 2 - 1e-9) / 2;
  if (unit === 'g' || unit === 'ml') return Math.max(5, Math.round(x / 5) * 5);
  return +x.toFixed(2);
}

/** Lotes en casa de un nombre (o su alias / singular-plural). */
function lotsFor(name: string): Item[] {
  const p = catalog.find(name);
  const direct =
    inventory.lots.get(productKey(name)) ?? (p && inventory.lots.get(productKey(p.name)));
  if (direct) return direct;
  const heads = [...inventory.lots.values()].map((l) => ({ name: l[l.length - 1].name, lots: l }));
  return matchExact(name, heads)?.lots ?? [];
}

function urgency(lots: Item[]): string | null {
  const live = consumeOrder(lots.filter((l) => l.quantity > 0));
  const open = live.find((l) => l.opened_on);
  if (open) return openedInfo(open.opened_on)!.text.toLowerCase();
  const e = live[0] && expiryInfo(live[0].expiry_date);
  return e && ['red', 'orange', 'yellow'].includes(e.state) ? e.text.toLowerCase() : null;
}

function evaluate(ing: RecipeIngredient, f: number): IngStatus {
  const names = [ing.name, ...ing.alts];
  const found = names.map((n) => ({ n, lots: lotsFor(n) }));
  const inStock = found.find((x) => x.lots.some((l) => l.quantity > 0));
  const known = inStock ?? found.find((x) => x.lots.length);
  const lots = known?.lots ?? [];
  const head = lots[lots.length - 1];
  const stock = head
    ? {
        name: head.name,
        unit: head.unit,
        qty: +lots.reduce((s, l) => s + l.quantity, 0).toFixed(3),
      }
    : null;
  const urgent = inStock ? urgency(inStock.lots) : null;

  if (ing.quantity === null || ing.unit === null)
    return { ing, state: 'basic', need: null, have: null, stock, buy: null, urgent };

  const need = scaled(ing.quantity, ing.unit, f);
  const have = stock ? convert(stock.qty, stock.unit, ing.unit) : 0;
  const short = have === null ? (stock!.qty > 0 ? 0 : need) : Math.max(0, need - have);
  const state: IngState =
    short <= 1e-9 ? 'ok' : (have === null ? stock!.qty : have) > 0 ? 'some' : 'missing';
  if (state === 'ok') return { ing, state, need, have, stock, buy: null, urgent };

  // Qué apuntar en la compra: el producto de casa, si no el del catálogo, si no el nombre.
  const product = stock ? undefined : names.map((n) => catalog.find(n)).find(Boolean);
  const name = stock?.name ?? product?.name ?? ing.name;
  const unit = stock?.unit ?? product?.unit ?? null;
  let quantity: number | null = null;
  if (unit) {
    const c = convert(short, ing.unit, unit);
    quantity = c !== null ? roundBuy(c, unit) : unit === 'unit' ? 1 : (product?.quantity ?? null);
  }
  return { ing, state, need, have, stock, buy: { name, quantity, unit }, urgent };
}

class Recipes {
  list = $state<Recipe[]>([]);
  loaded = $state(false);
  error = $state<string | null>(null);
  /** Raciones elegidas (para todas las recetas); null = las de cada receta. */
  servings = $state<number | null>(read());

  async load() {
    try {
      this.list = await api.listRecipes();
      this.error = null;
    } catch (e) {
      this.error = (e as Error).message;
    } finally {
      this.loaded = true;
    }
  }

  setServings(n: number) {
    this.servings = Math.min(20, Math.max(1, n));
    try {
      localStorage.setItem(SERVINGS_KEY, String(this.servings));
    } catch {
      /* sin persistencia */
    }
  }

  status(recipe: Recipe): RecipeStatus {
    const servings = this.servings ?? recipe.servings;
    const ings = recipe.ingredients.map((i) => evaluate(i, servings / recipe.servings));
    const real = ings.filter((i) => i.state !== 'basic');
    return {
      recipe,
      servings,
      ings,
      missing: real.filter((i) => i.state !== 'ok').length,
      have: real.filter((i) => i.state === 'ok').length,
      total: real.length,
      urgent: ings.filter((i) => i.urgent).map((i) => i.stock!.name),
    };
  }

  /** Las que se ven (sin las predeterminadas borradas). */
  visible = $derived(this.list.filter((r) => !r.hidden));
  hiddenCount = $derived(this.list.length - this.visible.length);

  /** Todas evaluadas (reactivo a inventario, catálogo y raciones). */
  all = $derived(this.visible.map((r) => this.status(r)));

  /** Se pueden hacer ya o faltan ≤ MAX_MISSING; primero lo que aprovecha lo abierto/por caducar. */
  suggested = $derived(
    this.all
      .filter((s) => s.missing <= MAX_MISSING && s.have > 0)
      .sort(
        (a, b) =>
          a.missing - b.missing ||
          b.urgent.length - a.urgent.length ||
          b.have / b.total - a.have / a.total ||
          a.recipe.name.localeCompare(b.recipe.name, 'es'),
      ),
  );

  /** Categorías de todas las recetas, ordenadas. */
  categories = $derived(
    [...new Set(this.visible.map((r) => r.category).filter((c): c is string => !!c))].sort((a, b) =>
      a.localeCompare(b, 'es'),
    ),
  );

  async create(data: RecipeInput): Promise<Recipe> {
    const r = await api.createRecipe(data);
    await this.load();
    return r;
  }

  async update(id: number, data: RecipeInput): Promise<Recipe> {
    const r = await api.updateRecipe(id, data);
    await this.load();
    return r;
  }

  /** Borra una receta con Deshacer: la propia se elimina (Deshacer la vuelve a crear igual); la
   * predeterminada se oculta (Deshacer la restaura). */
  async remove(recipe: Recipe) {
    const { id, builtin, hidden: _h, ...data } = recipe;
    this.list = builtin
      ? this.list.map((r) => (r.id === id ? { ...r, hidden: true } : r))
      : this.list.filter((r) => r.id !== id);
    try {
      await api.deleteRecipe(id);
    } catch (e) {
      await this.load();
      toast.show(`No se pudo borrar: ${(e as Error).message}`);
      return;
    }
    toast.show(`«${recipe.name}» borrada`, {
      label: 'Deshacer',
      run: async () => {
        if (builtin) await api.restoreRecipes([id]);
        else await api.createRecipe(data);
        await this.load();
      },
    });
  }

  /** Vuelve a mostrar todas las predeterminadas borradas. */
  async restoreHidden() {
    try {
      const restored = await api.restoreRecipes();
      await this.load();
      toast.show(
        `${plural(restored.length, 'receta restaurada', 'recetas restauradas')}`,
        null,
        2500,
      );
    } catch (e) {
      toast.show(`No se pudo restaurar: ${(e as Error).message}`);
    }
  }

  async toggleFavorite(recipe: Recipe) {
    const prev = recipe.favorite;
    const cur = this.list.find((r) => r.id === recipe.id);
    if (cur) cur.favorite = !prev;
    try {
      await api.setFavorite(recipe.id, !prev);
      toast.show(
        prev ? `«${recipe.name}» quitada de favoritas` : `«${recipe.name}» en favoritas`,
        null,
        2500,
      );
    } catch (e) {
      if (cur) cur.favorite = prev;
      toast.show(`No se pudo guardar: ${(e as Error).message}`);
    }
  }

  /** Apunta en la compra lo que falta (sube la cantidad si ya estaba apuntado). Un Deshacer. */
  async addMissing(s: RecipeStatus) {
    const buys = s.ings.flatMap((i) => (i.buy ? [i.buy] : []));
    if (!buys.length) return toast.show('Tienes todo lo necesario', null, 2500);
    const undo: (() => Promise<unknown>)[] = [];
    let added = 0;
    try {
      for (const b of buys) {
        const prev = shopping.byKey.get(productKey(b.name));
        if (!prev) {
          const entry = await api.addShopping({ name: b.name, quantity: b.quantity });
          undo.push(() => api.deleteShopping(entry.id));
          added++;
        } else if (b.quantity !== null && prev.quantity !== null && prev.quantity < b.quantity) {
          const old = prev.quantity;
          await api.updateShopping(prev.id, b.quantity);
          undo.push(() => api.updateShopping(prev.id, old));
          added++;
        }
      }
    } catch (e) {
      toast.show(`No se pudo añadir todo: ${(e as Error).message}`);
    }
    await shopping.load();
    if (!added && undo.length === 0)
      return toast.show('Ya estaba todo en la lista de la compra', null, 2500);
    toast.show(
      `${plural(added, 'ingrediente', 'ingredientes')} de «${s.recipe.name}» en la compra`,
      {
        label: 'Deshacer',
        run: async () => {
          for (const u of undo.reverse()) await u().catch(() => {});
          await shopping.load();
        },
      },
      6000,
    );
  }
}

export const recipes = new Recipes();
