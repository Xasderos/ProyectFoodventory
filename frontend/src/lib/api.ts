// Cliente HTTP mínimo. Único punto que conoce las URLs del backend.
import type {
  ItemAddOut,
  OpenOut,
  AuthStatus,
  ConsumeOut,
  Consumption,
  Item,
  ItemCreateInput,
  ItemInput,
  Location,
  Product,
  ProductInput,
  PurchaseOut,
  ReceiptOut,
  Recipe,
  RecipeInput,
  ShoppingEntry,
  ShoppingInput,
  Suggestion,
} from './types';

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

// auth.svelte.ts registra aquí qué hacer ante un 401 (sesión caducada → pantalla de login).
// Se inyecta para evitar una dependencia circular api ↔ auth.
let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn: () => void) => (onUnauthorized = fn);

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init.headers as Record<string, string>) },
  });
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try {
      const body = await res.json();
      // FastAPI: {detail: "texto"} o {detail: [{msg: ...}]} en errores de validación.
      msg = typeof body.detail === 'string' ? body.detail : (body.detail?.[0]?.msg ?? msg);
    } catch {
      /* respuesta sin JSON */
    }
    if (res.status === 401 && !path.startsWith('/auth/')) onUnauthorized();
    throw new ApiError(res.status, msg);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

export const api = {
  // Inventario
  listItems: () => request<Item[]>('/items'),
  createItem: (data: ItemCreateInput) => request<Item>('/items', json('POST', data)),
  /** update_catalog false = solo este lote (el catálogo no cambia). */
  updateItem: (id: number, data: Partial<ItemInput> & { update_catalog?: boolean }) =>
    request<Item>(`/items/${id}`, json('PATCH', data)),
  // track: el − cuenta como consumo (y un + el mismo día lo descuenta); false al deshacer compras
  adjustItem: (id: number, delta: number, track = true) =>
    request<Item>(`/items/${id}/adjust`, json('POST', { delta, track })),
  openItem: (id: number, opened_on: string | null) =>
    request<OpenOut>(`/items/${id}/open`, json('POST', { opened_on })),
  /** + como compra de hoy (corrige antes un − de hoy si correct). quantity omitida = la habitual. */
  addToItem: (id: number, quantity?: number, correct = true) =>
    request<ItemAddOut>(`/items/${id}/add`, json('POST', { quantity, correct })),
  /** frozen_on omitido = lo decide el servidor (hoy al congelar, null al sacarlo). */
  moveItem: (
    id: number,
    location: Location,
    expiry_date: string | null,
    frozen_on?: string | null,
  ) => request<Item>(`/items/${id}/move`, json('POST', { location, expiry_date, frozen_on })),
  deleteItem: (id: number) => request<void>(`/items/${id}`, { method: 'DELETE' }),
  resolveExpired: (id: number, keep: boolean) =>
    request<Item>(`/items/${id}/resolve-expired`, json('POST', { keep })),
  restoreExpired: (id: number, expired_qty: number, expiry_date: string) =>
    request<Item>(`/items/${id}/restore-expired`, json('POST', { expired_qty, expiry_date })),

  // Lista de la compra
  listShopping: () => request<ShoppingEntry[]>('/shopping'),
  addShopping: (data: ShoppingInput) => request<ShoppingEntry>('/shopping', json('POST', data)),
  updateShopping: (id: number, quantity: number) =>
    request<ShoppingEntry>(`/shopping/${id}`, json('PATCH', { quantity })),
  deleteShopping: (id: number) => request<void>(`/shopping/${id}`, { method: 'DELETE' }),
  listSuggestions: () => request<Suggestion[]>('/shopping/suggestions'),
  dismissSuggestion: (name: string) =>
    request<void>('/shopping/suggestions/dismiss', json('POST', { name })),
  undismissSuggestion: (name: string) =>
    request<void>('/shopping/suggestions/undismiss', json('POST', { name })),
  purchase: (id: number, quantity?: number | null) =>
    request<PurchaseOut>(`/shopping/${id}/purchase`, json('POST', { quantity })),
  purchaseAll: () =>
    request<{ results: PurchaseOut[] }>('/shopping/purchase-all', { method: 'POST' }),

  // Tickets (OCR en el servidor): el cuerpo es la imagen tal cual
  scanReceipt: (image: Blob) =>
    request<ReceiptOut>('/receipts/scan', {
      method: 'POST',
      body: image,
      headers: { 'Content-Type': image.type || 'image/jpeg' },
    }),

  // Catálogo de productos
  listProducts: () => request<Product[]>('/products'),
  createProduct: (data: ProductInput) => request<Product>('/products', json('POST', data)),
  updateProduct: (id: number, data: Partial<ProductInput>) =>
    request<Product>(`/products/${id}`, json('PATCH', data)),
  deleteProduct: (id: number) => request<void>(`/products/${id}`, { method: 'DELETE' }),
  // Catálogo predeterminado: cargar (solo lo que falta) · quitar los no tocados (todos o `ids`)
  loadDefaults: () => request<{ ids: number[] }>('/products/defaults', { method: 'POST' }),
  removeDefaults: (ids?: number[]) =>
    request<{ removed: number }>('/products/defaults/remove', json('POST', { ids: ids ?? null })),

  // Historial de consumo: gastar de lotes concretos (reparto FEFO en el cliente) y guardarlo
  consume: (lots: { item_id: number; quantity: number }[], source = 'voice') =>
    request<ConsumeOut>('/consumption', json('POST', { lots, source })),
  undoConsume: (ids: number[]) => request<Item[]>('/consumption/undo', json('POST', { ids })),
  listConsumption: (days = 30) => request<Consumption[]>(`/consumption?days=${days}`),

  // Recetas
  listRecipes: () => request<Recipe[]>('/recipes'),
  setFavorite: (id: number, favorite: boolean) =>
    request<Recipe>(`/recipes/${id}`, json('PATCH', { favorite })),
  createRecipe: (data: RecipeInput) => request<Recipe>('/recipes', json('POST', data)),
  updateRecipe: (id: number, data: RecipeInput) =>
    request<Recipe>(`/recipes/${id}`, json('PUT', data)),
  deleteRecipe: (id: number) => request<void>(`/recipes/${id}`, { method: 'DELETE' }),
  /** Predeterminadas borradas: las de `ids` o todas. */
  restoreRecipes: (ids?: number[]) => request<Recipe[]>('/recipes/restore', json('POST', { ids })),

  // Acceso
  authStatus: () => request<AuthStatus>('/auth/status'),
  login: (password: string) => request<void>('/auth/login', json('POST', { password })),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
};
