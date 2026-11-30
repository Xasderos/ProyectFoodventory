// Interpretación de texto libre en productos: dictado por voz («dos litros de leche, seis huevos y
// pan») o lista escrita (una línea por producto: «1 Carne / 1 Leche / 12 Huevos») y casamiento de nombres (voz y tickets) con el catálogo. Sin dependencias ni red.
import { norm } from './labels';
import type { Product, Unit } from './types';

export interface ParsedRow {
  name: string;
  quantity: number | null; // null = no se dijo (se usará la del catálogo o 1)
  unit: Unit | null;
  source?: string; // nombre tal como salía en el ticket (para aprenderlo como alias)
}

const NUMBERS: Record<string, number> = {
  cero: 0,
  un: 1,
  uno: 1,
  una: 1,
  dos: 2,
  tres: 3,
  cuatro: 4,
  cinco: 5,
  seis: 6,
  siete: 7,
  ocho: 8,
  nueve: 9,
  diez: 10,
  once: 11,
  doce: 12,
  trece: 13,
  catorce: 14,
  quince: 15,
  dieciseis: 16,
  diecisiete: 17,
  dieciocho: 18,
  diecinueve: 19,
  veinte: 20,
  veintiun: 21,
  veintiuno: 21,
  veintiuna: 21,
  veintidos: 22,
  veintitres: 23,
  veinticuatro: 24,
  veinticinco: 25,
  veintiseis: 26,
  veintisiete: 27,
  veintiocho: 28,
  veintinueve: 29,
  treinta: 30,
  cuarenta: 40,
  cincuenta: 50,
  sesenta: 60,
  setenta: 70,
  ochenta: 80,
  noventa: 90,
  cien: 100,
  ciento: 100,
  doscientos: 200,
  doscientas: 200,
  trescientos: 300,
  trescientas: 300,
  cuatrocientos: 400,
  cuatrocientas: 400,
  quinientos: 500,
  quinientas: 500,
  seiscientos: 600,
  seiscientas: 600,
  setecientos: 700,
  setecientas: 700,
  ochocientos: 800,
  ochocientas: 800,
  novecientos: 900,
  novecientas: 900,
  mil: 1000,
  medio: 0.5,
  media: 0.5,
};

const UNITS: Record<string, Unit> = {
  unidad: 'unit',
  unidades: 'unit',
  ud: 'unit',
  uds: 'unit',
  gramo: 'g',
  gramos: 'g',
  g: 'g',
  gr: 'g',
  grs: 'g',
  kilo: 'kg',
  kilos: 'kg',
  kilogramo: 'kg',
  kilogramos: 'kg',
  kg: 'kg',
  litro: 'l',
  litros: 'l',
  l: 'l',
  mililitro: 'ml',
  mililitros: 'ml',
  ml: 'ml',
};

