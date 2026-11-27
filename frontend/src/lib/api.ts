// Cliente HTTP mínimo. Único punto que conoce las URLs del backend.
import type { Item, ItemInput } from './types';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init.headers },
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
    throw new ApiError(res.status, msg);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const api = {
  listItems: () => request<Item[]>('/items'),
  createItem: (data: ItemInput) => request<Item>('/items', { method: 'POST', body: JSON.stringify(data) }),
  updateItem: (id: number, data: Partial<ItemInput>) =>
    request<Item>(`/items/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  adjustItem: (id: number, delta: number) =>
    request<Item>(`/items/${id}/adjust`, { method: 'POST', body: JSON.stringify({ delta }) }),
  deleteItem: (id: number) => request<void>(`/items/${id}`, { method: 'DELETE' }),
};
