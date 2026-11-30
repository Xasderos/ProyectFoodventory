// Alta semiautomática (voz y tickets). Las filas ya revisadas por el usuario se convierten en
// operaciones normales de la API, con un único «Deshacer» para todo el lote:
// - Al inventario: si el producto está en la compra vinculado → se marca comprado (como deslizar en
//   la lista: lote nuevo o repone); si no → lote nuevo con los datos del catálogo. Una entrada de
//   texto libre con ese nombre se quita de la lista (ya está comprado).
// - A la compra: alta por nombre (el backend la vincula si existe el producto) con la cantidad
//   dicha pasada a la unidad del producto (también si solo está en el catálogo).
// - Gastar (voz, «me he comido dos yogures»; también desde la vista Compra): resta de los lotes en
//   casa en orden FEFO; sin cantidad dicha = todo lo que queda. Lo que no está en casa se ignora.
//   Va en una sola petición que además lo guarda en el historial de consumo (/api/consumption).
// - Quitar (voz, «ya no necesito pan ni huevos»): borra esas entradas de la lista de la compra.
// - Tickets: si una línea acaba en un producto con otro nombre (casada por palabras o renombrada a
//   mano, también a un producto nuevo), ese nombre del ticket se guarda como alias → la próxima vez
//   casa exacto. Si era alias de otro producto, pasa a ser solo del nuevo (ver aliasFor).
import { api } from './api';
import { catalog } from './catalog.svelte';
import { fefo, freezeTarget, inventory } from './inventory.svelte';
import { formatQty, frozenExpiry, isoInDays, plural, productKey, unitLabel } from './labels';
import { convert, matchExact, matchFuzzy, type ParsedRow } from './parse';
import { shopping } from './shopping.svelte';
import { toast } from './toast.svelte';
import type { Item, Location, Product, ReceiptLine, ShoppingEntry, Unit } from './types';

export interface Resolved {
  name: string; // nombre final (el del catálogo/inventario si coincide)
  quantity: number;
  unit: Unit;
  product?: Product;
  lots: Item[];
  entry?: ShoppingEntry; // ya en la lista de la compra
}

/** Fila → producto concreto. La cantidad dicha se pasa a la unidad del producto (g↔kg, ml↔l);
 * «2 botes» de algo que va en l/kg = 2 × su cantidad habitual. Sin cantidad = la habitual (o 1). */
export function resolve(row: ParsedRow): Resolved {
  const product = matchExact(row.name, catalog.products);
  // Sin catálogo, vale un producto del inventario con nombre parecido («huevos» → «Huevo»).
  const known =
    product ??
    matchExact(
      row.name,
      [...inventory.lots.values()].map((l) => l[0]),
    );
  const lots = known ? inventory.lotsOf(known) : [];
  const last = lots[lots.length - 1];
  const name = product?.name ?? last?.name ?? row.name;
  const base: Unit | null = last?.unit ?? product?.unit ?? null;
  const usual = product?.quantity ?? last?.full_quantity ?? null;
  const said: Unit = row.unit ?? 'unit';
  let quantity = row.quantity ?? usual ?? 1;
  let unit: Unit = base ?? said;
  if (row.quantity !== null && base) {
    const c = convert(row.quantity, said, base);
    if (c !== null) quantity = c;
    else if (said === 'unit' && usual) quantity = +(row.quantity * usual).toFixed(3);
    else unit = said; // unidades incompatibles: se respeta lo dicho
  }
  // En la lista: por el nombre final o, si es texto libre, por lo dicho («pan» → «Pan»).
  const entry = shopping.byKey.get(productKey(name)) ?? matchExact(row.name, shopping.entries);
  return { name, quantity, unit, product, lots, entry };
}

/** Cuánto se gastaría de una fila (en la unidad del producto) y lo que hay en casa; null si no hay
 * existencias o la unidad dicha no se puede convertir. */
export function consumeAmount(
  row: ParsedRow,
  r = resolve(row),
): { qty: number; stock: number } | null {
  const stock = +r.lots.reduce((s, l) => s + l.quantity, 0).toFixed(3);
  if (stock <= 0 || r.unit !== r.lots[r.lots.length - 1].unit) return null;
  return { qty: row.quantity === null ? stock : Math.min(r.quantity, stock), stock };
}

