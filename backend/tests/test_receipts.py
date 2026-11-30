"""Interpretación de tickets (sin OCR real: se prueba con textos y TSV típicos)."""

from app.models import Unit
from app.services import receipt_names, receipts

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

# Cabecera con ruido, códigos de artículo, marca blanca, abreviaturas, descuento y errores de OCR
CARREFOUR = """
CARREFOUR EXPRESS
SUPERMERCADO DEL BARRIO
AVDA. DE LA PAZ 12 28001 MADRID
NIF B-12345678       Tel. 912345678
842100 LCH SEMI CRF 1L 6X           5,34 B
8410022 TOM FRIT CARREFOUR 400G     O,95 B
3 YOG GRIEG NAT                     2, 37 B
DTO 2A UD                          -0,50
PECH POLLO FTES                     4,8S B
SUBTOTAL                           13,01
TOTAL A PAGAR                      13,01
"""


def _by_name(lines):
    return {line.name: line for line in lines}


def test_parse_mercadona_style():
    rec = receipts.parse_page(receipts.page_from_text(MERCADONA))
    lines = _by_name(rec.lines)
    assert list(lines) == ["Leche entera", "Huevos frescos", "Plátano", "Pan de molde"]
    assert lines["Leche entera"].quantity == 1
    assert lines["Huevos frescos"].quantity == 2
    assert lines["Huevos frescos"].price == 4.80
    assert (lines["Plátano"].quantity, lines["Plátano"].unit) == (0.85, Unit.kg)
    assert lines["Plátano"].price == 1.69
    assert rec.store == "Mercadona" and rec.total == 8.73 and rec.balanced


def test_parse_lidl_style():
    rec = receipts.parse_page(receipts.page_from_text(LIDL))
    lines = _by_name(rec.lines)
    assert list(lines) == ["Yogur natural", "Tomate frito", "Manzana golden"]
    assert lines["Yogur natural"].quantity is None
    assert lines["Tomate frito"].quantity == 2
    assert (lines["Manzana golden"].quantity, lines["Manzana golden"].unit) == (1.234, Unit.kg)
    assert rec.store == "Lidl" and rec.balanced


def test_noise_codes_abbreviations_ocr_digits_and_discounts():
    rec = receipts.parse_page(receipts.page_from_text(CARREFOUR))
    lines = _by_name(rec.lines)
    assert list(lines) == [
        "Leche semidesnatada",
        "Tomate frito",
        "Yogur griego natural",
        "Pechuga pollo filetes",
    ]
    assert lines["Tomate frito"].price == 0.95  # «O,95»
    assert lines["Yogur griego natural"].price == 2.37  # «2, 37»
    assert lines["Pechuga pollo filetes"].price == 4.85  # «4,8S»
    assert lines["Yogur griego natural"].quantity == 3
    assert rec.store == "Carrefour" and rec.total == 13.01 and rec.balanced


def test_unbalanced_receipt_is_reported():
    text = LIDL.replace("Tomate frito                0,75 A\n", "")
    rec = receipts.parse_page(receipts.page_from_text(text))
    assert rec.total == 3.79 and rec.sum == 3.04 and not rec.balanced


def test_tsv_layout_uses_price_column():
    # La fecha y el teléfono quedan fuera de la columna de importes (borde derecho ≈ 900 px)
    hdr = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [
        (1, 1, 100, 50, "SUPER"),
        (1, 1, 300, 50, "PEPE"),
        (1, 2, 100, 100, "DOMINGO"),
        (1, 2, 500, 100, "10,50"),
        (2, 1, 100, 200, "ARROZ"),
        (2, 1, 300, 200, "REDONDO"),
        (2, 1, 820, 200, "1,15"),
        (2, 2, 100, 250, "ACEIT"),
        (2, 2, 260, 250, "OLIV"),
        (2, 2, 400, 250, "~~"),
        (2, 2, 820, 250, "6,99"),
        (2, 3, 100, 300, "TOTAL"),
        (2, 3, 820, 300, "8,14"),
    ]
    tsv = [hdr] + [
        f"5\t1\t{b}\t1\t{ln}\t1\t{x}\t{y}\t80\t30\t{20 if t == '~~' else 90}\t{t}"
        for b, ln, x, y, t in rows
    ]
    rec = receipts.parse_page(receipts.page_from_tsv("\n".join(tsv)))
    assert [ln.name for ln in rec.lines] == ["Arroz redondo", "Aceite oliva"]
    assert rec.balanced


