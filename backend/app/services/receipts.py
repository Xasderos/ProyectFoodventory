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
Ticket digital (PDF que envían los supermercados por correo): trae el texto, así que se salta el
OCR y se interpreta igual (read_pdf); es la vía fiable.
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


class PdfWithoutText(ValueError):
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
# Tras el importe: letra de IVA, moneda o basura de 1–2 caracteres del OCR («1.60 o», «2,50 A»)
_TAX = re.compile(r"^(?:\(?[A-E]\)?\*?|€|EUR|EUROS?|[^\w\s]{1,2}|[A-Za-z])$")
_WEIGHT = re.compile(r"^(\d+[.,]\d{1,3})\s*(KG|K\s?G|G|GR|L)\b")
_QTY = re.compile(r"^(\d{1,3})\s*[X×*]\s*(-?\d{1,4}[.,]\d{2})")
# Fin del bloque de artículos (aunque el OCR se coma el «TOTAL»: tarjeta, tabla de IVA…)
_STOP = re.compile(
    r"\b(TOTAL|A PAGAR|ENTREGADO|CAMBIO|TARJETA|BANCARIA|EFECTIVO|BASE IMPONIBLE|CUOTA)\b|^IVA\b"
)
# Dónde se lee el total pagado (el «TOTAL» de la tabla de IVA es la base, no vale)
_TOTAL = re.compile(r"\b(TOTAL|A PAGAR|TARJETA|BANCARIA|EFECTIVO|IMPORTE)\b")
_TAXES = re.compile(r"^IVA\b|BASE IMPONIBLE|CUOTA")
_EXTRA = re.compile(r"\bBOLSAS?\b")  # se cobra (cuenta en la suma) pero no va al inventario
_LEAD_QTY = re.compile(r"^(\d{1,2})[.,:;]?\d?$")  # «2», «1.», «1:», «2.2» (ruido del OCR)
# «HUEVOS DOCENA», «MEDIA DOCENA»: cada envase son 12 (o 6) unidades
_DOZEN = re.compile(r"\b(MEDIA\s+)?DOCENAS?\b")
_SUBTOTAL = re.compile(r"\bSUBTOTAL\b")
_HEADER = re.compile(r"\b(DESCRIPCION|ARTICULOS?|IMPORTE|P\.? ?UNIT|PRECIO|CANT|UDS)\b")
_DISCOUNT = re.compile(r"\b(DESCUENTO|DTO|AHORRO|PROMO|OFERTA|CUPON|REBAJA|2A UD|3X2|2X1)\b")
_SKIP = re.compile(
    r"\b(?:IVA|BASE|CUOTA|NIF|CIF|TEL|TELF|TELEFONO|FACTURA|TICKET|FECHA|HORA|CAJA|CAJERO|"
    r"PUNTOS|VISA|MASTERCARD|GRACIAS|DEVOLUCION|WWW|HTTPS?|S\.?A\.?U?|S\.?L\.?|AVDA|C/(?=\s)|"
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


# CIF impreso en la cabecera (sirve aunque el OCR destroce el nombre de la tienda)
CIFS = {"46103834": "Mercadona", "60195278": "Lidl", "28425270": "Carrefour", "28164754": "Dia"}


def _store(rows: list[_Row]) -> str | None:
    for r in rows[:10]:
        for key, name in STORES.items():
            if re.search(rf"\b{re.escape(key)}\b", r.text):
                return name
        digits = re.sub(r"\D", "", r.text)
        for cif, name in CIFS.items():
            if cif in digits:
                return name
    return None


def _lead_qty(row: _Row) -> float | None:
    """Cantidad por delante («2 HUEVOS…», «1. CINTAS…»): número suelto seguido de texto."""
    w = row.words
    if len(w) > 1 and (m := _LEAD_QTY.match(w[0].text)) and re.match(r"[^\W\d]{2}", w[1].text):
        return float(m[1])
    return None


def _item(row: _Row, price: float | None) -> tuple[str, float | None, float | None]:
    """Nombre, cantidad e importe de una línea de artículo. Con precio unitario e importe se
    deduce/corrige la cantidad (los precios son más fiables que el número de delante)."""
    qty = _lead_qty(row)
    start = 1 if qty is not None else 0
    end = row.prices[0][0] if row.prices else len(row.words)
    name = " ".join(w.text for w in row.words[start:end])
    if price is not None and len(row.prices) >= 2:  # «2 HUEVOS 2,40 4,80»
        unit_p = row.prices[-2][1]
        n = price / unit_p if unit_p > 0 else 0
        if 2 <= round(n) <= 50 and abs(n - round(n)) < 0.01:
            qty = float(round(n))
        elif qty and qty >= 2 and unit_p > 0 and (price > qty * unit_p * 2 or price < unit_p):
            price = round(qty * unit_p, 2)  # importe ilegible: el unitario × cantidad
    elif qty is not None and qty >= 10:  # «11 ARROZ» sin unitario: un «1» duplicado por el OCR
        qty = float(str(int(qty))[0])
    return name, qty, price


def _total(rows: list[_Row]) -> float | None:
    """Total pagado tras el bloque: el valor que más se repite entre TOTAL, tarjeta, importe…"""
    seen: list[float] = []
    taxes = False
    for r in rows:
        taxes = taxes or bool(_TAXES.search(r.text))
        if _SUBTOTAL.search(r.text) or (taxes and re.match(r"TOTAL\b", r.text)):
            continue
        if _TOTAL.search(r.text) and r.prices and r.prices[-1][1] > 0:
            seen.append(r.prices[-1][1])
    return max(seen, key=lambda v: (seen.count(v), -seen.index(v))) if seen else None


def parse_page(page: Page) -> Receipt:
    rows = [_Row.of(ws) for ws in page if ws]
    width = max((w.x1 for ws in page for w in ws), default=0)
    tol = max(2.0, width * 0.06)
    col = _price_column(rows, tol)
    rec = Receipt(store=_store(rows))
    discounts = 0.0
    pending: str | None = None  # nombre sin precio (precio/peso en la línea siguiente)
    block = False  # dentro del bloque de artículos (tras «Descripción…» o el primer artículo)
    confs: list[float] = []

    def priced(r: _Row) -> float | None:
        """Importe de la línea: dentro del bloque vale cualquiera (papel arrugado = columna
        torcida); fuera, solo si está en la columna de importes (si no, es ruido de cabecera)."""
        if r.last_price is None:
            return None
        if block or col is None or abs(r.right - col) <= tol:
            return r.last_price
        return None

    def add(name_raw: str, qty, unit, raw, price, row: _Row):
        nonlocal discounts
        if _EXTRA.search(plain(name_raw)):
            discounts += price or 0  # bolsa: cuenta para cuadrar con el total, no es comida
            return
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
            if rec.lines or block:
                rec.total = _total(rows[i:])
                break
            continue
        if _HEADER.search(line) and row.last_price is None:
            block, pending = True, None
            continue
        if m := _WEIGHT.match(line):
            qty, unit = float(m[1].replace(",", ".")), _UNITS.get(m[2].replace(" ", ""), Unit.kg)
            if pending:
                add(pending, qty, unit, f"{pending} · {raw}", priced(row), row)
            elif rec.lines:  # «1 PLATANO» ya añadido sin importe: el importe va en esta línea
                last = rec.lines[-1]
                last.quantity, last.unit = qty, unit
                last.price = last.price if last.price is not None else priced(row)
            pending = None
            continue
        if m := _QTY.match(line):
            if pending:
                add(pending, float(m[1]), Unit.unit, f"{pending} · {raw}", priced(row), row)
            elif rec.lines:
                rec.lines[-1].quantity, rec.lines[-1].unit = float(m[1]), Unit.unit
            pending = None
            continue
        price = priced(row)
        if _DISCOUNT.search(line) or (price is not None and price < 0):
            if price is not None:
                discounts -= abs(price)
            pending = None
            continue
        if not block and _SKIP.search(line):
            pending = None
            continue
        if price is not None:
            name, qty, price = _item(row, price)
            add(name, qty, Unit.unit if qty else None, raw, price, row)
            block, pending = True, None
        elif block and _lead_qty(row) is not None and not _WEIGHT.search(line):
            name, qty, _ = _item(row, None)  # «1 HIELO CUBITO 2KG»: importe ilegible
            add(name, qty, Unit.unit, raw, None, row)
            pending = None
        elif not row.prices and len(re.findall(r"[A-ZÑ]", line)) >= 3:
            pending = re.sub(r"^\d{1,2} ", "", line)  # solo vale si le sigue peso/cantidad
        else:
            pending = None

    for ln in rec.lines:
        if dz := _DOZEN.search(plain(ln.raw)):
            ln.quantity, ln.unit = (ln.quantity or 1) * (6 if dz[1] else 12), Unit.unit
            words = [w for w in ln.name.split() if w.lower() not in {"media", "docena", "docenas"}]
            if words:
                name = " ".join(words)
                ln.name = name[:1].upper() + name[1:]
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


def read_pdf(data: bytes) -> tuple[Receipt, str]:
    """Ticket digital: texto del PDF conservando columnas (modo «layout») → mismo intérprete."""
    from pypdf import PdfReader  # solo hace falta aquí

    reader = PdfReader(io.BytesIO(data))
    text = "\n".join(
        (p.extract_text(extraction_mode="layout") or "").rstrip() for p in reader.pages
    )
    if not re.search(r"\d[.,]\d{2}", text):
        raise PdfWithoutText("El PDF no tiene texto (¿es una foto escaneada?): haz una foto")
    return parse_page(page_from_text(text)), text
