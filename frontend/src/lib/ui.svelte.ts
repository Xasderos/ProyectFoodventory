// Estado de interfaz que sobrevive al cambiar de vista (filtros) o entre sesiones (localStorage).
import { SvelteSet } from 'svelte/reactivity';
import type { Location } from './types';

export type View = 'inventory' | 'shopping' | 'recipes' | 'consumption' | 'products';
export type Tab = Location | 'all';

const LAST_LOCATION_KEY = 'fv:lastLocation';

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

function viewFromHash(): View {
  return VIEW_HASH[location.hash] ?? 'inventory';
}

class Ui {
  /** Vista actual, sincronizada con la URL (#/, #/compra, #/recetas, #/consumo, #/productos) para que funcione "atrás". */
  view = $state<View>(viewFromHash());
  tab = $state<Tab>('all');
  query = $state('');
  /** Ubicación por defecto al añadir desde "Todo": la última usada. */
  lastLocation = $state<Location>((readStorage(LAST_LOCATION_KEY) as Location) || 'fridge');
  /** Productos con varios lotes desplegados en el inventario (clave de producto). */
  expanded = new SvelteSet<string>();

  /** Selector CSS al que debe desplazarse el inventario (desde el resumen de avisos). */
  focus = $state<string | null>(null);

  /** Ir a un producto del inventario: vista Inventario, «Todo», sin búsqueda, y lo resalta. */
  goTo(selector: string) {
    this.tab = 'all';
    this.query = '';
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
    this.lastLocation = l;
    try {
      localStorage.setItem(LAST_LOCATION_KEY, l);
    } catch {
      /* sin persistencia: no pasa nada */
    }
  }
}

export const ui = new Ui();