/** Fila revisable (voz o ticket) con lo ajustado a mano en su desplegable. */
export type IngestRow = ParsedRow & {
  location?: Location; // elegida para esta fila (si no, la habitual del producto)
  expiry?: string | null; // undefined = automática (catálogo; ampliada si se congela)
  category?: string | null;
  learn?: boolean; // ticket: recordar el nombre leído como alias (por defecto sí)
};

export interface Plan extends Resolved {
  location: Location;
  expiry: string | null;
  category: string | null;
  base: Location; // donde iría sin tocar nada
  known: boolean; // en catálogo o en casa: sus datos habituales no se cambian desde aquí
}

/** Nombre del ticket que se aprendería como alias del nombre final de la fila, y el producto al que
 * se le quitaría (si ya era alias de otro). null si coincide, ya es su alias o es el nombre de otro
 * producto (los nombres y alias identifican un solo producto). */
export function aliasFor(
  row: IngestRow,
  r = resolve(row),
): { alias: string; from: Product | undefined } | null {
  const alias = row.source?.trim();
  if (!alias || productKey(alias) === productKey(r.name)) return null;
  const owner = catalog.byKey.get(productKey(alias));
  if (owner && (owner.id === r.product?.id || productKey(owner.name) === productKey(alias)))
    return null;
  return { alias, from: owner };
}

/** Cómo quedaría la fila al añadirla al inventario. Un producto conocido que se manda al congelador
 * lleva la caducidad ampliada (como «Congelar»). */
export function plan(row: IngestRow, fallback: Location, r = resolve(row)): Plan {
  const p = r.product;
  const last = r.lots[r.lots.length - 1];
  const known = !!(p || last);
  const base = p?.location ?? last?.location ?? fallback;
  const baseExpiry = p?.expiry_days != null ? isoInDays(p.expiry_days) : null;
  const category =
    row.category !== undefined ? row.category : (p?.category ?? last?.category ?? null);
  const location = row.location ?? base;
  const expiry =
    row.expiry !== undefined
      ? row.expiry
      : location === 'freezer' && base !== 'freezer'
        ? frozenExpiry(baseExpiry, category)
        : baseExpiry;
  return { ...r, location, expiry, category, base, known };
}

/** Voz «congela el pollo»: todos sus lotes en casa fuera del congelador. «Descongela…»: solo el
 * lote congelado que se gastará primero (lo que se va a comer). */
export function freezeLots(row: ParsedRow, frozen: boolean, r = resolve(row)): Item[] {
  if (!frozen) {
    const lot = freezeTarget(r.lots, false);
    return lot ? [lot] : [];
  }
  return r.lots.filter((l) => l.quantity > 0 && l.location !== 'freezer');
}

export type TicketRow = ParsedRow & { raw: string; price: number | null };

/** Líneas del ticket → filas, con el nombre del catálogo si casa (lo decide el servidor, que
 * entiende abreviaturas y errores de OCR; si no, por palabras aquí). */
export function ticketRows(lines: ReceiptLine[]): TicketRow[] {
  return lines.map((l) => ({
    name: l.match ?? matchFuzzy(l.name, catalog.products)?.name ?? l.name,
    quantity: l.quantity,
    unit: l.unit,
    source: l.name,
    raw: l.raw,
    price: l.price,
  }));
}

type Undo = () => Promise<unknown>;

class Ingest {
  /** Foto del ticket → filas interpretadas, el texto del OCR y la comprobación con el TOTAL. */
  async scan(file: File) {
    // Ticket digital (PDF del correo): va tal cual, el servidor lee su texto sin OCR. Algunos
    // selectores de ficheros no dan el tipo: se deduce de la extensión.
    const pdf = isPdf(file);
    const body = pdf ? new Blob([file], { type: 'application/pdf' }) : await prepareImage(file);
    const out = await api.scanReceipt(body);
    const { store, total, sum } = out;
    return { rows: ticketRows(out.lines), text: out.text, store, total, sum };
  }

