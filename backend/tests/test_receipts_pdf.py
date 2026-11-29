"""Ticket digital en PDF (texto incrustado): sin OCR."""

from app.models import Unit
from app.services import receipts

TICKET = [
    "MERCADONA, S.A. A-46103834",
    "CL ONCE DE MARZO DE 1938, 8",
    "11160 BARBATE",
    "27/11/2026 20:21 OP: 3193608",
    "FACTURA SIMPLIFICADA: 3700-014-215743",
    "Descripción                P. Unit  Importe",
    "1 CERVEZA CLASICA LATA                3,60",
    "1 CASTAÑA 500 GR                      2,81",
    "2 GOUDA LONCHAS               2,70    5,40",
    "1 BOLSA PLASTICO                      0,15",
    "1 PLATANO",
    "  0,850 kg     1,99 €/kg              1,69",
    "1 LECHE ENTERA S/LACT                 1,03",
    "TOTAL (€)                            14,68",
    "TARJETA BANCARIA                     14,68",
    "IVA  BASE IMPONIBLE (€)  CUOTA (€)",
    "TOTAL     13,40            1,28",
]


def make_pdf(lines: list[str]) -> bytes:
    """PDF mínimo de una página con texto en Courier (como los tickets digitales)."""
    esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    content = "BT /F1 9 Tf 12 800 Td 11 TL\n" + "".join(f"({ln}) Tj T*\n" for ln in esc) + "ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 280 842] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(content.encode('cp1252'))} >>\nstream\n{content}\nendstream",
    ]
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out.encode("cp1252")))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out.encode("cp1252"))
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{off:010d} 00000 n \n" for off in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("cp1252")


def test_read_pdf_parses_digital_ticket():
    rec, text = receipts.read_pdf(make_pdf(TICKET))
    assert "CASTAÑA" in text
    lines = {ln.name: ln for ln in rec.lines}
    assert list(lines) == [
        "Cerveza clasica",
        "Castaña",
        "Gouda lonchas",
        "Plátano",
        "Leche entera sin lactosa",
    ]
    assert (lines["Gouda lonchas"].quantity, lines["Gouda lonchas"].price) == (2, 5.40)
    assert (lines["Plátano"].quantity, lines["Plátano"].unit) == (0.85, Unit.kg)
    assert rec.store == "Mercadona" and rec.total == 14.68 and rec.balanced


def test_scan_endpoint_accepts_pdf_and_rejects_pdf_without_text(client, monkeypatch):
    def no_ocr(*_):
        raise AssertionError("un PDF con texto no pasa por el OCR")

    monkeypatch.setattr(receipts, "_tesseract", no_ocr)
    pdf = {"content-type": "application/pdf"}
    r = client.post("/api/receipts/scan", content=make_pdf(TICKET), headers=pdf)
    out = r.json()
    assert r.status_code == 200 and len(out["lines"]) == 5
    assert out["total"] == out["sum"] == 14.68

    r = client.post("/api/receipts/scan", content=make_pdf(["Sin importes"]), headers=pdf)
    assert r.status_code == 422 and "foto" in r.json()["detail"]
    r = client.post("/api/receipts/scan", content=b"no es un pdf", headers=pdf)
    assert r.status_code == 422
