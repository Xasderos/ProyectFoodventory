"""Tickets de la compra: OCR con Tesseract (binario del sistema) + interpretación estructural.

Sin IA, en capas:
1. OCR en TSV: cada palabra con su posición y confianza (binarizado Sauvola, contra sombras).
   Se prueba psm 4 y, si la suma no cuadra con el TOTAL, psm 6; gana la lectura que cuadra.
2. Estructura: la columna de precios (borde derecho común) separa los artículos del ruido de
   cabecera (tienda, NIF, dirección, fecha); el bloque acaba en el TOTAL. Los números se corrigen
   (O→0, l→1, S→5, «0, 89»…), se entienden cantidades por delante («2 LECHE»), líneas de cantidad
   («2 x 0,89») y de peso («0,850 kg x 1,99 €/kg») y los descuentos.
3. Nombres: sin código/tamaño/marca blanca, abreviaturas expandidas y casados con el catálogo
   (receipt_names). La suma de importes se compara con el TOTAL para avisar si falta algo.
El resultado SIEMPRE lo revisa el usuario antes de añadir nada (frontend).
"""

import csv
import io
import re
import shutil
import subprocess
from dataclasses import dataclass, field

from app.config import settings
from app.models import Unit
from app.services.receipt_names import clean, plain


class OcrUnavailable(RuntimeError):
    pass


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    conf: float = 100.0


Page = list[list[Word]]  # líneas de arriba abajo, palabras de izquierda a derecha


def _tesseract(image: bytes, psm: int) -> Page:
    exe = shutil.which("tesseract")
    if not exe:
        raise OcrUnavailable("Tesseract no está instalado en el servidor")
    # psm 4 = una columna de tamaños variables (un ticket); 6 = bloque uniforme (ticket recortado).
    # thresholding_method 2 = Sauvola (Tesseract ≥5): aguanta sombras y papel térmico desvaído.
    cmd = [exe, "stdin", "stdout", "-l", settings.ocr_lang, "--psm", str(psm), "--dpi", "300"]
    cmd += ["-c", "preserve_interword_spaces=1", "-c", "thresholding_method=2", "tsv"]
    r = subprocess.run(cmd, input=image, capture_output=True, timeout=120, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip() or "Error de OCR")
    return page_from_tsv(r.stdout.decode(errors="replace"))


def page_from_tsv(tsv: str) -> Page:
    lines: dict[tuple, list[tuple[float, Word]]] = {}
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        if row.get("level") != "5" or not text:
            continue
        conf = float(row["conf"])
        if conf < 20 or not re.search(r"[\w€]", text):  # basura de la textura del papel
            continue
        left, top, w, h = (float(row[k]) for k in ("left", "top", "width", "height"))
        key = (row["page_num"], row["block_num"], row["par_num"], row["line_num"])
        lines.setdefault(key, []).append((top + h / 2, Word(text, left, left + w, conf)))
    ordered = sorted(lines.values(), key=lambda ws: sum(y for y, _ in ws) / len(ws))
    return [sorted((w for _, w in ws), key=lambda w: w.x0) for ws in ordered]


def page_from_text(text: str) -> Page:
    """Texto monoespaciado → página (la columna del carácter hace de posición). Tests y depuración."""
    page: Page = []
    for raw in text.splitlines():
        words = [Word(m[0], m.start(), m.end()) for m in re.finditer(r"\S+", raw)]
        if words:
            page.append(words)
    return page


def page_text(page: Page) -> str:
    return "\n".join(" ".join(w.text for w in line) for line in page)


# ---- Interpretación ----


@dataclass
class Line:
    name: str
    quantity: float | None
    unit: Unit | None
    raw: str
    price: float | None = None  # importe de la línea (€)
    match: str | None = None  # producto del catálogo (lo rellena el router)


@dataclass
class Receipt:
    lines: list[Line] = field(default_factory=list)
    store: str | None = None
    total: float | None = None  # TOTAL leído
    sum: float | None = None  # suma de importes (con descuentos)
    confidence: float = 0.0  # confianza media del OCR en las líneas de artículos

    @property
    def balanced(self) -> bool:
        return (
            self.total is not None and self.sum is not None and abs(self.total - self.sum) < 0.015
        )


