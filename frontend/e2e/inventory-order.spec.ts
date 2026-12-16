// Orden «caduca antes» (abiertos con prioridad progresiva, sin fecha detrás) y divisor
// «Gastados» plegable al final, con su estado recordado.
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

const day = (n: number) => {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return d.toLocaleDateString('sv'); // YYYY-MM-DD local
};

async function reset(request: APIRequestContext) {
  for (const it of await (await request.get('/api/items')).json())
    await request.delete(`/api/items/${it.id}`);
}

async function add(request: APIRequestContext, data: Record<string, unknown>) {
  const r = await request.post('/api/items', {
    data: { unit: 'unit', location: 'fridge', quantity: 1, ...data },
  });
  expect(r.ok(), await r.text()).toBeTruthy();
}

/** Claves de producto de las tarjetas visibles, en orden. */
const order = (page: Page) =>
  page.locator('[data-key]').evaluateAll((els) => els.map((e) => e.getAttribute('data-key')));

test.beforeEach(async ({ request, page }) => {
  await reset(request);
  await add(request, { name: 'Yogur', expiry_date: day(10) });
  await add(request, { name: 'Leche', expiry_date: day(2) });
  await add(request, { name: 'Pan' }); // sin fecha
  // Abierto hace 3 días con margen 4 (nata): cuenta como si caducara mañana → delante de la leche.
  await add(request, { name: 'Nata', expiry_date: day(20), opened_on: day(-3) });
  await add(request, { name: 'Arroz', quantity: 0, full_quantity: 1, location: 'cupboard' });
  await page.addInitScript(() => {
    if (!sessionStorage.getItem('e2e')) {
      localStorage.clear(); // orden por defecto y gastados plegados
      sessionStorage.setItem('e2e', '1');
    }
  });
});

test('orden por caducidad efectiva y gastados al final', async ({ page }) => {
  await page.goto('/#/');
  await expect(page.locator('[data-key="nata"]')).toBeVisible();
  expect(await order(page)).toEqual(['nata', 'leche', 'yogur', 'pan']);

  const divider = page.getByRole('button', { name: /Gastados \(1\)/ });
  await expect(divider).toHaveAttribute('aria-expanded', 'false');
  await expect(page.locator('[data-key="arroz"]')).toHaveCount(0);
});

test('«Gastados» se despliega, se recuerda y se vuelve a plegar', async ({ page }) => {
  await page.goto('/#/');
  const divider = page.getByRole('button', { name: /Gastados \(1\)/ });
  await divider.click();
  await expect(divider).toHaveAttribute('aria-expanded', 'true');
  expect(await order(page)).toEqual(['nata', 'leche', 'yogur', 'pan', 'arroz']);

  await page.reload(); // fv:showSpent
  await expect(page.locator('[data-key="arroz"]')).toBeVisible();

  await page.getByRole('button', { name: /Gastados \(1\)/ }).click();
  await expect(page.locator('[data-key="arroz"]')).toHaveCount(0);
});

test('el divisor solo aparece ordenando por caducidad', async ({ page }) => {
  await page.goto('/#/');
  await expect(page.getByRole('button', { name: /Gastados/ })).toBeVisible();
  await page.evaluate(() => localStorage.setItem('fv:sort', 'az'));
  await page.reload();
  await expect(page.locator('[data-key="nata"]')).toBeVisible();
  await expect(page.getByRole('button', { name: /Gastados/ })).toHaveCount(0);
  expect(await order(page)).toEqual(['arroz', 'leche', 'nata', 'pan', 'yogur']);
});

test('margen de abierto fijado en el catálogo: avisa al pasarlo', async ({ page, request }) => {
  const products = await (await request.get('/api/products')).json();
  const nata = products.find((p: { name: string }) => p.name === 'Nata');
  await request.patch(`/api/products/${nata.id}`, { data: { open_days: 2 } });
  try {
    await page.goto('/#/');
    await expect(page.locator('[data-key="nata"] .badge.open-over')).toBeVisible();
    await page.getByRole('button', { name: /avisos?$/ }).click();
    await expect(page.getByRole('heading', { name: /Abiertos hace demasiado/ })).toBeVisible();
    await expect(page.getByText('Abierto hace 3 días (aguanta 2)')).toBeVisible();
  } finally {
    await request.patch(`/api/products/${nata.id}`, { data: { open_days: null } });
  }
});