def test_match_against_catalog():
    class P:
        def __init__(self, name, aliases=()):
            self.name, self.aliases = name, list(aliases)

    cands = receipt_names.candidates(
        [
            P("Leche"),
            P("Leche semidesnatada"),
            P("Tomate frito"),
            P("Pan"),
            P("Panceta"),
            P("Huevos", ["huevos camperos xl"]),
            P("Yogur natural"),
        ]
    )
    m = lambda name, raw="": receipt_names.match(name, cands, raw)  # noqa: E731
    assert m("Leche semidesnatada") == "Leche semidesnatada"  # la más específica
    assert m("Leche entera") == "Leche"
    assert m("Tom frit") == "Tomate frito"  # abreviaturas por prefijo
    assert m("Lechf semidesnatada") == "Leche semidesnatada"  # error de OCR
    assert m("Pan blanco") == "Pan"
    assert m("Huevos camperos xl") == "Huevos"  # alias aprendido
    assert m("Yogures naturales") == "Yogur natural"  # plural
    assert m("Detergente") is None


# ---- Lecturas reales de Tesseract (tickets de Mercadona arrugados, tal cual salieron) ----
REAL_1 = """
EIA NON
MERCADONA. S-%-
y A-46103834
CL ONCE DE MARZO DE 1938, 8
11160 BARBATE
27/11/2026 20:21 0P:3193608
FACTURA SIMPLIFICADA: 3700-014-215/43
EA MA
Descripción P. Unit Impitt,)
1 CERVEZA CLASICA LATA 3,60
1 CASTAÑA 500 GR 2,81
1 PALOMITAS SAL PACK 3 1,10
1 PAN H BRIOCHE 1,10
C/HUESO PEU 1,40
2 GOÚDA' LONCHAS 2.20 125,46
2 HAMB VACA MADURADA 80
1 LECHE ENTERA S/LACT 1, 03
"""

REAL_2 = """
CL ONCE DE MARZO DF 19398, 8
28/11 de mo E
326 21:26 0P:2195
FACTURA SIMPLIFICADA:
O
Descripción P, Unit Imp.(€)
2 QUESO RALLADO P177A 1.60 o
1 JAMÓN COCIDA LF 2,00
3 BOLSA PLASTIBO 0,45 0,45
2 CALDO CARNE SOFRITO 3,60
1 PIZZA TEX-Mex j 2,90
1 PIZZA JAMON Y QUESO 2,50
PIZZA FAMILTAR 1,50 3,00
1 HIELO CUBITO 2KG
GORGONZOLA 2,40
1 MIX DE SETAS INTENS 3,68
1 HAMBURGUESA DE 4,00
1 PAN H BRIOCHE A 1,10
2 TOMATE FRITO BRICK “9 0,95 1,90
1 PACK-4 SALCH.FRANKE 1,80
1 ORÉGANO 1,00
1. CINTAS DE BACON. 1,5
11 ARROZ LARGO LA
1 FILETE CABEZA LOMO 4,38
1 ALAS PARTIDAS 5,42
1 MACARRON 1 1,20
1 TOMATE TRITURADO 0,55
1 SETA SHIITAKE 2,31
1: TIBURON 1 0,85
IDA) 25
BANCARIA 52,54
IVA BASE IMPONIBLE (e) CUOTA (e)
18 0,61
4% 15,
1
2 A Dil 3/99
TOTAL 48,55 3
TARJ. BANCARIA: AR 2244
AUT: 925458 ARC; 00 AJD: "ess
Importe: 52,54 € o. Visa
"""