_PRICE = re.compile(r"^-?\d{1,4}[.,]\d{2}-?$")
_DIGITISH = str.maketrans(
    {
        "O": "0",
        "o": "0",
        "D": "0",
        "Q": "0",
        "I": "1",
        "l": "1",
        "|": "1",
        "i": "1",
        "S": "5",
        "s": "5",
        "B": "8",
        "Z": "2",
        "z": "2",
        "'": ",",
    }
)
_TAX = re.compile(r"^(?:\(?[A-E]\)?\*?|\*|€|EUR|EUROS?)$")  # letra de IVA / moneda tras el precio
_WEIGHT = re.compile(r"^(\d+[.,]\d{1,3})\s*(KG|K\s?G|G|GR|L)\b")
_QTY = re.compile(r"^(\d{1,3})\s*[X×*]\s*(-?\d{1,4}[.,]\d{2})")
_STOP = re.compile(r"\b(TOTAL|A PAGAR|ENTREGADO|CAMBIO|TARJETA|EFECTIVO|IMPORTE TOTAL)\b")
_SUBTOTAL = re.compile(r"\bSUBTOTAL\b")
_HEADER = re.compile(r"\b(DESCRIPCION|ARTICULOS?|IMPORTE|P\.? ?UNIT|PRECIO|CANT|UDS)\b")
_DISCOUNT = re.compile(r"\b(DESCUENTO|DTO|AHORRO|PROMO|OFERTA|CUPON|REBAJA|2A UD|3X2|2X1)\b")
_SKIP = re.compile(
    r"\b(?:IVA|BASE|CUOTA|NIF|CIF|TEL|TELF|TELEFONO|FACTURA|TICKET|FECHA|HORA|CAJA|CAJERO|"
    r"PUNTOS|VISA|MASTERCARD|GRACIAS|DEVOLUCION|WWW|HTTPS?|S\.?A\.?U?|S\.?L\.?|AVDA|C/|"
    r"CALLE|PLAZA|CP|OP|TPV|AUT|N\.?\s?OPER|SALDO|CLUB|SOCIO|TARJ)(?!\w)"
)
_UNITS = {"KG": Unit.kg, "G": Unit.g, "GR": Unit.g, "L": Unit.l}
STORES = {
    "MERCADONA": "Mercadona",
    "LIDL": "Lidl",
    "CARREFOUR": "Carrefour",
    "DIA": "Dia",
    "ALDI": "Aldi",
    "EROSKI": "Eroski",
    "ALCAMPO": "Alcampo",
    "AUCHAN": "Alcampo",
    "CONSUM": "Consum",
    "HIPERCOR": "Hipercor",
    "CORTE INGLES": "El Corte Inglés",
    "AHORRAMAS": "Ahorramás",
    "GADIS": "Gadis",
    "BONAREA": "bonÀrea",
    "CAPRABO": "Caprabo",
    "SUPERCOR": "Supercor",
    "SPAR": "Spar",
    "FROIZ": "Froiz",
    "COVIRAN": "Covirán",
    "MAS Y MAS": "Masymas",
    "E.LECLERC": "E.Leclerc",
    "LECLERC": "E.Leclerc",
}


def fix_price(tok: str) -> float | None:
    """«0,89» «1.35» «O,8S» «2,40-» → número (negativo si lleva «-»). None si no es un precio."""
    t = tok.strip("€")
    if len(re.findall(r"\d", t)) < 2 or not re.search(r"[.,']", t):
        return None
    t = t.translate(_DIGITISH)
    if not _PRICE.match(t):
        return None
    neg = t.startswith("-") or t.endswith("-")
    v = float(t.strip("-").replace(",", "."))
    return -v if neg else v


@dataclass
class _Row:
    words: list[Word]
    text: str  # sin tildes, mayúsculas, espacios simples
    prices: list[tuple[int, float]]  # (índice de palabra, valor)
    right: float | None  # borde derecho del último precio

    @classmethod
    def of(cls, words: list[Word]) -> "_Row":
        words = _join_split_prices(words)
        prices = [(i, v) for i, w in enumerate(words) if (v := fix_price(w.text)) is not None]
        last = prices[-1][0] if prices else None
        tail_ok = last is not None and all(_TAX.match(w.text) for w in words[last + 1 :])
        right = words[last].x1 if tail_ok else None
        return cls(
            words, re.sub(r"\s+", " ", plain(" ".join(w.text for w in words))), prices, right
        )

    @property
    def last_price(self) -> float | None:
        return self.prices[-1][1] if self.prices and self.right is not None else None


def _join_split_prices(words: list[Word]) -> list[Word]:
    """«0,» «89» o «0» «,89» (el OCR parte el precio) → «0,89»."""
    out: list[Word] = []
    for w in words:
        prev = out[-1] if out else None
        if prev and (
            (re.fullmatch(r"-?\d{1,4}[.,]", prev.text) and re.fullmatch(r"\d{2}\b.*", w.text))
            or (re.fullmatch(r"-?\d{1,4}", prev.text) and re.fullmatch(r"[.,]\d{2}", w.text))
        ):
            out[-1] = Word(prev.text + w.text, prev.x0, w.x1, min(prev.conf, w.conf))
        else:
            out.append(w)
    return out


