// Estado de interfaz que sobrevive al cambiar de vista (filtros) o entre sesiones (localStorage).
import { SvelteSet } from 'svelte/reactivity';
import { kindOf, locationsOf } from './labels';
import type { Kind, Location } from './types';

export type View = 'inventory' | 'shopping' | 'recipes' | 'consumption' | 'products';
export type Tab = Location | 'all';
/** Orden del inventario: caduca antes (por defecto), nombre, compra más reciente, menos stock. */
export type Sort = 'expiry' | 'az' | 'za' | 'recent' | 'stock';
/** Filtro rápido del inventario (uno a la vez); ver InventoryView `passes`. */
export type Show = 'all' | 'exp3' | 'exp7' | 'exp30' | 'noexp' | 'opened' | 'low' | 'new';

/** Agrupación de la lista de la compra: sin agrupar, por inventario o por categoría (pasillos). */
export type ShopGroup = 'none' | 'kind' | 'category';

const SHOP_GROUP_KEY = 'fv:shopGroup';
const LAST_LOCATION_KEY = 'fv:lastLocation'; // + ':home' para el inventario del hogar
const KIND_KEY = 'fv:kind';
const SORT_KEY = 'fv:sort';
const SPENT_KEY = 'fv:showSpent';
const SUGGEST_KEY = 'fv:showSuggest'; // '0' = plegadas (desplegadas por defecto)

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // modo privado / almacenamiento bloqueado
  }
}

const VIEW_HASH: Record<string, View> = {
  '#/compra': 'shopping',
  '#/recetas': 'recipes',
  '#/consumo': 'consumption',
  '#/productos': 'products',
};

function writeStorage(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* sin persistencia: no pasa nada */
  }
}

const lastKey = (k: Kind) => (k === 'food' ? LAST_LOCATION_KEY : `${LAST_LOCATION_KEY}:${k}`);
function readLast(k: Kind): Location {
  const l = readStorage(lastKey(k)) as Location | null;
  return l && kindOf(l) === k ? l : locationsOf(k)[0].value;
}

function viewFromHash(): View {
  return VIEW_HASH[location.hash] ?? 'inventory';
}

class Ui {
  /** Vista actual, sincronizada con la URL (#/, #/compra, #/recetas, #/consumo, #/productos) para que funcione "atrás". */
  view = $state<View>(viewFromHash());
  /** Inventario visible: alimentos u hogar (misma lista de la compra). */
  kind = $state<Kind>(readStorage(KIND_KEY) === 'home' ? 'home' : 'food');
  tab = $state<Tab>('all');
  query = $state('');
  sort = $state<Sort>((readStorage(SORT_KEY) as Sort) || 'expiry');
  show = $state<Show>('all');
  shopGroup = $state<ShopGroup>((readStorage(SHOP_GROUP_KEY) as ShopGroup) || 'none');
  /** Categorías marcadas en el filtro ('' = sin categoría). Vacío = todas. */
  categories = new SvelteSet<string>();
  /** Última ubicación usada en cada inventario (por defecto al añadir desde «Todo»). */
  last = $state<Record<Kind, Location>>({ food: readLast('food'), home: readLast('home') });
  /** Ubicación por defecto al añadir desde "Todo": la última usada en el inventario visible. */
  get lastLocation(): Location {
    return this.last[this.kind];
  }
  /** Ubicación para un alta desde la vista actual: la pestaña o la última usada. */
  get newLocation(): Location {
    return this.tab === 'all' ? this.lastLocation : this.tab;
  }
  get filtered() {
    return this.show !== 'all' || this.categories.size > 0;
  }
  /** Gastados desplegados bajo su divisor (orden «caduca antes»); plegados por defecto. */
  showSpent = $state(readStorage(SPENT_KEY) === '1');
  /** Compras sugeridas desplegadas en la lista de la compra. */
  showSuggest = $state(readStorage(SUGGEST_KEY) !== '0');
  /** Productos con varios lotes desplegados en el inventario (clave de producto). */
  expanded = new SvelteSet<string>();

  /** Selector CSS al que debe desplazarse el inventario (desde el resumen de avisos). */
  focus = $state<string | null>(null);

  setKind(k: Kind) {
    if (k === this.kind) return;
    this.kind = k;
    this.tab = 'all';
    this.categories.clear();
    writeStorage(KIND_KEY, k);
  }

  setSort(s: Sort) {
    this.sort = s;
    writeStorage(SORT_KEY, s);
  }

  toggleSpent() {
    this.showSpent = !this.showSpent;
    writeStorage(SPENT_KEY, this.showSpent ? '1' : '');
  }

  toggleSuggest() {
    this.showSuggest = !this.showSuggest;
    writeStorage(SUGGEST_KEY, this.showSuggest ? '' : '0');
  }

  setShopGroup(g: ShopGroup) {
    this.shopGroup = g;
    writeStorage(SHOP_GROUP_KEY, g);
  }

  clearFilters() {
    this.show = 'all';
    this.categories.clear();
  }

  /** Ir a un producto del inventario: vista Inventario, su inventario, «Todo», sin búsqueda ni
   * filtros, y lo resalta. */
  goTo(selector: string, kind?: Kind) {
    if (kind) this.setKind(kind);
    this.tab = 'all';
    this.query = '';
    this.clearFilters();
    this.showSpent = true; // puede ir a un agotado (sin guardar: es temporal)
    this.focus = selector;
    if (this.view !== 'inventory') location.hash = '#/';
  }

  toggleExpanded(key: string) {
    if (!this.expanded.delete(key)) this.expanded.add(key);
  }

  constructor() {
    window.addEventListener('hashchange', () => (this.view = viewFromHash()));
  }

  rememberLocation(l: Location) {
    const k = kindOf(l);
    this.last[k] = l;
    writeStorage(lastKey(k), l);
  }
}

export const ui = new Ui();