REAL_3 = """
3
a de 4-46 103034
UL ONCE DE 1938, 8
11160 BARBATE
TELÉFONO: 956469190
10/11/2026 17:13 0P:1196497
FACTURA SIMPLIFICADA: 3700-016-699227
UN A
UL "IL!
Bb Descripción P. Unit
2.2 CERVEZA CLASICA LATA 3,60 7,20
do AL 1,2
TARJETA 10
IVA SE (e) CUOTA (e)
21% 5,9 h 1,25
TE
TARJ. BANCARDAS rr an Aga 070
"""


def test_real_mercadona_short():
    rec = receipts.parse_page(receipts.page_from_text(REAL_1))
    lines = _by_name(rec.lines)
    assert rec.store == "Mercadona"
    assert list(lines)[:4] == ["Cerveza clasica", "Castaña", "Palomitas sal", "Pan h brioche"]
    assert lines["Leche entera sin lactosa"].price == 1.03  # «1, 03»
    assert lines["Hamburguesa vaca madurada"].quantity == 2  # sin importe legible: se queda
    assert lines["Gouda lonchas"].price == 4.40  # «2.20 125,46» → unitario × cantidad
    assert not any("Mercadona" in n or "Barbate" in n.title() for n in lines)


def test_real_mercadona_long_without_readable_total_line():
    rec = receipts.parse_page(receipts.page_from_text(REAL_2))
    lines = _by_name(rec.lines)
    assert len(lines) >= 20
    assert "Bolsa plastibo" not in lines and "Plastibo" not in lines  # la bolsa no es comida
    assert {"Hielo cubito", "Salchichas franke", "Arroz largo", "Hamburguesa"} <= set(lines)
    assert lines["Tomate frito"].quantity == 2 and lines["Tomate frito"].price == 1.90
    assert lines["Arroz largo"].quantity == 1  # «11 ARROZ»
    assert lines["Tiburon"].price == 0.85
    # «TOTAL (€)» ilegible: el total sale de «TARJETA BANCARIA» / «Importe:», no de la tabla de IVA
    assert rec.total == 52.54 and not rec.balanced


def test_real_mercadona_single_item():
    rec = receipts.parse_page(receipts.page_from_text(REAL_3))
    assert [(ln.name, ln.quantity, ln.price) for ln in rec.lines] == [("Cerveza clasica", 2, 7.20)]


def test_scan_endpoint_validates_and_reports_missing_ocr(client, monkeypatch):
    r = client.post("/api/receipts/scan", content=b"x", headers={"content-type": "text/plain"})
    assert r.status_code == 415

    def missing(*_):
        raise receipts.OcrUnavailable("Tesseract no está instalado en el servidor")

    monkeypatch.setattr(receipts, "_tesseract", missing)
    r = client.post("/api/receipts/scan", content=b"img", headers={"content-type": "image/jpeg"})
    assert r.status_code == 503

    monkeypatch.setattr(receipts, "_tesseract", lambda *_: receipts.page_from_text(LIDL))
    client.post("/api/items", json={"name": "Tomate frito", "quantity": 1, "unit": "unit"})
    r = client.post("/api/receipts/scan", content=b"img", headers={"content-type": "image/jpeg"})
    out = r.json()
    assert r.status_code == 200 and len(out["lines"]) == 3
    assert out["store"] == "Lidl" and out["total"] == out["sum"] == 3.79
    assert out["lines"][1]["match"] == "Tomate frito"


def test_dozen_becomes_units():
    rec = receipts.parse_page(
        receipts.page_from_text(
            "Descripción  Importe\n"
            "1 HUEVOS DOCENA L        2,40\n"
            "2 MEDIA DOCENA HUEVOS    3,00\n"
            "TOTAL (€)                5,40\n"
        )
    )
    a, b = rec.lines
    assert (a.name, a.quantity, a.unit) == ("Huevos", 12, Unit.unit)
    assert (b.name, b.quantity, b.unit) == ("Huevos", 12, Unit.unit)