def _price_column(rows: list[_Row], tol: float) -> float | None:
    """Borde derecho donde se alinean más precios (la columna de importes)."""
    rights = [r.right for r in rows if r.right is not None]
    best, count = None, 0
    for x in rights:
        n = sum(abs(x - y) <= tol for y in rights)
        if n > count or (n == count and best is not None and x > best):
            best, count = x, n
    return best if count >= 2 else None


def _store(rows: list[_Row]) -> str | None:
    for r in rows[:8]:
        for key, name in STORES.items():
            if re.search(rf"\b{re.escape(key)}\b", r.text):
                return name
    return None


def _name_words(row: _Row) -> tuple[float | None, str]:
    """Texto del nombre (antes del primer precio) y cantidad por delante («2 HUEVOS …»)."""
    end = row.prices[0][0] if row.prices else len(row.words)
    words = [w.text for w in row.words[:end]]
    qty = None
    if len(words) > 1 and re.fullmatch(r"\d{1,2}", words[0]):
        qty = float(words.pop(0))
    return qty, " ".join(words)


def parse_page(page: Page) -> Receipt:
    rows = [_Row.of(ws) for ws in page if ws]
    width = max((w.x1 for ws in page for w in ws), default=0)
    tol = max(2.0, width * 0.05)
    col = _price_column(rows, tol)
    rec = Receipt(store=_store(rows))
    discounts = 0.0
    pending: str | None = None  # nombre sin precio (precio/peso en la línea siguiente)
    confs: list[float] = []

    def in_column(r: _Row) -> float | None:
        if r.last_price is None:
            return None
        return r.last_price if col is None or abs(r.right - col) <= tol else None

    def add(name_raw: str, qty, unit, raw, price, row: _Row):
        name = clean(name_raw)
        if len(re.findall(r"[a-zñ]", name.lower())) >= 3:
            rec.lines.append(Line(name, qty, unit, raw, price))
            confs.extend(w.conf for w in row.words)

    for i, row in enumerate(rows):
        line = row.text
        raw = " ".join(w.text for w in row.words)
        if len(line) < 3 or _SUBTOTAL.search(line):
            continue
        if _STOP.search(line):
            if not rec.lines:
                continue
            nxt = rows[i + 1].last_price if i + 1 < len(rows) else None
            rec.total = row.last_price if row.last_price is not None else nxt
            break
        if m := _WEIGHT.match(line):
            qty, unit = float(m[1].replace(",", ".")), _UNITS.get(m[2].replace(" ", ""), Unit.kg)
            if pending:
                add(pending, qty, unit, f"{pending} · {raw}", in_column(row), row)
            elif rec.lines:
                rec.lines[-1].quantity, rec.lines[-1].unit = qty, unit
            pending = None
            continue
        if m := _QTY.match(line):
            if pending:
                add(pending, float(m[1]), Unit.unit, f"{pending} · {raw}", in_column(row), row)
            elif rec.lines:
                rec.lines[-1].quantity, rec.lines[-1].unit = float(m[1]), Unit.unit
            pending = None
            continue
        price = in_column(row)
        if _DISCOUNT.search(line) or (price is not None and price < 0):
            if price is not None:
                discounts -= abs(price)
            pending = None
            continue
        if _HEADER.search(line) and price is None or _SKIP.search(line):
            pending = None
            continue
        if price is not None:
            qty, name_raw = _name_words(row)
            if qty is None and len(row.prices) >= 2:  # «HUEVOS 2,40 4,80» → 2 unidades
                unit_p = row.prices[-2][1]
                n = price / unit_p if unit_p > 0 else 0
                if n >= 2 and abs(n - round(n)) < 0.01:
                    qty = float(round(n))
            add(name_raw, qty, Unit.unit if qty else None, raw, price, row)
            pending = None
        elif not row.prices and len(re.findall(r"[A-ZÑ]", line)) >= 3:
            pending = re.sub(r"^\d{1,2} ", "", line)  # solo vale si le sigue peso/cantidad
        else:
            pending = None

    if rec.lines:
        priced = [ln.price for ln in rec.lines if ln.price is not None]
        rec.sum = round(sum(priced) + discounts, 2) if priced else None
        rec.confidence = round(sum(confs) / len(confs), 1) if confs else 0.0
    return rec


def parse(text: str) -> list[Line]:
    return parse_page(page_from_text(text)).lines


def scan(image: bytes) -> tuple[Receipt, str]:
    """OCR + interpretación. Si la suma no cuadra con el TOTAL se prueba otra segmentación."""
    best: tuple[tuple, Receipt, str] | None = None
    for psm in (4, 6):
        page = _tesseract(image, psm)
        rec = parse_page(page)
        score = (rec.balanced, len(rec.lines), rec.confidence)
        if best is None or score > best[0]:
            best = (score, rec, page_text(page))
        if rec.balanced:
            break
    assert best is not None
    return best[1], best[2]