// Envases: cuentan como unidades y no forman parte del nombre («2 latas de atún» = 2 ud Atún).
const CONTAINERS = new Set(
  (
    'paquete paquetes bote botes lata latas botella botellas bolsa bolsas barra barras tarro ' +
    'tarros brick bricks caja cajas carton cartones bandeja bandejas pack packs pieza piezas ' +
    'tableta tabletas sobre sobres manojo manojos malla mallas rollo rollos'
  ).split(' '),
);
// Verbos que piden gastar/quitar del inventario («me he comido dos yogures», «se acabó la leche»).
const CONSUME_VERBS = new Set(
  (
    'gasta gastar gastado gastada gastados gastadas gaste quita quitar quitado quitada quitados ' +
    'quitadas quite tira tiramos consume consumir consumido consumida consumidos consumidas tirar tirado ' +
    'tirada tirados tiradas tire come comido comidos comi bebido bebidos bebi ' +
    'acabado acabada acabados acabadas acabo acabaron usado usada usados usadas use ' +
    'saca sacar sacado gastamos quitamos comimos bebimos'
  ).split(' '),
);
const ADD_VERBS = new Set(
  'anade anadir anademe apunta apuntar pon poner compra comprar comprado mete meter falta faltan'.split(
    ' ',
  ),
);
// Quitar de la lista de la compra: «ya no necesito…», «no hace falta…», «sobra…», «borra…».
const REMOVE_VERBS = new Set('borra borrar borrad olvida olvidate olvidad sobra sobran'.split(' '));
// Tras «no»: «no necesito», «no hace falta», «no compres»…
const NEED = new Set(
  'necesito necesitamos necesitas hace hacen quiero queremos compres compreis compramos comprar'.split(
    ' ',
  ),
);
// En la vista Compra, «quita…» se refiere a la lista (en el inventario es gastar).
const LIST_REMOVE = new Set('quita quitar quite quitamos quitad saca sacar'.split(' '));
// Congelar/descongelar lotes que ya están en casa («congela el pollo», «he descongelado el pan»).
const FREEZE_VERBS = new Set(
  'congela congelar congelado congelada congelados congeladas congele congelo congelamos'.split(
    ' ',
  ),
);
const THAW_VERBS = new Set(
  (
    'descongela descongelar descongelado descongelada descongelados descongeladas descongele ' +
    'descongelo descongelamos saca sacar'
  ).split(' '),
);
// Auxiliares y pronombres que preceden al verbo («me he», «se ha», «ya hemos»).
const AUX = new Set('me nos se te ya he hemos ha han has hay'.split(' '));
const FILLERS = new Set([
  ...ADD_VERBS,
  ...CONSUME_VERBS,
  ...REMOVE_VERBS,
  ...FREEZE_VERBS,
  ...THAW_VERBS,
  ...NEED,
  ...AUX,
  ...(
    'necesito necesitamos quiero queremos tengo tenemos tambien y e de del el la los las unos ' +
    'unas algo poco mas todo toda todos todas no ni nada falta queda quedan'
  ).split(' '),
]);
const SEPARATORS = new Set([',', ';', '.', 'y', 'e', 'ni', 'mas', 'tambien']);

const isDigits = (t: string) => /^\d+(?:[.,]\d+)?$/.test(t);
const toNum = (t: string) => parseFloat(t.replace(',', '.'));

/** Lee un número (cifras o palabras: «treinta y dos», «doscientos cincuenta», «medio») desde i. */
function readNumber(tokens: string[], i: number): { value: number; next: number } | null {
  if (isDigits(tokens[i] ?? '')) return { value: toNum(tokens[i]), next: i + 1 };
  let total = 0;
  let cur = 0;
  let j = i;
  while (j < tokens.length) {
    const v = NUMBERS[norm(tokens[j])];
    if (v === undefined) break;
    if (v === 0.5 && j > i) break; // «dos medio…» no; «y medio» se trata aparte
    if (v === 1000) {
      total += (cur || 1) * 1000;
      cur = 0;
    } else cur += v;
    j++;
    // «treinta y dos»: la «y» une decenas y unidades
    const n = NUMBERS[norm(tokens[j + 1] ?? '')];
    if (tokens[j] === 'y' && v >= 30 && v < 100 && v % 10 === 0 && n >= 1 && n <= 9) j++;
  }
  if (j === i) return null;
  // «un cuarto (de kilo)»
  if (total + cur === 1 && norm(tokens[j] ?? '') === 'cuarto') return { value: 0.25, next: j + 1 };
  return { value: total + cur, next: j };
}

function tokenize(text: string): string[] {
  return text
    .replace(/^[ \t]*(?:[-•*·]|\d+[.)](?=\s))[ \t]*/gm, '') // viñetas «- », «• », «1) »
    .replace(/\n+/g, ' , ') // una línea = un producto
    .replace(/(^|\s)[x×]\s*(\d+)(?=\s|$)/gi, '$1$2') // «Huevos x12»
    .toLocaleLowerCase('es')
    .replace(/(\d)\s*(kg|g|gr|l|ml)\b/g, '$1 $2') // «2kg» → «2 kg»
    .replace(/([,;.])(?!\d)/g, ' $1 ') // signos sueltos (no decimales «1,5»)
    .split(/\s+/)
    .filter(Boolean);
}

/** «… kilo y medio»: suma 0,5 si tras el número (y la unidad) viene «y medio/media». */
function halfAfter(tokens: string[], i: number): boolean {
  return tokens[i] === 'y' && ['medio', 'media'].includes(norm(tokens[i + 1] ?? ''));
}