  /** Alta al inventario. Lo elegido en la fila (ubicación, caducidad) se aplica al lote con
   * `move`, sin tocar el catálogo: congelar algo una vez no cambia dónde se guarda siempre. Un
   * producto nuevo sí se crea con lo elegido (es su primera vez: el catálogo lo aprende). */
  async toInventory(rows: IngestRow[], location: Location) {
    const undo: Undo[] = [];
    let bought = 0;
    let failed = 0;
    const used = new Set<number>(); // entradas ya tachadas en esta tanda (mismo producto 2 veces)
    for (const row of rows) {
      const r = plan(row, location);
      if (r.entry && used.has(r.entry.id)) r.entry = undefined;
      if (r.entry) used.add(r.entry.id);
      try {
        let item: Item;
        if (r.entry?.item_id != null && r.lots.length) {
          const out = await api.purchase(r.entry.id, r.quantity);
          undo.push(() => shopping.undoPurchase(out, false));
          bought++;
          if (!out.item) continue;
          item = out.item;
        } else {
          const p = r.product;
          const last = r.lots[r.lots.length - 1];
          item = await api.createItem({
            name: r.name,
            quantity: r.quantity,
            unit: r.unit,
            location: r.known ? r.base : r.location,
            category: r.category,
            expiry_date: !r.known
              ? r.expiry
              : p?.expiry_days != null
                ? isoInDays(p.expiry_days)
                : null,
            low_alert: p ? p.low_alert : (last?.low_alert ?? 0),
            notes: null,
          });
          const id = item.id;
          undo.push(() => api.deleteItem(id));
          if (r.entry) {
            const e = r.entry; // texto libre: ya está comprado
            await api.deleteShopping(e.id);
            undo.push(() => api.addShopping({ name: e.name, quantity: e.quantity }));
            bought++;
          }
        }
        // Caducidad: la elegida; si no, la del lote recién creado/comprado (ampliada al congelarlo).
        const expiry =
          row.expiry !== undefined
            ? row.expiry
            : r.location === 'freezer' && item.location !== 'freezer'
              ? frozenExpiry(item.expiry_date, r.category)
              : item.expiry_date;
        if (item.location !== r.location || item.expiry_date !== expiry) {
          const prev = { id: item.id, location: item.location, expiry: item.expiry_date };
          await api.moveItem(item.id, r.location, expiry);
          undo.push(() => api.moveItem(prev.id, prev.location, prev.expiry));
        }
      } catch {
        failed++;
      }
    }
    await this.learn(rows, undo);
    await this.finish(undo, summary(rows.length - failed, failed, 'al inventario', bought));
  }

  /** Gasta (FEFO) y lo guarda en el historial, todo en una petición; 1 Deshacer. */
  async consume(rows: ParsedRow[]) {
    const left = new Map<number, number>(); // lo que queda de cada lote tras las filas anteriores
    const lots: { item_id: number; quantity: number }[] = [];
    const done: string[] = [];
    let skipped = 0;
    for (const row of rows) {
      const r = resolve(row);
      const a = consumeAmount(row, r);
      const taken = a ? fefo(r.lots, a.qty, (l) => left.get(l.id) ?? l.quantity) : [];
      if (!a || !taken.length) {
        skipped++;
        continue;
      }
      for (const [lot, t] of taken) {
        left.set(lot.id, +((left.get(lot.id) ?? lot.quantity) - t).toFixed(3));
        lots.push({ item_id: lot.id, quantity: t });
      }
      done.push(
        a.qty >= a.stock
          ? `${r.name} (agotado)`
          : `${r.name} −${formatQty(a.qty)} ${unitLabel(r.unit)}`,
      );
    }
    const undo: Undo[] = [];
    if (lots.length) {
      try {
        const out = await api.consume(lots);
        out.items.forEach((i) => inventory.replace(i));
        const ids = out.entries.map((e) => e.id);
        undo.push(() => api.undoConsume(ids));
      } catch (e) {
        toast.show(`No se pudo gastar: ${(e as Error).message}`);
        return;
      }
    }
    const msg =
      (done.length ? `Gastado: ${done.join(', ')}` : 'No se ha gastado nada') +
      (skipped ? ` · ${skipped} sin existencias en casa` : '');
    await this.finish(undo, msg);
  }

  /** «Congela/descongela…»: mueve esos lotes (sin tocar el catálogo); 1 Deshacer. */
  async freeze(rows: ParsedRow[], frozen: boolean) {
    const lots = new Map<number, Item>();
    for (const row of rows) for (const l of freezeLots(row, frozen)) lots.set(l.id, l);
    if (!lots.size) toast.show(frozen ? 'Nada que congelar' : 'Nada que descongelar');
    else await inventory.freeze([...lots.values()], frozen);
  }

