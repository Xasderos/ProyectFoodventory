// Estado de interfaz que sobrevive al cambiar de vista (filtros) o entre sesiones (localStorage).
import type { Location } from './types';

export type View = 'inventory' | 'shopping';
export type Tab = Location | 'all';

const LAST_LOCATION_KEY = 'fv:lastLocation';

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // modo privado / almacenamiento bloqueado
  }
}

function viewFromHash(): View {
  return location.hash === '#/compra' ? 'shopping' : 'inventory';
}

class Ui {
  /** Vista actual, sincronizada con la URL (#/ y #/compra) para que funcione "atrás". */
  view = $state<View>(viewFromHash());
  tab = $state<Tab>('all');
  query = $state('');
  /** Ubicación por defecto al añadir desde "Todo": la última usada. */
  lastLocation = $state<Location>((readStorage(LAST_LOCATION_KEY) as Location) || 'fridge');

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
