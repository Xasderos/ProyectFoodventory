"""Tickets de la compra: OCR con Tesseract (binario del sistema) + interpretación heurística.

parse() es tolerante: saca líneas "producto … precio", cantidades por delante ("2 LECHE 1,78"),
líneas de cantidad ("2 x 0,89") y de peso ("0,850 kg x 1,99 €/kg 1,69") tras un producto, y se
para en el TOTAL. El resultado SIEMPRE lo revisa el usuario antes de añadir nada (frontend).
"""

import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass

from app.config import settings
from app.models import Unit


class OcrUnavailable(RuntimeError):
    pass


def ocr(image: bytes) -> str:
    exe = shutil.which("tesseract")
    if not exe:
        raise OcrUnavailable("Tesseract no está instalado en el servidor")
    # psm 4 = una columna de texto de tamaños variables (lo que es un ticket).
    cmd = [exe, "stdin", "stdout", "-l", settings.ocr_lang, "--psm", "4"]
    cmd += ["-c", "preserve_interword_spaces=1"]
    r = subprocess.run(cmd, input=image, capture_output=True, timeout=120, check=False)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip() or "Error de OCR")
    return r.stdout.decode(errors="replace")


@dataclass
class Line:
    name: str
    quantity: float | None
    unit: Unit | None
    raw: str


PRICE = r"-?\d{1,4}[.,]\s?\d{2}"
_ITEM = re.compile(
    rf"^(?:(\d{{1,2}})\s+)?(.*?[A-Z].*?)\s+({PRICE})(?:\s+({PRICE}))?\s*(?:€|EUR)?\s*[A-Z*]?$"
)
_QTY = re.compile(rf"^(\d{{1,3}})\s*[X×*]\s*({PRICE})")
_WEIGHT = re.compile(r"^(\d+[.,]\d{1,3})\s*(KG|K\s?G|G|GR|L)\b")
_STOP = re.compile(r"\b(TOTAL|SUBTOTAL|A PAGAR|ENTREGADO|CAMBIO|TARJETA|EFECTIVO)\b")
_SKIP = re.compile(
    r"\b(IVA|BASE|CUOTA|NIF|CIF|TEL|TELF|TELEFONO|FACTURA|TICKET|FECHA|HORA|CAJA|CAJERO|"
    r"DESCUENTO|DTO|AHORRO|OFERTA|PROMO|CUPON|PUNTOS|VISA|MASTERCARD|BOLSA|GRACIAS|"
    r"DEVOLUCION|ARTICULOS|DESCRIPCION|IMPORTE|PRECIO|WWW|HTTPS?|S\.?A\.?|S\.?L\.?|AVDA|C/)\b"
)
# Tamaño de envase al final del nombre ("LECHE ENTERA 1L", "ARROZ 1 KG", "YOGUR 4X125G"): se quita.
_SIZE = re.compile(r"(\s+(\d+\s*X\s*)?\d+([.,]\d+)?\s*(L|ML|CL|G|GR|KG|UDS?|U)\.?)+$")
_UNITS = {"KG": Unit.kg, "KG.": Unit.kg, "G": Unit.g, "GR": Unit.g, "L": Unit.l}


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFD", s.upper())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _clean_name(s: str) -> str:
    s = _SIZE.sub("", s)
    s = re.sub(r"[^\w ñÑ.,'%&/-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .,-/")
    return s[:1].upper() + s[1:].lower()


def parse(text: str) -> list[Line]:
    out: list[Line] = []
    pending: str | None = None  # nombre sin precio (el precio/peso viene en la línea siguiente)
    for raw in text.splitlines():
        raw = raw.strip()
        line = re.sub(r"\s+", " ", _plain(raw))
        if len(line) < 3:
            continue
        if _STOP.search(line):
            if out:
                break
            continue
        if m := _WEIGHT.match(line):
            target = pending or (out[-1].name if out else None)
            if target:
                qty = float(m[1].replace(",", "."))
                unit = _UNITS.get(m[2].replace(" ", ""), Unit.kg)
                if pending:
                    out.append(Line(_clean_name(pending), qty, unit, raw))
                else:
                    out[-1].quantity, out[-1].unit = qty, unit
            pending = None
            continue
        if m := _QTY.match(line):
            if pending:
                out.append(Line(_clean_name(pending), float(m[1]), Unit.unit, raw))
            elif out:
                out[-1].quantity, out[-1].unit = float(m[1]), Unit.unit
            pending = None
            continue
        if _SKIP.search(line):
            pending = None
            continue
        m = _ITEM.match(line)
        if m and len(re.findall(r"[A-ZÑ]", m[2])) >= 3:
            name = _clean_name(m[2])
            if name:
                qty = float(m[1]) if m[1] else None
                out.append(Line(name, qty, Unit.unit if qty else None, raw))
            pending = None
        elif re.fullmatch(r"(\d{1,2} )?[A-ZÑ][A-ZÑ0-9 .,'%&/-]{2,}", line):
            if pending:
                out.append(Line(_clean_name(pending), None, None, pending))
            pending = re.sub(r"^\d{1,2} ", "", line)
        else:
            pending = None
    return out