export type Intent = 'add' | 'consume' | 'remove' | 'freeze' | 'thaw';

/** Intención del dictado por su primer verbo: «gasta…», «me he comido…» → consume; «añade…»,
 * «he comprado…» → add; «ya no necesito…», «no hace falta…», «borra…» → remove (quitar de la
 * lista de la compra; en la vista Compra también «quita…»); «congela…» → freeze; «descongela…»,
 * «saca del congelador…» → thaw. null si no empieza por un verbo conocido. */
export function intentOf(
  text: string,
  where: 'inventory' | 'shopping' = 'inventory',
): Intent | null {
  const tokens = tokenize(text).map(norm);
  for (let i = 0; i < tokens.length; i++) {
    const n = tokens[i];
    if (AUX.has(n)) continue;
    if (n === 'no') {
      let j = i + 1;
      while (AUX.has(tokens[j] ?? '')) j++;
      return NEED.has(tokens[j] ?? '') ? 'remove' : null;
    }
    if (REMOVE_VERBS.has(n) || (where === 'shopping' && LIST_REMOVE.has(n))) return 'remove';
    if (FREEZE_VERBS.has(n)) return 'freeze';
    // «saca del congelador…» = descongelar; «saca…» a secas sigue siendo gastar
    if (THAW_VERBS.has(n) && (n.startsWith('descong') || /\bcongelador\b/.test(tokens.join(' '))))
      return 'thaw';
    if (CONSUME_VERBS.has(n)) return 'consume';
    if (ADD_VERBS.has(n)) return 'add';
    return null;
  }
  return null;
}

/** Texto dictado → productos. Separa por comas, «y», «más»… sin romper «treinta y dos». */
export function parseSpoken(text: string): ParsedRow[] {
  // «… de la lista (de la compra)», «a la compra», «al congelador»: no es parte del nombre
  const tokens = tokenize(
    text
      .replace(/\b(?:de|a|en)\s+(?:la\s+)?(?:lista|compra)(?:\s+de\s+la\s+compra)?\b/gi, ' ')
      // «… al/del/en el congelador», «… a la nevera»: destino, no parte del nombre
      .replace(
        /\b(?:al|del|en\s+el|a\s+la|de\s+la|en\s+la)\s+(?:congelador|frigo|frigor[ií]fico|nevera)\b/gi,
        ' ',
      ),
  );
  // 1) números a cifras (#n) para que la «y» de «treinta y dos» o «kilo y medio» no corte
  const merged: string[] = [];
  for (let i = 0; i < tokens.length;) {
    const n = readNumber(tokens, i);
    // «kilo y medio de patatas»: unidad sin número delante
    if (!n && UNITS[norm(tokens[i])] && halfAfter(tokens, i + 1)) {
      merged.push('#1.5', tokens[i]);
      i += 3;
      continue;
    }
    if (!n) {
      merged.push(tokens[i++]);
      continue;
    }
    let value = n.value;
    let j = n.next;
    const unitTok = tokens[j] && (UNITS[norm(tokens[j])] || CONTAINERS.has(norm(tokens[j])));
    if (halfAfter(tokens, j)) {
      value += 0.5;
      j += 2;
    }
    merged.push(`#${value}`);
    if (unitTok) {
      merged.push(tokens[j++]);
      if (halfAfter(tokens, j)) {
        merged[merged.length - 2] = `#${value + 0.5}`;
        j += 2;
      }
    }
    i = j;
  }
  // 2) trozos. Un número tras un trozo que ya tiene cantidad y nombre empieza otro producto
  // («1 carne 1 leche 12 huevos» sin comas).
  const segments: string[][] = [[]];
  const isName = (t: string) => {
    const n = norm(t);
    return !t.startsWith('#') && !UNITS[n] && !CONTAINERS.has(n) && !FILLERS.has(n);
  };
  for (const t of merged) {
    const cur = segments[segments.length - 1];
    if (SEPARATORS.has(norm(t))) segments.push([]);
    else if (t.startsWith('#') && cur.some((x) => x.startsWith('#')) && cur.some(isName))
      segments.push([t]);
    else cur.push(t);
  }
  return segments.map(parseSegment).filter((r): r is ParsedRow => !!r);
}