  /** «Ya no necesito…»: quita esas entradas de la lista de la compra; 1 Deshacer. */
  async remove(rows: ParsedRow[]) {
    const undo: Undo[] = [];
    const done = new Set<number>();
    let missing = 0;
    for (const row of rows) {
      const e = resolve(row).entry;
      if (!e || done.has(e.id)) {
        missing += e ? 0 : 1;
        continue;
      }
      try {
        await api.deleteShopping(e.id);
        done.add(e.id);
        undo.push(() =>
          api.addShopping({ name: e.name, item_id: e.item_id, quantity: e.quantity }),
        );
      } catch {
        missing++;
      }
    }
    await this.finish(
      undo,
      `${plural(done.size, 'quitado', 'quitados')} de la lista` +
        (missing ? ` · ${missing} no estaba${missing > 1 ? 'n' : ''}` : ''),
    );
  }

  async toShopping(rows: IngestRow[]) {
    const undo: Undo[] = [];
    let failed = 0;
    for (const row of rows) {
      const r = resolve(row);
      const prev = r.entry;
      if (prev && row.quantity === null) continue; // ya está y no se ha dicho cantidad
      try {
        const entry = await api.addShopping({
          name: r.name,
          // Sin cantidad dicha: la decide el backend (lo que falta o la habitual del catálogo).
          quantity: row.quantity !== null && (r.lots.length || r.product) ? r.quantity : undefined,
        });
        if (!prev) undo.push(() => api.deleteShopping(entry.id));
        else if (prev.quantity !== null) {
          const q = prev.quantity;
          undo.push(() => api.updateShopping(prev.id, q));
        }
      } catch {
        failed++;
      }
    }
    await this.learn(rows, undo);
    await this.finish(undo, summary(rows.length - failed, failed, 'a la compra'));
  }

  /** Nombres del ticket que han acabado en otro producto → alias de ese producto. Tras el alta,
   * con el catálogo recargado: un producto nuevo (renombrado a mano) también los aprende. */
  private async learn(rows: IngestRow[], undo: Undo[]) {
    if (!rows.some((r) => r.source && r.learn !== false)) return;
    await catalog.load();
    const byProduct = new Map<Product, string[]>();
    for (const row of rows) {
      if (row.learn === false) continue;
      const r = resolve(row);
      const a = r.product && aliasFor(row, r);
      if (a) byProduct.set(r.product!, [...(byProduct.get(r.product!) ?? []), a.alias]);
    }
    for (const [p, names] of byProduct) {
      try {
        const back = await catalog.learnAliases(p, names);
        if (back) undo.push(back);
      } catch {
        /* conflicto con otro producto: no se aprende */
      }
    }
  }

  private async finish(undo: Undo[], msg: string) {
    await Promise.all([inventory.refresh(), shopping.load(), catalog.load()]);
    toast.show(
      msg,
      undo.length
        ? {
            label: 'Deshacer',
            run: async () => {
              for (const u of [...undo].reverse()) await u().catch(() => {});
              await Promise.all([inventory.refresh(), shopping.load()]);
            },
          }
        : null,
      8000,
    );
  }
}

export const ingest = new Ingest();

const summary = (ok: number, failed: number, where: string, bought = 0) =>
  `${plural(ok, 'producto añadido', 'productos añadidos')} ${where}` +
  (bought ? ` · ${bought} tachados de la lista` : '') +
  (failed ? ` · ${failed} con error` : '');

/** Foto → JPEG en escala de grises. Se amplía si es pequeña (fotos de WhatsApp/capturas: la letra
 * del ticket queda por debajo de lo que Tesseract lee bien) y se limita a 4000 px. Contraste suave:
 * uno fuerte satura las sombras de un ticket arrugado (el binarizado local lo hace el servidor). */
async function prepareImage(file: File): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file);
    const long = Math.max(bmp.width, bmp.height);
    const k = Math.min(2.5, Math.max(3200, Math.min(long, 4000)) / long);
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bmp.width * k);
    canvas.height = Math.round(bmp.height * k);
    const ctx = canvas.getContext('2d')!;
    ctx.imageSmoothingQuality = 'high';
    ctx.filter = 'grayscale(1) contrast(1.15)';
    ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, 'image/jpeg', 0.88));
    return blob ?? file;
  } catch {
    return file; // formato que el navegador no decodifica (p. ej. HEIC): se envía tal cual
  }
}

export const isPdf = (file: File) =>
  file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
