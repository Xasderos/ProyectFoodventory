"""Interpretación de tickets (sin OCR real: se prueba parse() con textos típicos)."""

from app.models import Unit
from app.services import receipts

MERCADONA = """
MERCADONA, S.A. A-46103834
C/ MAYOR 1 - MADRID
TELEFONO: 910000000
27/11/2026 18:30  OP: 123456
FACTURA SIMPLIFICADA: 1234-567-890
Descripción          P. Unit   Importe
1 LECHE ENTERA 1L                0,89
2 HUEVOS FRESCOS L      2,40     4,80
1 PLATANO
  0,850 kg   1,99 €/kg           1,69
1 PAN DE MOLDE                   1,35
TOTAL (€)                        8,73
TARJETA BANCARIA                 8,73
IVA BASE IMPONIBLE (€) CUOTA (€)
"""

LIDL = """
LIDL SUPERMERCADOS S.A.U.
Yogur natural 4x125g        1,20 A
Tomate frito                0,75 A
2 x 0,75
Manzana golden
 1,234 kg x 1,49 EUR/kg     1,84 A
A PAGAR                     3,79
"""


def _by_name(lines):
    return {line.name: line for line in lines}


def test_parse_mercadona_style():
    lines = _by_name(receipts.parse(MERCADONA))
    assert list(lines) == ["Leche entera", "Huevos frescos l", "Platano", "Pan de molde"]
    assert lines["Leche entera"].quantity == 1
    assert lines["Huevos frescos l"].quantity == 2
    assert (lines["Platano"].quantity, lines["Platano"].unit) == (0.85, Unit.kg)


def test_parse_lidl_style():
    lines = _by_name(receipts.parse(LIDL))
    assert list(lines) == ["Yogur natural", "Tomate frito", "Manzana golden"]
    assert lines["Yogur natural"].quantity is None
    assert lines["Tomate frito"].quantity == 2
    assert (lines["Manzana golden"].quantity, lines["Manzana golden"].unit) == (1.234, Unit.kg)


def test_scan_endpoint_validates_and_reports_missing_ocr(client, monkeypatch):
    r = client.post("/api/receipts/scan", content=b"x", headers={"content-type": "text/plain"})
    assert r.status_code == 415

    def missing(_):
        raise receipts.OcrUnavailable("Tesseract no está instalado en el servidor")

    monkeypatch.setattr(receipts, "ocr", missing)
    r = client.post("/api/receipts/scan", content=b"img", headers={"content-type": "image/jpeg"})
    assert r.status_code == 503

    monkeypatch.setattr(receipts, "ocr", lambda _: LIDL)
    r = client.post("/api/receipts/scan", content=b"img", headers={"content-type": "image/jpeg"})
    assert r.status_code == 200 and len(r.json()["lines"]) == 3