function parseSegment(seg: string[]): ParsedRow | null {
  let quantity: number | null = null;
  let unit: Unit | null = null;
  const words: string[] = [];
  for (let i = 0; i < seg.length; i++) {
    const t = seg[i];
    const n = norm(t);
    if (t.startsWith('#')) {
      quantity = quantity === null ? Number(t.slice(1)) : quantity;
      continue;
    }
    if (n === 'docena' || n === 'docenas') {
      quantity = (quantity ?? 1) * 12;
      unit = 'unit';
      continue;
    }
    // unidades y envases solo junto a la cantidad (al principio o justo tras el número)
    const nearQty = words.length === 0 || seg[i - 1]?.startsWith('#');
    if (nearQty && UNITS[n] && (quantity !== null || words.length === 0)) {
      unit = UNITS[n];
      quantity ??= 1; // «kilo de arroz»
      continue;
    }
    if (nearQty && CONTAINERS.has(n) && quantity !== null) {
      unit ??= 'unit';
      continue;
    }
    if (words.length === 0 && FILLERS.has(n)) continue;
    words.push(t);
  }
  // «de» sobrante al final («leche de» por un corte del dictado)
  while (words.length && FILLERS.has(norm(words[words.length - 1]))) words.pop();
  if (!words.length) return null;
  const name = words.join(' ');
  return { name: name[0].toLocaleUpperCase('es') + name.slice(1), quantity, unit };
}

// ---- Catálogo ----

/** Variantes singular/plural normalizadas: «huevos» ↔ «huevo», «limones» ↔ «limón». */
function variants(s: string): string[] {
  const n = norm(s.trim());
  const out = [n, `${n}s`, `${n}es`];
  if (n.endsWith('es')) out.push(n.slice(0, -2));
  if (n.endsWith('s')) out.push(n.slice(0, -1));
  return out;
}

/** Nombre y alias (productos del catálogo). */
const namesOf = (x: { name: string; aliases?: string[] }) => [x.name, ...(x.aliases ?? [])];

/** Elemento con ese nombre o alias (sin mayúsculas/tildes, tolera singular/plural). Primero por
 * nombre: un alias nunca gana a otro producto que se llame así. */
export function matchExact<T extends { name: string; aliases?: string[] }>(
  name: string,
  list: Iterable<T>,
): T | undefined {
  const vs = new Set(variants(name));
  const all = [...list];
  return (
    all.find((x) => vs.has(norm(x.name.trim()))) ??
    all.find((x) => x.aliases?.some((a) => vs.has(norm(a.trim()))))
  );
}

/** Para tickets («LECHE ENTERA SEMI» → «Leche entera»): exacto o, si no, el producto del catálogo
 * con el nombre/alias más largo cuyas palabras aparecen todas en la línea. */
export function matchFuzzy(name: string, products: Product[]): Product | undefined {
  const exact = matchExact(name, products);
  if (exact) return exact;
  const words = new Set(
    norm(name)
      .split(/[^a-z0-9ñ]+/)
      .filter(Boolean)
      .flatMap(variants),
  );
  let best: Product | undefined;
  let bestLen = 0;
  for (const p of products)
    for (const n of namesOf(p)) {
      const pw = norm(n)
        .split(/[^a-z0-9ñ]+/)
        .filter((w) => w.length >= 3);
      if (pw.length && pw.every((w) => words.has(w)) && pw.join(' ').length > bestLen) {
        best = p;
        bestLen = pw.join(' ').length;
      }
    }
  return best;
}

/** Convierte entre unidades compatibles (g↔kg, ml↔l). null si no se puede. */
export function convert(q: number, from: Unit, to: Unit): number | null {
  if (from === to) return q;
  const f: Record<string, number> = { 'g>kg': 0.001, 'kg>g': 1000, 'ml>l': 0.001, 'l>ml': 1000 };
  const k = f[`${from}>${to}`];
  return k === undefined ? null : +(q * k).toFixed(3);
}
